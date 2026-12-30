# -*- coding: utf-8 -*-
"""Round 5 Mega Paket (HajjBot v2.17.0) kapsamli dogrulama testleri — Madde 1..10.

Kapsam:
- M1: Rol siniri + tur-basi inbox + zero-llm on-kapi promptlari + Denetci<->Supervizor karsilikli izleme
- M2: Rol izin enforcement + PIN gorunurlugu (data/pinned_sessions.json) + cocuk oturum reaper (STOP korumali)
- M3: tab_lease oncelik adaleti (yuksek oncelik kuyruktayken dusuk engel + anti-starvation aging/yield),
      P50/P95/P99 metrikleri, auto-scale validate, zero-LLM pre-gate & deterministik calistirici
- M4: Sonuc-ogrenmeli join kalite kapisi (readonly/stale-season/kopya already_member baskilama) +
      browser/wa_lists_flow.js parcali checkpoint (CHUNK_SIZE=5) Node.js testi
- M5: Ajanlar Konusuyor tek-atis kurulum sozlesmesi + gunluk auto_standup + imza uyum denetimi
- M6: PNG metin/kontrast yogunluk analizi + 14-oturum hizli capture-batch spesifikasyonu
- M7: browse_health extension_lifecycle_report + 0-navigasyon WA keepalive pingi + tum 4 WA akisinda 0 browse.navigate
- M8: Token ekonomisi >=%50 dusus olcumu (compact fleet, compact watchdog, delta-hash, prefix-cache compact prompt,
      snapshot/log trimmer, Web /api/fleet?compact=1 & /api/token-economy & execute_fast)
- M9: 4 yerlesik konu (hac-umre, turkiye-genel, butce, emlak) hazirlik benchmark'i + konu-bazli source_health
"""

import json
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
    db,
    efficiency,
    identities,
    outcome_learner,
    priority,
    research,
    screenshot_guard,
    tab_lease,
    token_economy,
    topics,
    validate,
    watchdog,
    web,
    zero_llm,
)


def _make_png(path, width=360, height=240, rich_text=True):
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            if rich_text:
                # Baslik seridi + yuksek kontrastli metin/UI kenarlari simule et
                if (x // 6 + y // 10) % 2 == 0 and (y < 30 or (x % 12 < 4)):
                    r, g, b = 20, 25, 30
                else:
                    r, g, b = 235, 240, 245
            else:
                r, g, b = 245, 245, 245
            raw.extend((r, g, b))

    def _chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 1)) + _chunk(b"IEND", b"")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(png)


