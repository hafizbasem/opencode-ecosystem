# -*- coding: utf-8 -*-
"""Round 4 (v2.16.0) kokten iyilestirme + konu-agnostik kesif kapsamli test paketi.

Kapsam:
- A1: Ack-before-send veri kaybi kokten cozumu (auto_periodic ayrimi, ack_outbox, 5-hata deadletter, outbox_integrity_audit)
- A2: Tur-basi agent_bus gelen kutusu (acquire pending_inbox_count + automations_plan Adim 0)
- A3: Cok-yollu guvenilir alarm + gunluk standup yedegi (send_resilient_alert)
- A4: MCP bayat surec remediasyon raporu + mcp-session-refresh.ps1 dry-run & STOP korumasi
- B1: Pencere odak/baslik/bos-kare/PS-ortusme dogrulamasi + adil <=90sn kilit politikasi
- B2: Browse extension 3 kademeli kurtarma durum makinesi (build_recovery_plan)
- B3/C1: Join kadansi (4dk) vs 300sn guard & bekleme butcesi matamatiksel cakisma denetimi
- B4: browser/gui_patterns.js + scripts/comptia_bridge_code.js ack-after-send Node.js canli testi
- C2: Dinamik arastirma geri-basinc eszamanlilik kisitlamasi (next_research_agent)
- C3/F5: HTTP-siz spam on-elemesi (pre_filter_unchecked) + kuyruk orantili validate kapasitesi
- C4: CHANNEL_CONTRACT + research kanali yonlendirmesi + channel_discipline_audit
- D1: Watchdog P0 silent_outbox_data_loss alarmi
- D2/D3: Sifir-MCP independent-probe.ps1 + tek-komut fleet-control.ps1 (izole temp kokte)
- E1/E2/E3/F3: Kod degisikligisiz konu kaydi (hac-umre, turkiye-genel, butce, emlak + ozel otomotiv),
  fiyat/indirim bonusu, cok-konulu siniflandirma, grup aktiflik/boyut sinyali, konu-bazli source_health,
  lists.py konu CSV uretimi ve /api/topics + execute_fast CLI entegrasyonu.
"""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    __version__,
    agent_bus,
    agents,
    automations_plan,
    browse_health,
    cli,
    comptia,
    config,
    core,
    db,
    efficiency,
    mcp_server,
    priority,
    research,
    screenshot_guard,
    tab_lease,
    topics,
    validate,
    watchdog,
    web,
)