class Round5MegaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)
        (self.tmp_root / "data").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "reports").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "research").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "config.json", self.tmp_root / "config.json")
        shutil.copy(ROOT / "research" / "AGENT_TEMPLATE.md", self.tmp_root / "research" / "AGENT_TEMPLATE.md")
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        self._orig_pace = dict(config.PACE)
        config.ROOT = self.tmp_root
        config.CONFIG = json.loads((self.tmp_root / "config.json").read_text(encoding="utf-8"))
        config.CONFIG.setdefault("queue_priority", {})["tr_only_join"] = False
        config.PACE = config.CONFIG["pace"]
        self.conn = db.connect()
        db.init_db(self.conn)
        agents.ensure_agents(self.conn)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.CONFIG = self._orig_cfg
        config.PACE = self._orig_pace
        self._tmp.cleanup()

    def _insert_group(self, code, name, status="pending_check", lang="tr", source="websearch", topic="hac-umre"):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,hint,status,topic,found_at,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, f"https://chat.whatsapp.com/{code}", name, lang, "Türkiye", source, "", status, topic, now_s, now_s, now_s),
        )

    # ------------------------------------------------------------------ Madde 1
    def test_m1_role_contract_prompts_and_mutual_watch(self):
        self.assertEqual(__version__, config.CONFIG["version"])
        specs = automations_plan.build_canonical_specs()
        for sp in specs:
            self.assertIn("role_contract", sp)
            if sp["key"] != "comptia_bridge":
                self.assertIn("[ROL SINIRI", sp["prompt"])
                self.assertIn("STOP-COORDINATOR.txt", sp["prompt"])
                self.assertIn("hajjbot_bus", sp["prompt"])
        wd = watchdog.check_health(self.conn)
        self.assertIn("mutual_watch", wd)
        self.assertIn("independent-probe.ps1", wd["mutual_watch"]["independent_probe_cmd"])
        self.assertIn("signature_compliance", wd)

    # ------------------------------------------------------------------ Madde 2
    def test_m2_role_permissions_pin_visibility_and_child_reaper(self):
        self.assertFalse(identities.check_role_permission("SUPERVIZOR", "heal")["allowed"])
        self.assertTrue(identities.check_role_permission("DENETCI", "heal")["allowed"])
        self.assertFalse(identities.check_role_permission("ARASTIRMA", "wa_tab")["allowed"])
        self.assertTrue(identities.check_role_permission("JOIN", "wa_tab")["allowed"])
        self.assertFalse(identities.check_role_permission("JOIN", "open_wa_tab")["allowed"])

        pv = identities.pin_visibility_report(sync_mirror=True)
        self.assertTrue(pv["ok"])
        self.assertGreaterEqual(pv["pinned_count"], 12)
        self.assertTrue((self.tmp_root / "data" / "pinned_sessions.json").exists())

        # STOP dosyasi varken session-reaper.ps1 -Apply exit 2 ile guvenle reddetmeli
        (self.tmp_root / "STOP-COORDINATOR.txt").write_text("stop\n", encoding="utf-8")
        reaper = ROOT / "scripts" / "session-reaper.ps1"
        r_blk = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(reaper), "-Apply", "-Root", str(self.tmp_root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        self.assertEqual(r_blk.returncode, 2)
        self.assertEqual(json.loads(r_blk.stdout)["mode"], "blocked_by_stop_file")

    # ------------------------------------------------------------------ Madde 3 (Fair tab_lease + Zero-LLM + P50/P95 + Auto-scale)
    def test_m3_tab_lease_anti_starvation_aging_and_priority_reservation(self):
        # 1) Kuyrukta yuksek oncelikli 'join' (100) varken 'liste' (30) one gecememeli!
        now_s = config.now_iso()
        db.set_state(self.conn, tab_lease.QUEUE_KEY, [{"owner": "join", "priority": 100, "purpose": "join_wait", "enqueued_at": now_s}])
        self.conn.commit()
        r_low = tab_lease.acquire(self.conn, "liste", lease_seconds=90, enqueue_if_busy=False)
        self.assertFalse(r_low["acquired"])
        self.assertEqual(r_low["reason"], "higher_priority_waiting")
        self.assertEqual(r_low["waiting_owner"], "join")

        # 2) Anti-starvation yaslanma: 'bridge' (80) 130 sn beklediyse etkin onceligi 80 + 30 = 110 > join (100) olur!
        old_enq = (config.now() - timedelta(seconds=130)).isoformat(timespec="seconds")
        db.set_state(self.conn, tab_lease.QUEUE_KEY, [{"owner": "bridge", "priority": 80, "purpose": "outbox", "enqueued_at": old_enq}])
        self.conn.commit()
        r_join_blocked = tab_lease.acquire(self.conn, "join", lease_seconds=120, enqueue_if_busy=False)
        self.assertFalse(r_join_blocked["acquired"])
        self.assertEqual(r_join_blocked["reason"], "higher_priority_waiting")
        self.assertEqual(r_join_blocked["waiting_owner"], "bridge")
        self.assertGreater(r_join_blocked["waiting_effective_priority"], 100)

        # 3) Ardisik 2 join kirasi + 50 sn bekleyen liste -> join 3. turda fairness_yield ile yol verir!
        db.set_state(self.conn, tab_lease.QUEUE_KEY, [])
        db.set_state(self.conn, tab_lease.FAIRNESS_KEY, {"last_owner": "join", "consecutive_grants": 2, "total_grants": {"join": 2}})
        wait50 = (config.now() - timedelta(seconds=50)).isoformat(timespec="seconds")
        db.set_state(self.conn, tab_lease.QUEUE_KEY, [{"owner": "liste", "priority": 30, "purpose": "wa_list", "enqueued_at": wait50}])
        self.conn.commit()
        # liste etkin oncelik 30 < 100 ama join 2 ardisik kira aldi ve liste >=45s bekliyor -> yield!
        r_yield = tab_lease.acquire(self.conn, "join", lease_seconds=120, enqueue_if_busy=False)
        self.assertFalse(r_yield["acquired"])
        self.assertEqual(r_yield["reason"], "fairness_yield_to_starving_waiter")
        self.assertEqual(r_yield["yield_to"], "liste")

    def test_m3_zero_llm_pre_gate_deterministic_runners_and_p50_p95(self):
        # 1) chat bos inbox -> needs_llm=False (0 token!)
        g_chat0 = zero_llm.evaluate_turn(self.conn, "chat")
        self.assertFalse(g_chat0["needs_llm"])
        self.assertEqual(g_chat0["action"], "skip_empty_inbox")

        # 2) chat inbox dolu -> needs_llm=True
        comptia.mark_inbox_message({"id": "u1", "text": "durum", "received_at": config.now_iso()})
        g_chat1 = zero_llm.evaluate_turn(self.conn, "chat")
        self.assertTrue(g_chat1["needs_llm"])

        # 3) report deterministik 0-LLM calistirma -> report-latest.md + gunluk [OZET] standup yazar!
        g_rep = zero_llm.evaluate_turn(self.conn, "report", execute_deterministic=True)
        self.assertTrue(g_rep["executed_deterministic"])
        self.assertFalse(g_rep["needs_llm"])
        self.assertTrue((self.tmp_root / "logs" / "report-latest.md").exists())

        # 4) validate auto_scale=True + zero-LLM
        self._insert_group("VALAUTO111111111111111", "Umre Kafilesi 2027", status="unchecked")
        self._insert_group("VALSPAM222222222222222", "Forex Crypto Webinar Signals", status="unchecked")
        self.conn.commit()
        with mock.patch.object(validate, "check_code", return_value=("VALAUTO111111111111111", "VALID", "Umre Kafilesi 2027")):
            g_val = zero_llm.evaluate_turn(self.conn, "validate", execute_deterministic=True)
        self.assertTrue(g_val["executed_deterministic"])
        self.assertEqual(g_val["validate"]["pre_filtered_spam"], 1)
        self.assertEqual(g_val["validate"]["promoted"], 1)

        # 5) zero-llm-gate.ps1 exit kodlari: report=0 (needs_llm=False), chat(dolu)=10 (needs_llm=True)
        gate_ps = ROOT / "scripts" / "zero-llm-gate.ps1"
        r0 = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(gate_ps), "-Role", "report", "-Root", str(self.tmp_root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        self.assertEqual(r0.returncode, 0, r0.stdout)
        r10 = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(gate_ps), "-Role", "chat", "-Root", str(self.tmp_root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
        self.assertEqual(r10.returncode, 10, r10.stdout)

        # 6) efficiency P50/P95/P99 metrikleri
        t0 = (config.now() - timedelta(seconds=25)).isoformat(timespec="seconds")
        t1 = config.now_iso()
        self.conn.execute("INSERT INTO agent_runs(agent,started_at,ended_at,status,summary) VALUES('join',?,?, 'done','ok')", (t0, t1))
        self.conn.commit()
        em = efficiency.compute_agent_metrics(self.conn)
        jm = next(a for a in em["agents"] if a["agent"] == "join")
        self.assertIn("p50_duration_sec", jm)
        self.assertIn("p95_duration_sec", jm)
        self.assertIn("p99_duration_sec", jm)

    # ------------------------------------------------------------------ Madde 4 (Outcome Learner)
    def test_m4_outcome_learner_suppresses_readonly_stale_and_duplicate_already_member(self):
        # Gecmis gercek sonuclari ekle
        self._insert_group("OLDJOIN111111111111111", "Karayolu Umre TÜRKİYE", status="already_member")
        self._insert_group("OLDRO11111111111111111", "PDM HAJJ AND UMRAH VIDEOS", status="joined_readonly")
        self._insert_group("OLDRO22222222222222222", "AHMAD TICKETS GROUP FARE", status="joined_readonly")
        # 4 yeni pending_check adayi: 1 temiz, 1 kopya already_member adi, 1 readonly videos tuzagi, 1 eski 1443 sezonu
        self._insert_group("CLEAN_UMRE_2027_111111", "Bireysel Umre Kafilesi 2027", status="pending_check")
        self._insert_group("DUP_KARAYOLU_222222222", "Karayolu Umre TÜRKİYE", status="pending_check")
        self._insert_group("RO_VIDEOS_333333333333", "Hajj Umrah Videos Broadcast", status="pending_check")
        self._insert_group("STALE_1443_44444444444", "حملة طريق الهجرتين حج١٤٤٣", status="pending_check", lang="ar")
        self.conn.commit()

        tr = outcome_learner.train_outcome_model(self.conn)
        self.assertTrue(tr["ok"])
        self.assertGreaterEqual(tr["known_member_names_count"], 3)

        cands = priority.select_candidates(self.conn, limit=4, include_score=True)
        # Temiz 2027 umre grubu kesinlikle #1 secilmeli, kopya Karayolu en geride olmali!
        self.assertEqual(cands[0]["code"], "CLEAN_UMRE_2027_111111")
        scores = {c["code"]: c["priority_score"] for c in cands}
        self.assertGreater(scores["CLEAN_UMRE_2027_111111"], scores["DUP_KARAYOLU_222222222"] + 25.0)
        self.assertGreater(scores["CLEAN_UMRE_2027_111111"], scores["RO_VIDEOS_333333333333"] + 15.0)
        self.assertGreater(scores["CLEAN_UMRE_2027_111111"], scores["STALE_1443_44444444444"] + 15.0)

        # efficiency.check_join_quality_gate outcome_model ile kopya already_member'i engellemeli
        om = outcome_learner.load_outcome_model(self.conn)
        gate_dup = efficiency.check_join_quality_gate({"code": "DUP_KARAYOLU_222222222", "name": "Karayolu Umre TÜRKİYE", "_outcome_model": om})
        self.assertFalse(gate_dup["passed"])
        self.assertIn("duplicate_already_member_name", gate_dup["reason"])

    # ------------------------------------------------------------------ Madde 4 + 5 + 7 (Node.js WA Lists + 4 WA Flows)
    def test_m4_m5_m7_wa_lists_chunked_agents_chat_and_zero_navigate_all_flows(self):
        # 1) Ajanlar Konusuyor tek-atis kurulum sozlesmesi & imza uyum denetimi
        ag_setup = comptia.prepare_agents_chat_setup()
        self.assertTrue(ag_setup["ok"])
        self.assertEqual(ag_setup["channel"], "agents_chat")
        self.assertEqual(ag_setup["single_attempt_contract"]["max_attempts"], 1)

        agent_bus.post_message("KOORDINATOR", "ses_d66faab96ffeE81PWuCHl0tN2U", "Round 5 imza testi", tag="GOZLEM", conn=self.conn)
        sa = agent_bus.signature_compliance_audit()
        self.assertTrue(sa["ok"])
        self.assertEqual(sa["compliance_pct"], 100.0)

        # 2) Node.js ile wa_lists_flow.js parcali checkpoint (12 uye -> 3 dilim 5+5+2) + tum 4 WA akisinda 0 browse.navigate!
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary bulunamadi")

        wl_js = str(ROOT / "browser" / "wa_lists_flow.js").replace("\\", "\\\\")
        cg_js = str(ROOT / "browser" / "create_groups_flow.js").replace("\\", "\\\\")
        jf_js = str(ROOT / "browser" / "join_flow.js").replace("\\", "\\\\")
        br_js = str(ROOT / "scripts" / "comptia_bridge_code.js").replace("\\", "\\\\")

        js_code = f"""
        const assert = require('assert');
        const fs = require('fs');
        const wl = require('{wl_js}');

        // Unicode / Arapca hareke / emoji / Turkce I-i eslestirme
        assert.strictEqual(wl.namesMatch('حَجّاج تكتل بشروا 🕋', 'حجاج تكتل بشروا'), true);
        assert.strictEqual(wl.namesMatch('Bala Diyanet Gençlik', 'BALA DIYANET GENCLIK'), true);

        // 4 WA akisinin hicbirinde tools.browse.navigate olmamali!
        for (const f of ['{wl_js}', '{cg_js}', '{jf_js}', '{br_js}']) {{
          const src = fs.readFileSync(f, 'utf8');
          assert(!src.includes('tools.browse.navigate'), 'YASAK tools.browse.navigate bulundu: ' + f);
        }}
        assert(fs.readFileSync('{cg_js}', 'utf8').includes('HAJJBOT_ONLY_CHANNELS'));

        // Parcali checkpoint (12 uye, CHUNK_SIZE=5 -> 3 kaydetme, lease acquire+hb+release)
        (async () => {{
          let acquired = 0, released = 0, hb = 0, savedClicks = 0;
          const members = Array.from({{length: 12}}, (_, i) => 'حجاج مجموعة رقم ' + (i + 1));
          const ctx = {{
            acquireLease: async () => {{ acquired++; return {{ acquired: true, token: 'tok-l1' }}; }},
            heartbeatLease: async () => {{ hb++; return {{ ok: true }}; }},
            releaseLease: async () => {{ released++; return {{ ok: true }}; }},
            openListEditor: async () => ({{ ok: true }}),
            typePickerSearch: async () => ({{ ok: true }}),
            clickAt: async (x, y) => {{ if (x === 999) savedClicks++; }},
            evalExpr: async (expr) => {{
              if (expr.includes('r.top>260')) return JSON.stringify({{ found: true, x: 100, y: 120, text: 'Arapça Hac-Umre' }});
              if (expr.includes('listeyi duzenle')) return JSON.stringify({{ found: true, x: 150, y: 200, label: 'edit list' }});
              if (expr.includes('already_checked')) return JSON.stringify({{ found: true, already_checked: false, x: 300, y: 300 }});
              if (expr.includes('update list')) return JSON.stringify({{ found: true, x: 999, y: 888, label: 'save' }});
              return JSON.stringify({{ found: false }});
            }},
          }};
          const res = await wl.syncListMembersChunked(ctx, 'Arapça Hac-Umre', members, {{ chunkSize: 5 }});
          assert.strictEqual(res.ok, true);
          assert.strictEqual(res.summary.added.length, 12);
          assert.strictEqual(res.summary.chunks_saved, 3);
          assert.strictEqual(savedClicks, 3);
          assert.strictEqual(acquired, 1);
          assert.strictEqual(hb, 2);
          assert.strictEqual(released, 1);
          console.log(JSON.stringify({{ ok: true, chunks_saved: res.summary.chunks_saved }}));
        }})().catch(e => {{ console.error(e); process.exit(1); }});
        """
        r = subprocess.run([node_bin, "-e", js_code], capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, f"Node test failed:\n{r.stdout}\n{r.stderr}")

    # ------------------------------------------------------------------ Madde 6 & 7
    def test_m6_m7_screenshot_density_14slot_spec_and_browse_keepalive(self):
        rich_p = self.tmp_root / "logs" / "rich.png"
        blank_p = self.tmp_root / "logs" / "blank.png"
        _make_png(rich_p, rich_text=True)
        _make_png(blank_p, rich_text=False)

        td_rich = screenshot_guard.analyze_visual_text_density(rich_p)
        td_blank = screenshot_guard.analyze_visual_text_density(blank_p)
        self.assertTrue(td_rich["available"] and td_rich["ui_rich"])
        self.assertTrue(td_blank["available"] and not td_blank["ui_rich"])

        v = screenshot_guard.verify_window_capture(rich_p, expected_title="OpenCode", captured_title="OpenCode - Koordinator")
        self.assertTrue(v["ok"])
        self.assertTrue(v["text_density"]["ui_rich"])

        spec = screenshot_guard.build_batch_capture_spec(out_dir=self.tmp_root / "logs" / "caps")
        self.assertTrue(spec["ok"])
        self.assertGreaterEqual(spec["targets_count"], 12)
        self.assertGreaterEqual(spec["speedup_factor_est"], 50.0)

        lc = browse_health.extension_lifecycle_report(run_cli_status=False)
        self.assertTrue(lc["wa_keepalive_contract"]["never_navigate"])
        self.assertTrue(lc["wa_keepalive_contract"]["never_reload"])
        ka_expr = lc["wa_keepalive_contract"]["keepalive_expr"]
        self.assertIn("#pane-side", ka_expr)
        self.assertNotIn("reload", ka_expr)

    # ------------------------------------------------------------------ Madde 8 (Token Economy >=50% Verified!)
    def test_m8_token_economy_50pct_plus_compression_delta_and_cache_prefix(self):
        full_fleet = web.api_fleet(self.conn)
        comp_fleet = token_economy.compact_fleet_payload(full_fleet)
        b_full_fl = token_economy.payload_bytes(full_fleet)
        b_comp_fl = token_economy.payload_bytes(comp_fleet)
        self.assertGreater(b_full_fl, b_comp_fl * 2.5, f"Fleet yeterince kuculmedi: {b_full_fl} -> {b_comp_fl}")

        full_wd = watchdog.check_health(self.conn)
        comp_wd = token_economy.compact_watchdog_payload(full_wd)
        self.assertGreater(token_economy.payload_bytes(full_wd), token_economy.payload_bytes(comp_wd) * 1.8)

        # Delta-hash: ayni durum ikinci okumada unchanged=True (~70 B = -%95+ tasarruf!)
        env1 = token_economy.delta_envelope("fleet", comp_fleet)
        env2 = token_economy.delta_envelope("fleet", comp_fleet, since_hash=env1["hash"])
        self.assertFalse(env1["unchanged"])
        self.assertTrue(env2["unchanged"])
        self.assertGreater(env2["saved_bytes"], 500)

        # Prefix-cache dostu arastirma promptu: %60+ daha kisa + iki farkli pakette birebir ayni statik on-ek!
        p_full = research.render_agent_prompt("tr-hac-umre", conn=self.conn, compact=False)
        p_comp1 = research.render_agent_prompt("tr-hac-umre", conn=self.conn, compact=True)
        p_comp2 = research.render_agent_prompt("ar-gulf", conn=self.conn, compact=True)
        self.assertLess(len(p_comp1), len(p_full) * 0.45, f"Compact prompt >=%55 kuculmeli: {len(p_full)} -> {len(p_comp1)}")
        self.assertEqual(p_comp1.split("--- RUNTIME STATE")[0], p_comp2.split("--- RUNTIME STATE")[0], "Statik on-ek cache icin birebir ayni olmali!")

        # Snapshot trimmer
        noisy = "\n".join([f'  - generic "dekoratif statik blok {i}"' for i in range(80)] + ['  - button "Join group" [ref=e9]'])
        tr_snap = token_economy.trim_snapshot_text(noisy, max_chars=800)
        self.assertTrue(tr_snap["trimmed"])
        self.assertGreaterEqual(tr_snap["saved_pct"], 70.0)
        self.assertIn('button "Join group"', tr_snap["text"])

        # CLI execute_fast yeni komutlar
        h1, p1, _ = cli.execute_fast(["fleet", "--compact"])
        self.assertTrue(h1 and p1.get("compact") is True)
        h2, p2, _ = cli.execute_fast(["zero-llm", "summary"])
        self.assertTrue(h2 and p2.get("ok") is True)
        h3, p3, _ = cli.execute_fast(["outcome-model"])
        self.assertTrue(h3 and p3.get("ok") is True)

    # ------------------------------------------------------------------ Madde 9 (Topics Readiness Benchmark)
    def test_m9_topic_readiness_benchmark_all_4_builtin_topics(self):
        self._insert_group("T_HAC_1111111111111111", "Bireysel Umre 2027", status="joined", topic="hac-umre")
        self._insert_group("T_BTC_2222222222222222", "Sıcak Fırsat %50 İndirim Aktüel 99 TL", status="pending_check", topic="butce")
        self._insert_group("T_EML_3333333333333333", "Sahibinden 3+1 Kiralık Daire", status="pending_check", topic="emlak")
        self._insert_group("T_TRG_4444444444444444", "İstanbul Mahalle Yardımlaşma Topluluğu", status="pending_check", topic="turkiye-genel")
        self.conn.commit()

        rep = topics.evaluate_topic_readiness(self.conn)
        self.assertTrue(rep["ok"])
        self.assertGreaterEqual(rep["topics_count"], 4)
        by_s = {x["slug"]: x for x in rep["topics"]}
        self.assertGreaterEqual(by_s["butce"]["db_matched_pending"], 1)
        self.assertGreaterEqual(by_s["butce"]["bonus_signal_hits"], 1)
        self.assertGreaterEqual(by_s["emlak"]["db_matched_pending"], 1)
        self.assertGreaterEqual(by_s["turkiye-genel"]["db_matched_pending"], 1)

        hb, pb, _ = cli.execute_fast(["topics", "benchmark"])
        self.assertTrue(hb and pb["ok"])

    def test_m10_live_hardening_argparse_web_health_and_own_bot_draft(self):
        """Canli geciste yakalanan 3 regresyon: Python 3.14 argparse %%, web loaded_version ve bridge own-bot-draft."""
        import subprocess
        from hajjbot import __version__, cli, web

        # 1) Python 3.13 & 3.14 argparse --help ve build_parser tek parca dogrulama
        parser = cli.build_parser()
        help_txt = parser.format_help()
        self.assertIn("watchdog", help_txt)
        self.assertIn("fleet", help_txt)

        # 2) web.py canli modul surumu + disk mtime tazelik denetimi
        self.assertIsInstance(web._web_code_changed_since_start(), bool)
        self.assertEqual(__version__, config.CONFIG["version"])

        # 3) comptia_bridge_code.js isOwnBotDraft: eski bot taslagi temizlenebilir, insan taslagi korunur
        repo_root = Path(__file__).resolve().parent.parent
        bridge_path = repo_root / "scripts" / "comptia_bridge_code.js"
        bridge_src = bridge_path.read_text(encoding="utf-8")
        self.assertIn("function isOwnBotDraft(tx)", bridge_src)
        node_code = (
            "const fs=require('fs');"
            "const src=fs.readFileSync(process.argv[1],'utf8');"
            "new Function('return async function(){\\n'+src+'\\n}');"
            "const m=src.match(/function isOwnBotDraft\\(tx\\)[\\s\\S]*?\\n  \\}/);"
            "if(!m) throw new Error('isOwnBotDraft_not_found');"
            "const fn=new Function('tx', m[0]+' return isOwnBotDraft(tx);');"
            "const res={bot_status:fn('📊 HajjBot Durum (21:30)'),bot_alert:fn('🚨 HajjBot Uyarı'),bot_ok:fn('✅ Antigravity'),human:fn('Merhaba abi yarin konusalim')};"
            "console.log(JSON.stringify(res));"
        )
        p = subprocess.run(
            ["node", "-e", node_code, str(bridge_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(data["bot_status"])
        self.assertTrue(data["bot_alert"])
        self.assertTrue(data["bot_ok"])
        self.assertFalse(data["human"])

    def test_ek_a_outbox_integrity_window_and_append_only_resolve(self):
        """EK Bulgu (a): Zaman penceresi + APPEND-ONLY resolved olayi (fix oncesi kapanir, yeni kayip aninda P0 acar)."""
        from hajjbot import comptia, config, watchdog

        # 1) 48 saat onceki eski kayit (24sa pencere disinda kalmali)
        lp = comptia.LEDGER()
        old_ts = (config.now() - timedelta(hours=36)).isoformat(timespec="seconds")
        recent_ts = (config.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
        lp.parent.mkdir(parents=True, exist_ok=True)
        with open(lp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": old_ts, "event": "enqueue", "id": "m_old_36h", "channel": "status", "kind": "status", "auto_periodic": False}) + "\n")
            f.write(json.dumps({"ts": recent_ts, "event": "enqueue", "id": "m_hist_pre_fix", "channel": "opencode", "kind": "status", "auto_periodic": False}) + "\n")

        # 24sa penceresinde yalniz m_hist_pre_fix aktif kayip gorunur (m_old_36h pencere disi)
        a1 = comptia.outbox_integrity_audit(window_hours=24)
        self.assertFalse(a1["ok"])
        self.assertEqual(a1["lost_messages_count"], 1)
        self.assertEqual(a1["lost_sample"][0]["id"], "m_hist_pre_fix")

        # 2) Fix-sonrasi APPEND-ONLY resolved olayi -> defterden satir silinmez, P0 temizlenir
        before_lines = len(lp.read_text(encoding="utf-8").splitlines())
        res = comptia.resolve_outbox_losses(reason="v2.17-web-restart-verified")
        self.assertTrue(res["ok"])
        self.assertTrue(res["audit"]["ok"])
        self.assertEqual(res["audit"]["lost_messages_count"], 0)
        self.assertEqual(res["audit"]["historical_resolved_count"], 1)
        after_lines = len(lp.read_text(encoding="utf-8").splitlines())
        self.assertEqual(after_lines, before_lines + 1)

        # 3) Fix-sonrasi YENI kayip (baseline'dan sonra) ANINDA tekrar ok=False ve P0 uretir!
        future_ts = (config.now() + timedelta(seconds=5)).isoformat(timespec="seconds")
        with open(lp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": future_ts, "event": "enqueue", "id": "m_new_post_fix", "channel": "alerts", "kind": "alert", "auto_periodic": False}) + "\n")
        a2 = comptia.outbox_integrity_audit(window_hours=24)
        self.assertFalse(a2["ok"])
        self.assertEqual(a2["lost_messages_count"], 1)
        self.assertEqual(a2["lost_sample"][0]["id"], "m_new_post_fix")
        wd = watchdog.check_health(self.conn)
        self.assertTrue(any(i.get("code") == "silent_outbox_data_loss" and i.get("severity") == "P0" for i in wd["issues"]))

    def test_ek_b_snapshot_invite_code_reconciliation_and_name_safety(self):
        """EK Bulgu (b): Yalniz kesin 22-kar invite_code kesisimi already_member olur; ad benzerligi ASLA otomatik isaretlenmez."""
        from hajjbot import cli, reconcile

        # DB'de 2 pending_check grup: biri kodla eslesecek, digeri yalniz adla eslesecek (GUVENLIK: isaretlenmemeli!)
        self._insert_group("EXACTCODE1111111111111", "Mekke Umre 2027 Resmi", status="pending_check")
        self._insert_group("NAMEONLY22222222222222", "Bireysel Umre Paylasim", status="pending_check")
        self.conn.commit()

        snap_p = self.tmp_root / "lists" / "test-snapshot.json"
        snap_p.parent.mkdir(parents=True, exist_ok=True)
        snap_data = {
            "tarama_tarihi": "2026-12-22T22:00:00+03:00",
            "gruplar": [
                {
                    "ad": "Mekke Umre 2027 Resmi",
                    "aciklama": "Davet: https://chat.whatsapp.com/EXACTCODE1111111111111",
                },
                {
                    "ad": "Bireysel Umre Paylasim",
                    "aciklama": "Kod yok sadece ad ayni",
                },
            ],
        }
        snap_p.write_text(json.dumps(snap_data, ensure_ascii=False), encoding="utf-8")

        # 1) Enrich: aciklamadan invite_code alanini cikarip yazar
        enr = reconcile.enrich_snapshot_with_invite_codes(snapshot_path=snap_p, write=True)
        self.assertTrue(enr["ok"])
        self.assertEqual(enr["records_with_invite_code"], 1)
        reloaded = json.loads(snap_p.read_text(encoding="utf-8"))
        self.assertEqual(reloaded["gruplar"][0]["invite_code"], "EXACTCODE1111111111111")

        # 2) Dry-run: 1 kesin eslesme, 1 ad-only guvenlik atlamasi, DB degismez
        dry = reconcile.reconcile_snapshot_to_db(self.conn, snapshot_path=snap_p, apply=False)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["exact_code_matches_count"], 1)
        self.assertEqual(dry["marked_count"], 0)
        self.assertEqual(dry["name_only_candidates_skipped_count"], 1)

        # 3) Apply: YALNIZ EXACTCODE already_member olur, NAMEONLY pending_check kalir!
        ap = reconcile.reconcile_snapshot_to_db(self.conn, snapshot_path=snap_p, apply=True)
        self.assertTrue(ap["ok"])
        self.assertEqual(ap["marked_count"], 1)
        st_exact = self.conn.execute("SELECT status FROM groups WHERE code='EXACTCODE1111111111111'").fetchone()["status"]
        st_name = self.conn.execute("SELECT status FROM groups WHERE code='NAMEONLY22222222222222'").fetchone()["status"]
        self.assertEqual(st_exact, "already_member")
        self.assertEqual(st_name, "pending_check")

        # 4) Node.js wa_lists_flow.js invite_code cikarici + 0 browse.navigate
        repo_root = Path(__file__).resolve().parent.parent
        wl_path = str(repo_root / "browser" / "wa_lists_flow.js").replace("\\", "\\\\")
        p = subprocess.run(
            ["node", "-e", f"const m=require('{wl_path}'); const c=m.extractInviteCodesFromText('link https://chat.whatsapp.com/ABCdef1234567890123456 bit'); const ex=m.buildExtractGroupInviteCodeExpr(); console.log(JSON.stringify({{codes:c, hasExpr:ex.includes('chat.whatsapp.com')}}));"],
            capture_output=True, text=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        nd = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(nd["codes"], ["ABCdef1234567890123456"])
        self.assertTrue(nd["hasExpr"])

        # 5) Otomatik SHA-256 kancasi (auto_reconcile_if_snapshot_changed): 1. calismada isler, degismedikce atlar!
        self._insert_group("AUTOCODE33333333333333", "Medine Ziyaret 2027", status="pending_check")
        self.conn.commit()
        snap_data["gruplar"].append({"ad": "Medine Ziyaret 2027", "invite_code": "AUTOCODE33333333333333"})
        snap_p.write_text(json.dumps(snap_data, ensure_ascii=False), encoding="utf-8")
        ar1 = reconcile.auto_reconcile_if_snapshot_changed(self.conn, snapshot_path=snap_p)
        self.assertTrue(ar1["ok"] and ar1["ran"])
        self.assertEqual(ar1["marked_count"], 1)
        ar2 = reconcile.auto_reconcile_if_snapshot_changed(self.conn, snapshot_path=snap_p)
        self.assertTrue(ar2["ok"] and not ar2["ran"])
        self.assertEqual(ar2["reason"], "snapshot_unchanged")
        st_auto = self.conn.execute("SELECT status FROM groups WHERE code='AUTOCODE33333333333333'").fetchone()["status"]
        self.assertEqual(st_auto, "already_member")

        # 6) Fast CLI dispatch
        h, pl, _ = cli.execute_fast(["reconcile", "snapshot", "--file", str(snap_p)])
        self.assertTrue(h and pl["ok"])

    def test_ek_context_cache_claim_batch_bridge_loader_and_3926b_audit(self):
        """EK Olcum: claim-batch tek-cagri birlestirme, hash'li bridge loader (-99.6%%) ve 3.926B baglam sisme denetimi."""
        import sqlite3
        from hajjbot import cli, research, token_economy

        # 1) Tek-cagri claim-batch: tr-hac-umre oncelikli, kompakt prompt dosyaya yazilir, <1.5 KB doner
        res = research.claim_research_batch(self.conn, max_slots=2, compact=True, write_prompt_files=True)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["claimed_count"], 1)
        self.assertEqual(res["items"][0]["pack"], "tr-hac-umre")
        pf = Path(res["items"][0]["prompt_file"])
        self.assertTrue(pf.exists())
        self.assertLess(token_economy.payload_bytes(res), 2000)

        # 2) Hash'li bridge loader Node.js testi: 1. tur compile (cache_hit=false), 2. tur cache_hit=true (0 yeniden okuma!)
        repo_root = Path(__file__).resolve().parent.parent
        ld_path = str(repo_root / "scripts" / "comptia_bridge_loader.js").replace("\\", "\\\\")
        node_test = (
            f"const ld=require('{ld_path}');"
            "let reads=0;"
            "const tools={"
            "  hajjbot:{hajjbot_cli:async()=>({ok:true,sha256:'abc1234567890def',bytes:41520})},"
            "  read:async()=>{reads++; return {content:'return {state:{sent:1,outbox_after:0,errors:[]}};'};}"
            "};"
            "(async()=>{"
            "  const r1=await ld.runBridgeCached(tools,{now:'t1'});"
            "  const r2=await ld.runBridgeCached(tools,{now:'t2'});"
            "  console.log(JSON.stringify({r1,r2,reads}));"
            "})();"
        )
        p = subprocess.run(["node", "-e", node_test], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(p.returncode, 0, p.stderr)
        ld_res = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertFalse(ld_res["r1"]["cache_hit"])
        self.assertTrue(ld_res["r2"]["cache_hit"])
        self.assertEqual(ld_res["reads"], 1)
        self.assertEqual(ld_res["r2"]["sent"], 1)
        self.assertLess(len(json.dumps(ld_res["r2"])), 300)

        # 3) session_context_bloat_audit: mock opencode.db uzerinde 738K kritik oturum + 3.926B modeli
        mdb = self.tmp_root / "mock_oc_ek.db"
        mc = sqlite3.connect(str(mdb))
        mc.execute("CREATE TABLE automation (id TEXT, name TEXT, status TEXT, session_id TEXT, trigger TEXT)")
        mc.execute("CREATE TABLE session_v2 (id TEXT, parent_id TEXT, title TEXT, tokens_input INT, tokens_output INT, tokens_cache_read INT)")
        mc.execute("CREATE TABLE session_message (id TEXT, session_id TEXT, time_created INT, data TEXT)")
        now_ms = int(__import__("time").time() * 1000)
        mc.execute("INSERT INTO automation VALUES ('aut_1','TR Hac','active','ses_heavy_E9edd8','{\"every\":\"2m\"}')")
        mc.execute("INSERT INTO session_v2 VALUES ('ses_heavy_E9edd8',NULL,'TR Hac #E9edd8',5000,1000,738000)")
        mc.execute(
            "INSERT INTO session_message VALUES ('m1','ses_heavy_E9edd8',?,?)",
            (now_ms - 60000, json.dumps({"tokens": {"input": 1000, "output": 400, "cache": {"read": 738000, "write": 200}}})),
        )
        mc.commit()
        mc.close()
        aud = token_economy.session_context_bloat_audit(db_path=mdb, hours=24)
        self.assertTrue(aud["ok"])
        self.assertEqual(aud["critical_rotate_count"], 1)
        self.assertEqual(aud["sessions"][0]["short_id"], "E9edd8")
        self.assertTrue(aud["baseline_3926b_model"]["meets_50pct_target_after_layer2"])
        self.assertTrue(aud["baseline_3926b_model"]["meets_50pct_target_after_layer3"])

        # 4) Fast CLI + bridge-meta
        h1, p1, _ = cli.execute_fast(["comptia", "bridge-meta"])
        self.assertTrue(h1 and "sha256" in p1)
        h2, p2, _ = cli.execute_fast(["token-economy", "--context-audit"])
        self.assertTrue(h2 and p2["ok"])


if __name__ == "__main__":
    unittest.main()