def _make_png(path, width=200, height=120, rgb=(30, 120, 60), multi_color=True):
    """Test icin gecerli PNG uretir (dis kutuphanesiz)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            if multi_color:
                r = (rgb[0] + (x * 3) % 180) % 256
                g = (rgb[1] + (y * 5) % 140) % 256
                b = (rgb[2] + ((x + y) * 2) % 160) % 256
            else:
                r, g, b = rgb
            raw.extend((r, g, b))

    def _chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 1)) + _chunk(b"IEND", b"")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(png)


class _IsolatedEnvMixin:
    def _setup_isolated_root(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)
        (self.tmp_root / "data").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "logs").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "reports").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "config.json", self.tmp_root / "config.json")
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        self._orig_pace = dict(config.PACE)
        config.ROOT = self.tmp_root
        config.CONFIG = json.loads((self.tmp_root / "config.json").read_text(encoding="utf-8"))
        config.PACE = config.CONFIG["pace"]
        self.conn = db.connect()
        db.init_db(self.conn)
        agents.ensure_agents(self.conn)

    def _teardown_isolated_root(self):
        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.CONFIG = self._orig_cfg
        config.PACE = self._orig_pace
        self._tmp.cleanup()


class Round4CoreTests(unittest.TestCase, _IsolatedEnvMixin):
    def setUp(self):
        self._setup_isolated_root()

    def tearDown(self):
        self._teardown_isolated_root()

    # ------------------------------------------------------------------ A1 + F1 + F4 + D1
    def test_a1_sync_preserves_custom_status_reports_and_ledger_detects_silent_loss(self):
        # 1) Ozel koordinator raporu status kanalina kuyruklanir (auto_periodic=False)
        rep1 = comptia.queue_message("Koordinator Ozel Rapor #1", kind="status", channel="status")
        rep2 = comptia.queue_message("Koordinator Ozel Rapor #2", kind="status", channel="status")
        self.assertTrue(rep1 and rep2)

        # 2) comptia.sync() 2 kez kosar: otomatik periyodik durum mesaji yenilenir ama rep1/rep2 ASLA silinmez!
        comptia.sync(self.conn)
        # Periyodik sure dolmus gibi yapip tekrar sync calistir
        st = comptia._state()
        st["last_status_at"] = (config.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
        comptia._save(comptia.STATE(), st)
        comptia.sync(self.conn)

        outbox = comptia._load(comptia.OUTBOX(), [])
        ids_in_outbox = {m["id"] for m in outbox}
        self.assertIn(rep1["id"], ids_in_outbox, "Ozel status raporu #1 sync() tarafindan silindi!")
        self.assertIn(rep2["id"], ids_in_outbox, "Ozel status raporu #2 sync() tarafindan silindi!")
        auto_periodic_items = [m for m in outbox if (m.get("meta") or {}).get("auto_periodic") is True]
        self.assertEqual(len(auto_periodic_items), 1, "Yalniz tek periyodik durum ozeti tutulmali")

        # 3) ack_outbox yalniz gonderilen mesaji dusurur, digerine dokunmaz
        ack_res = comptia.ack_outbox([rep1["id"]], delivery_meta="test_verified")
        self.assertEqual(ack_res["acked"], 1)
        audit_ok = comptia.outbox_integrity_audit()
        self.assertTrue(audit_ok["ok"])
        self.assertEqual(audit_ok["lost_messages_count"], 0)

        # 4) F4: 5 basarisiz gonderim sonrasi deadletter karantinasi (diger mesajlar etkilenmez)
        for attempt_i in range(1, 5):
            fr = comptia.record_send_failure(rep2["id"], reason="row_not_found", max_attempts=5)
            self.assertFalse(fr["quarantined"], f"Attempt {attempt_i} erken karantina oldu")
        fr5 = comptia.record_send_failure(rep2["id"], reason="row_not_found", max_attempts=5)
        self.assertTrue(fr5["quarantined"])
        dl = comptia._load(comptia.DEADLETTER(), [])
        self.assertTrue(any(m["id"] == rep2["id"] for m in dl))
        # Karantinaya alinan mesaj 'kayip' sayilmamali
        audit_dl = comptia.outbox_integrity_audit()
        self.assertTrue(audit_dl["ok"])
        self.assertEqual(audit_dl["deadletter_count"], 1)

        # 5) D1: Ack olmadan disaridan bir mesaj sessizce silinirse outbox_integrity_audit + watchdog P0 yakalar!
        rep3 = comptia.queue_message("Kritik Kayip Test Raporu", kind="status", channel="status")
        cur = [m for m in comptia._load(comptia.OUTBOX(), []) if m["id"] != rep3["id"]]
        comptia._save(comptia.OUTBOX(), cur)
        audit_bad = comptia.outbox_integrity_audit()
        self.assertFalse(audit_bad["ok"])
        self.assertEqual(audit_bad["lost_messages_count"], 1)
        self.assertEqual(audit_bad["lost_sample"][0]["id"], rep3["id"])

        wd = watchdog.check_health(self.conn)
        self.assertTrue(
            any(iss.get("severity") == "P0" and iss.get("code") == "silent_outbox_data_loss" for iss in wd["issues"]),
            f"Watchdog P0 silent_outbox_data_loss uretmedi: {wd['issues']}",
        )

    # ------------------------------------------------------------------ A2 + A3 + A4
    def test_a2_turn_start_inbox_and_canonical_prompts_step0(self):
        # Join ajanina mesaj birak
        agent_bus.post_message(
            "KOORDINATOR",
            "ses_d66faab96ffeE81PWuCHl0tN2U",
            "wa-join sekmesi kontrol edildi, bekleme butcesi 65 sn",
            tag="BILGI",
            target="JOIN",
            conn=self.conn,
        )
        acq = agents.acquire(self.conn, "join", 300, note="r4-test")
        self.assertTrue(acq["claimed"])
        self.assertGreaterEqual(acq.get("pending_inbox_count", 0), 1)
        self.assertTrue(acq.get("pending_inbox_preview"))

        plan = automations_plan.get_rebind_plan()
        for sp in plan["automations"]:
            prompt = sp.get("prompt") or ""
            if sp.get("key") == "comptia_bridge":
                self.assertIn("ack-after-send", prompt)
            else:
                self.assertIn("STOP-COORDINATOR.txt", prompt, f"{sp['key']} promptunda STOP kontrolu yok")
                self.assertIn("hajjbot_bus", prompt, f"{sp['key']} promptunda tur-basi inbox okuma yok")
        join_spec = next(sp for sp in plan["automations"] if sp["key"] == "join")
        self.assertEqual(join_spec["every"], "5 minutes")

    def test_a3_resilient_alert_and_standup_backup(self):
        res = agent_bus.send_resilient_alert(
            self.conn,
            source_role="DENETCI",
            source_session_id="ses_d63a02f6effeU79vfp0SCCxItY",
            title="Test Cok-Yollu Alarm",
            evidence="panel=ok, outbox=0",
            recommendation="izle",
            severity="P1",
            ensure_standup_backup=True,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["guaranteed_paths"])
        self.assertTrue((res.get("standup_backup") or {}).get("posted"))
        log_txt = (self.tmp_root / "logs" / "ajan-sohbet" / "opencode-ici-sohbet.md").read_text(encoding="utf-8")
        self.assertIn("Test Cok-Yollu Alarm", log_txt)
        self.assertIn("[OZET]", log_txt)

    def test_a4_mcp_health_remediation_and_refresh_script_safety(self):
        rep = mcp_server.mcp_health_report(include_processes=False)
        self.assertIn("remediation", rep)
        self.assertTrue(rep["remediation"].get("auto_fallback_ready"))
        self.assertIn("independent-probe.ps1", rep["remediation"].get("independent_probe_cmd", ""))

        # STOP-COORDINATOR.txt olustur -> mcp-session-refresh.ps1 -Apply guvenle reddetmeli (exit 2)
        (self.tmp_root / "STOP-COORDINATOR.txt").write_text("stopped for test\n", encoding="utf-8")
        ps_script = ROOT / "scripts" / "mcp-session-refresh.ps1"
        r_dry = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
        data_dry = json.loads(r_dry.stdout)
        self.assertEqual(data_dry["mode"], "dry_run")
        self.assertTrue(data_dry["stop_coordinator_active"])

        r_blk = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-Apply", "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_blk.returncode, 2)
        data_blk = json.loads(r_blk.stdout)
        self.assertEqual(data_blk["mode"], "blocked_by_stop_file")

    # ------------------------------------------------------------------ B1 + B2 + B3 + C1
    def test_b1_window_capture_verification_and_fair_lock_policy(self):
        pol = screenshot_guard.fair_lock_policy()
        self.assertLessEqual(pol["max_lock_ttl_sec"], 90)
        self.assertTrue(pol["fifo_fair_queue"])

        good_png = self.tmp_root / "logs" / "good.png"
        blank_png = self.tmp_root / "logs" / "blank.png"
        ps_png = self.tmp_root / "logs" / "ps_blue.png"
        _make_png(good_png, width=360, height=240, multi_color=True)
        _make_png(blank_png, width=360, height=240, rgb=(255, 255, 255), multi_color=False)
        _make_png(ps_png, width=360, height=240, rgb=(1, 36, 86), multi_color=False)

        v_ok = screenshot_guard.verify_window_capture(
            good_png, expected_title=r"WhatsApp", captured_title="WhatsApp - Chrome"
        )
        self.assertTrue(v_ok["ok"], v_ok)

        v_wrong_title = screenshot_guard.verify_window_capture(
            good_png, expected_title=r"WhatsApp", captured_title="Antigravity IDE"
        )
        self.assertFalse(v_wrong_title["ok"])
        self.assertTrue(any("window_title_mismatch" in r for r in v_wrong_title["reasons"]))

        v_blank = screenshot_guard.verify_window_capture(
            blank_png, expected_title=r"WhatsApp", captured_title="WhatsApp"
        )
        self.assertFalse(v_blank["ok"])

        v_ps = screenshot_guard.verify_window_capture(
            ps_png, expected_title=r"WhatsApp", captured_title="WhatsApp"
        )
        self.assertFalse(v_ps["ok"])

    def test_b2_browse_3_tier_recovery_state_machine(self):
        p0 = browse_health.build_recovery_plan({"state": "healthy", "target_storm": False})
        self.assertEqual(p0["tier"], 0)
        self.assertFalse(p0["auto_executable"])

        p1 = browse_health.build_recovery_plan({"state": "zombie_half_open", "target_storm": False})
        self.assertEqual(p1["tier"], 1)
        self.assertTrue(p1["auto_executable"])
        self.assertTrue(p1["wa_tab_safe"])
        self.assertFalse(p1["requires_user_approval"])
        self.assertTrue(any("Tier 3" in s and "KULLANICI ONAYI" in s for s in p1["steps"]))

        p2 = browse_health.build_recovery_plan({"state": "healthy", "target_storm": True, "active_targets": 8})
        self.assertEqual(p2["tier"], 2)
        self.assertEqual(p2["action"], "trim_excess_research_tabs")

    def test_b3_c1_join_cadence_clash_detection_and_fix(self):
        # Eski 45sn bekleme butcesi + 4dk aralik + 300sn guard = 60sn > 45sn CAKISMA!
        config.CONFIG["pace"]["min_interval_seconds"] = 300
        config.CONFIG["pace"]["join_wait_budget_seconds"] = 45
        config.CONFIG["agent_schedules"]["join"]["interval_minutes"] = 4
        clash = tab_lease.lease_cadence_audit(self.conn)
        self.assertTrue(clash["cadence_clash"])
        self.assertEqual(clash["shortfall_seconds"], 60)

        # Yeni 65sn butce (veya 5dk aralik) -> cakisma YOK!
        config.CONFIG["pace"]["join_wait_budget_seconds"] = 65
        ok_budget = tab_lease.lease_cadence_audit(self.conn)
        self.assertFalse(ok_budget["cadence_clash"])

        wb_join = tab_lease.wait_budget_plan("join")
        wb_bridge = tab_lease.wait_budget_plan("bridge")
        self.assertEqual(wb_join["wait_budget_seconds"], 65)
        self.assertLessEqual(wb_bridge["wait_budget_seconds"], 20)

        eff_cad = efficiency.cadence_alignment_audit(self.conn)
        self.assertIn("today_skip_ratio_pct", eff_cad)
        self.assertFalse(eff_cad["cadence_clash"])

    # ------------------------------------------------------------------ B4 + A1 JS E2E
    def test_b4_gui_patterns_and_bridge_ack_after_send_nodejs(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary bulunamadi")

        gui_js = str(ROOT / "browser" / "gui_patterns.js").replace("\\", "\\\\")
        bridge_js = str(ROOT / "scripts" / "comptia_bridge_code.js").replace("\\", "\\\\")

        js_test = f"""
        const assert = require('assert');
        const fs = require('fs');
        const gp = require('{gui_js}');

        // 1) gui_patterns.js kontrolleri
        const rowExpr = gp.buildRowClickTargetExpr(['HajjBot · Durum & Rapor']);
        assert(rowExpr.includes('elementFromPoint'), 'rowExpr elementFromPoint icermeli');
        const hdrExpr = gp.buildActiveChatVerifyExpr();
        assert(hdrExpr.includes('#main') && hdrExpr.includes("querySelector('header')"), 'hdrExpr #main + header icermeli');

        (async () => {{
          let evalCalls = [];
          const mockCtx = {{
            evalExpr: async (expr) => {{
              evalCalls.push(expr);
              if (expr.includes('has_composer')) {{
                return JSON.stringify({{ has_main: true, header: 'HajjBot · Durum & Rapor', has_composer: true, composer_len: 0 }});
              }}
              if (expr.includes('insertText')) {{
                return 'OK';
              }}
              if (expr.includes('innerText||el.textContent')) {{
                return JSON.stringify({{ tx: 'Merhaba Round 4' }});
              }}
              return 'OK';
            }},
            pressKey: async () => ({{ ok: true }}),
          }};
          const sendRes = await gp.sendVerifiedMessage(mockCtx, 'Merhaba Round 4', ['HajjBot · Durum & Rapor']);
          assert.strictEqual(sendRes.ok, true, 'sendVerifiedMessage basarili olmali: ' + JSON.stringify(sendRes));

          const mockBrowse = {{
            snapshot: async () => ({{ snapshot: '- button "Submit image" [ref=e42]' }}),
            click: async (args) => ({{ ok: true, ref: args.ref }}),
          }};
          const clickRes = await gp.clickExactButtonFromSnapshot(mockBrowse, 'tab-1', ['Submit image']);
          assert.strictEqual(clickRes.ok, true, 'clickExactButtonFromSnapshot basarili olmali: ' + JSON.stringify(clickRes));
          assert.strictEqual(clickRes.ref, 'e42');

          // 2) comptia_bridge_code.js kaynak dogrulamasi: ack-after-send ve fail-outbox var, kor toplu overwrite yok!
          const bsrc = fs.readFileSync('{bridge_js}', 'utf8');
          assert(bsrc.includes('ackOutboxSingle'), 'bridge ackOutboxSingle icermeli');
          assert(bsrc.includes('failOutboxSingle'), 'bridge failOutboxSingle icermeli');
          assert(bsrc.includes('ack-outbox'), 'bridge ack-outbox CLI fallback icermeli');
          assert(bsrc.includes('fail-outbox'), 'bridge fail-outbox CLI fallback icermeli');
          console.log(JSON.stringify({{ ok: true, eval_calls: evalCalls.length }}));
        }})().catch(e => {{ console.error(e); process.exit(1); }});
        """
        r = subprocess.run([node_bin, "-e", js_test], capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, f"Node test failed:\nSTDOUT:{r.stdout}\nSTDERR:{r.stderr}")
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(out["ok"])

    # ------------------------------------------------------------------ C2 + C3 + C4 + F5
    def test_c2_research_dynamic_backpressure_concurrency_cap(self):
        # 3 ana arama motorunu 429 cooldown'a sok -> recommended_concurrency == 1 olmali
        for src in ("google", "duckduckgo", "bing"):
            for _ in range(3):
                efficiency.record_source_outcome(self.conn, src, "429")
        bp = efficiency.research_backpressure_status(self.conn)
        self.assertTrue(bp["throttled"])
        self.assertEqual(bp["recommended_concurrency"], 1)

        # 1 arastirma ajani kilitle -> 2. cagri research_backpressure_throttled ile durdurulmali
        c1 = agents.next_research_agent(self.conn, note="slot1", enforce_backpressure=True)
        self.assertTrue(c1["claimed"])
        c2 = agents.next_research_agent(self.conn, note="slot2", enforce_backpressure=True)
        self.assertFalse(c2["claimed"])
        self.assertEqual(c2["reason"], "research_backpressure_throttled")

    def test_c3_f5_pre_validate_zero_http_spam_filter_and_capacity(self):
        now_s = config.now_iso()
        # 1 spam (webinar/forex) + 1 gecerli hac/umre unchecked ekle
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,hint,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("SPAMCODE11111111111111", "https://chat.whatsapp.com/SPAMCODE11111111111111", "Free Forex Crypto Webinar Signals", "en", "Global", "test", "", "unchecked", now_s, now_s, now_s),
        )
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,hint,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("HAJJCODE22222222222222", "https://chat.whatsapp.com/HAJJCODE22222222222222", "Türkiye Umre Kafilesi 2027", "tr", "Türkiye", "test", "", "unchecked", now_s, now_s, now_s),
        )
        self.conn.commit()

        cap = validate.recommended_validate_capacity(self.conn)
        self.assertEqual(cap["unchecked"], 2)
        self.assertEqual(cap["recommended_batch_limit"], 2)
        self.assertEqual(cap["mode"], "full_throughput")

        called_codes = []

        def _fake_check(code):
            called_codes.append(code)
            return (code, "VALID", "Türkiye Umre Kafilesi 2027")

        with mock.patch.object(validate, "check_code", side_effect=_fake_check):
            res = validate.validate_and_apply(self.conn, all_unchecked=True, pre_filter=True)

        self.assertEqual(res["pre_filtered_spam"], 1)
        self.assertEqual(called_codes, ["HAJJCODE22222222222222"], "Spam koda HIC HTTP atilmamali!")
        st_spam = self.conn.execute("SELECT status FROM groups WHERE code='SPAMCODE11111111111111'").fetchone()["status"]
        st_hajj = self.conn.execute("SELECT status FROM groups WHERE code='HAJJCODE22222222222222'").fetchone()["status"]
        self.assertEqual(st_spam, "skipped_irrelevant")
        self.assertEqual(st_hajj, "pending_check")

    def test_c4_channel_contract_and_research_routing(self):
        self.assertIn("research", comptia.CHANNEL_CONTRACT)
        it = comptia.queue_message("Paket verim ozeti: 12 yeni kod", kind="research_digest")
        self.assertEqual(it["channel"], "research")
        disc = comptia.channel_discipline_audit()
        self.assertTrue(disc["ok"])
        self.assertEqual(disc["ledger_enqueued_by_channel"]["research"], 1)

    # ------------------------------------------------------------------ D2 + D3
    def test_d2_d3_independent_probe_and_fleet_control_scripts(self):
        # D2: Sifir-MCP independent-probe.ps1 izole temp kokte
        probe_ps = ROOT / "scripts" / "independent-probe.ps1"
        r_probe = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(probe_ps), "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_probe.returncode, 0, f"independent-probe failed: {r_probe.stderr}\n{r_probe.stdout}")
        pdata = json.loads(r_probe.stdout)
        self.assertTrue(pdata["ok"], pdata)
        self.assertEqual(pdata["probe_mode"], "independent_out_of_band_no_mcp")
        self.assertTrue(pdata["snapshot"]["db_exists"])
        self.assertIn("outbox_integrity", pdata["snapshot"])

        # D3: Tek-komut fleet-control.ps1 (status -> suspend -DryRun -> suspend -> resume izole temp kokte!)
        fc_ps = ROOT / "scripts" / "fleet-control.ps1"
        r_dry = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(fc_ps), "-Action", "suspend", "-DryRun", "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
        self.assertFalse((self.tmp_root / "STOP-COORDINATOR.txt").exists(), "-DryRun STOP dosyasi yazmamali!")

        r_sus = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(fc_ps), "-Action", "suspend", "-Reason", "unit-test", "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_sus.returncode, 0, r_sus.stderr)
        self.assertTrue((self.tmp_root / "STOP-COORDINATOR.txt").exists())
        self.assertTrue(bool(db.get_state(self.conn, "paused", False)))

        r_res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(fc_ps), "-Action", "resume", "-Reason", "unit-test-done", "-Root", str(self.tmp_root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        self.assertEqual(r_res.returncode, 0, r_res.stderr)
        self.assertFalse((self.tmp_root / "STOP-COORDINATOR.txt").exists())
        self.assertFalse(bool(db.get_state(self.conn, "paused", True)))

    # ------------------------------------------------------------------ E1 + E2 + E3 + F3
    def test_e1_e2_e3_topic_agnostic_discovery_scoring_activity_and_lists(self):
        # 1) 4 yerlesik konu hazir, varsayilan aktif konu 'hac-umre'
        t_list = topics.list_topics()
        slugs = {t["slug"] for t in t_list}
        self.assertTrue({"hac-umre", "turkiye-genel", "butce", "emlak"}.issubset(slugs))
        self.assertEqual(topics.get_active_topic(self.conn)["slug"], "hac-umre")

        # 2) 'butce' konusu: fiyat/indirim bonusu testi (%50 + TL + sicak firsat > sade butce)
        s_rich = topics.score_topic_relevance(
            {"code": "B1", "name": "Sıcak Fırsat %50 İndirim Aktüel 100 TL Kupon", "lang": "tr"},
            topic_slug="butce",
        )
        s_plain = topics.score_topic_relevance(
            {"code": "B2", "name": "Bütçe Sohbet Grubu", "lang": "tr"},
            topic_slug="butce",
        )
        self.assertTrue(s_rich["passed"] and s_plain["passed"])
        self.assertGreater(s_rich["score_delta"], s_plain["score_delta"])
        self.assertTrue(any(b["name"] == "price_discount_marker" for b in s_rich["bonus_signals"]))

        # 3) 'emlak' + F3 cok-konulu siniflandirma (hem butce/kelepir hem emlak)
        multi_hits = topics.classify_group_topics(
            {"code": "E1", "name": "Sahibinden Kelepir 3+1 Kiralık Daire Fırsat İndirim", "lang": "tr"}
        )
        hit_slugs = {h["topic"] for h in multi_hits}
        self.assertIn("emlak", hit_slugs)
        self.assertIn("butce", hit_slugs)

        # 4) E1: KOD DEGISIKLIGI OLMADAN yeni konu kaydet ('otomotiv') -> aktif yap -> priority + gate + recipes + prompt!
        reg = topics.register_topic(
            {
                "slug": "otomotiv",
                "title": "Otomotiv & İkinci El Araç",
                "positive_keywords": ["araba", "otomobil", "galeri", "ikinci el araç", "yedek parça"],
                "search_terms": ["ikinci el araba alım satım whatsapp grubu"],
                "bonus_signals": [{"name": "owner_car", "pattern": r"sahibinden|hasarsız", "weight": 9.0}],
            }
        )
        self.assertTrue(reg["ok"])
        topics.set_active_topic(self.conn, "otomotiv")
        self.assertEqual(topics.get_active_topic(self.conn)["slug"], "otomotiv")

        now_s = config.now_iso()
        old_msg_s = (config.now() - timedelta(days=120)).isoformat(timespec="seconds")
        fresh_msg_s = (config.now() - timedelta(hours=2)).isoformat(timespec="seconds")

        # 2 otomotiv grubu (biri buyuk+aktif, biri olu 3 uyeli) + 1 alakasiz grup
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("AUTO_BIG_1111111111111", "https://chat.whatsapp.com/AUTO_BIG_1111111111111", "Sahibinden Hasarsız İkinci El Araba", "tr", "Türkiye", "test", "pending_check", "otomotiv", now_s, now_s, now_s),
        )
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("AUTO_DEAD_222222222222", "https://chat.whatsapp.com/AUTO_DEAD_222222222222", "Otomobil Sohbet", "tr", "Türkiye", "test", "pending_check", "otomotiv", now_s, now_s, now_s),
        )
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("OFFTOPIC_3333333333333", "https://chat.whatsapp.com/OFFTOPIC_3333333333333", "Yemek Tarifleri Pasta", "tr", "Türkiye", "test", "pending_check", "hac-umre", now_s, now_s, now_s),
        )
        self.conn.commit()

        # E3 aktiflik/boyut sinyallerini DB'ye yaz
        u_big = topics.update_group_activity(self.conn, "AUTO_BIG_1111111111111", member_count=420, last_message_at=fresh_msg_s, topic="otomotiv")
        u_dead = topics.update_group_activity(self.conn, "AUTO_DEAD_222222222222", member_count=3, last_message_at=old_msg_s, topic="otomotiv")
        self.assertGreater(u_big["activity_score"], u_dead["activity_score"])

        # Priority secimi aktif 'otomotiv' konusuna gore buyuk+aktif grubu #1 yapmali, alakasiz grubu elemeli!
        cands = priority.select_candidates(self.conn, limit=5, include_score=True)
        cand_codes = [c["code"] for c in cands]
        self.assertIn("AUTO_BIG_1111111111111", cand_codes)
        self.assertNotIn("OFFTOPIC_3333333333333", cand_codes)
        self.assertEqual(cand_codes[0], "AUTO_BIG_1111111111111")

        # Kalite kapisi konu-agnostik calismali
        g_ok = efficiency.check_join_quality_gate({"code": "AUTO_BIG_1111111111111", "name": "Sahibinden Araba"}, topic="otomotiv")
        g_no = efficiency.check_join_quality_gate({"code": "OFFTOPIC_3333333333333", "name": "Yemek Tarifleri"}, topic="otomotiv")
        self.assertTrue(g_ok["passed"])
        self.assertFalse(g_no["passed"])

        # Dinamik recete + prompt uretimi
        rec = topics.build_topic_recipes("otomotiv")
        self.assertTrue(rec["ok"] and rec["count"] >= 3)
        self.assertTrue(any("chat.whatsapp.com" in r["query"] for r in rec["recipes"]))
        pr = research.render_topic_agent_prompt("otomotiv")
        self.assertIn("Otomotiv", pr)
        self.assertIn("owner_car", pr)
        self.assertIn("topic-otomotiv.txt", pr)

        # E3: Konu-bazli source_health izolasyonu ('butce' 429 blokaji 'hac-umre'yi kirletmez)
        for _ in range(3):
            efficiency.record_source_outcome(self.conn, "instagram", "429", topic="butce")
        sh_butce = efficiency.get_source_health(self.conn, topic="butce")
        sh_hac = efficiency.get_source_health(self.conn, topic="hac-umre")
        self.assertIn("instagram", sh_butce["blocked_sources"])
        self.assertNotIn("instagram", sh_hac["blocked_sources"])

        # CLI execute_fast + Web /api/topics + /api/outbox-integrity + /api/cadence-audit
        h1, p1, _ = cli.execute_fast(["topics", "list"])
        self.assertTrue(h1 and p1["ok"] and p1["active_topic"] == "otomotiv")
        h2, p2, _ = cli.execute_fast(["comptia", "integrity"])
        self.assertTrue(h2 and p2["ok"])
        h3, p3, _ = cli.execute_fast(["tab-lease", "cadence-audit"])
        self.assertTrue(h3 and "cadence_clash" in p3)
        h4, p4, _ = cli.execute_fast(["efficiency", "validate-capacity"])
        self.assertTrue(h4 and p4["ok"])

        fl = web.api_fleet(self.conn)
        self.assertEqual(fl["version"], __version__)
        self.assertEqual(fl["active_topic"], "otomotiv")
        self.assertIn("outbox_integrity", fl)
        self.assertIn("cadence_audit", fl)

        # scripts/lists.py izole DB + cikti klasorunde konu-*.csv uretimi (canli lists/ dokunulmaz!)
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("BUTCE_JOIN_44444444444", "https://chat.whatsapp.com/BUTCE_JOIN_44444444444", "BİM A101 Aktüel %40 İndirim", "tr", "Türkiye", "test", "joined", "butce", now_s, now_s, now_s),
        )
        self.conn.commit()
        tmp_out = self.tmp_root / "lists_out"
        env = dict(os.environ)
        env["HAJJBOT_ROOT"] = str(self.tmp_root)
        env["PYTHONPATH"] = str(ROOT / "src")
        r_lst = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "scripts" / "lists.py"), "--db", str(self.tmp_root / "data" / "hajjbot.sqlite3"), "--out", str(tmp_out)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=25,
        )
        self.assertEqual(r_lst.returncode, 0, f"lists.py failed: {r_lst.stderr}\n{r_lst.stdout}")
        self.assertTrue((tmp_out / "konu-butce.csv").exists())
        self.assertTrue((tmp_out / "konu-otomotiv.csv").exists())
        kat_json = json.loads((tmp_out / "kategoriler.json").read_text(encoding="utf-8"))
        self.assertTrue(any(k["slug"] == "butce" and k["gonderilebilir"] >= 1 for k in kat_json.get("konu_listeleri", [])))


if __name__ == "__main__":
    unittest.main()
