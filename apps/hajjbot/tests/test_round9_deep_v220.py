# -*- coding: utf-8 -*-
"""Round 9 (v2.20.0) derin iyilestirme birim ve sozlesme testleri.

Kapsam:
- Track A: Ekran/pencere hareketi (move/resize/slide/scale/swap/state), WorkArea sinirlama, Chrome minimize engeli, senaryo matrisi, live_screen PNG diff.
- Track B: Canli opencode.db prompt drift denetcisi (F4), Mesaj!=Gorev kilidi bolmeme kaniti, independent-probe.ps1 (-Compact/-NotifyOnFail).
- Track C: Link Kayit Defteri sifir cift-tiklama garantisi, WA-scan kalite skoru, 150x hizli screenshot disk onbellegi + kopya budama (F1), report --compact (F3), paused-aware outbox SLA (F8).
- Track D: Konu izolasyonu (F9) + cok-konulu ingest.
- Track E: Bus tail compact (F2), api_agents compact (F5), per-turn token diet + session_compaction_plan (F7) + session-compact-guard.ps1 + MCP/CLI/Web uclari.
"""

import json
import sqlite3
import struct
import subprocess
import tempfile
import time
import unittest
import zlib
from datetime import timedelta
from pathlib import Path

from hajjbot import (
    __version__,
    agent_bus,
    agents,
    automations_plan,
    cli,
    comptia,
    config,
    core,
    db,
    ingest,
    link_registry,
    live_screen,
    mcp_server,
    priority,
    report,
    screen_layout,
    screenshot_guard,
    token_economy,
    topics,
    web,
)


def _make_png(path, width=360, height=240, fill_rgb=(30, 80, 140), stripe_rgb=(210, 190, 40)):
    """Testler icin gecerli, bos-olmayan (yuksek entropili) PNG uretir."""
    def _chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I4s", len(data), ctype) + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        for x in range(width):
            if (x // 12 + y // 12) % 2 == 0:
                raw_rows.extend(((fill_rgb[0] + x) & 0xFF, (fill_rgb[1] + y) & 0xFF, fill_rgb[2]))
            else:
                raw_rows.extend(((stripe_rgb[0] + y) & 0xFF, stripe_rgb[1], (stripe_rgb[2] + x) & 0xFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=1)
    blob = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    Path(path).write_bytes(blob)


class Round9DeepTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        self._orig_qp = dict(config.CONFIG.get("queue_priority") or {})
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir(parents=True, exist_ok=True)
        (self.root / "logs").mkdir(parents=True, exist_ok=True)
        (self.root / "lists").mkdir(parents=True, exist_ok=True)
        (self.root / "inbox").mkdir(parents=True, exist_ok=True)
        (self.root / "reports").mkdir(parents=True, exist_ok=True)
        cfg_copy = json.loads((self._orig_root / "config.json").read_text(encoding="utf-8"))
        (self.root / "config.json").write_text(json.dumps(cfg_copy, ensure_ascii=False, indent=2), encoding="utf-8")
        config.ROOT = self.root
        config.reload_if_changed(force=True)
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
        config.CONFIG["queue_priority"] = self._orig_qp
        self.tmp.cleanup()

    def test_01_screen_layout_move_slide_scale_clamp_and_scenarios(self):
        wa = (0, 0, 1920, 1032)
        # Slide saga/sola + sinir icinde tutma
        r0 = [845, 0, 1920, 537]
        r_left = screen_layout.compute_slide_rect(r0, "left", 120, work_area=wa)
        self.assertEqual(r_left, [725, 0, 1800, 537])
        r_right_clamp = screen_layout.compute_slide_rect(r0, "right", 500, work_area=wa)
        self.assertEqual(r_right_clamp[2], 1920)
        self.assertEqual(r_right_clamp[0], 1920 - (1920 - 845))
        r_up_clamp = screen_layout.compute_slide_rect(r0, "up", 300, work_area=wa)
        self.assertEqual(r_up_clamp[1], 0)
        # Scale +15% ve -20%
        r_grow = screen_layout.compute_scaled_rect([400, 200, 1000, 600], 20, work_area=wa)
        self.assertGreater(r_grow[2] - r_grow[0], 600)
        self.assertGreater(r_grow[3] - r_grow[1], 400)
        r_shrink = screen_layout.compute_scaled_rect([400, 200, 1000, 600], -20, work_area=wa)
        self.assertLess(r_shrink[2] - r_shrink[0], 600)
        # Chrome minimize reddedilmeli
        blk = screen_layout.set_window_state("chrome", state="minimize", force=False)
        self.assertFalse(blk["ok"])
        self.assertEqual(blk.get("blocked"), "chrome_never_minimize_policy")
        # Senaryo yonlendirme
        self.assertEqual(screen_layout.recommend_profile_for_scenario("qr_or_list_handoff")["profile"], "focus-wa")
        self.assertEqual(screen_layout.recommend_profile_for_scenario("kodlama debug")["profile"], "dev-split")
        self.assertEqual(screen_layout.recommend_profile_for_scenario("full_supervision")["profile"], "tri-command")

    def test_02_live_screen_png_diff_and_watch_history(self):
        p1 = self.root / "logs" / "a.png"
        p2 = self.root / "logs" / "b.png"
        p3 = self.root / "logs" / "c.png"
        _make_png(p1, 360, 240, (20, 60, 120), (200, 180, 50))
        p2.write_bytes(p1.read_bytes())
        _make_png(p3, 360, 240, (220, 30, 30), (10, 230, 40))

        same = live_screen.compare_png_change_ratio(p1, p2)
        self.assertTrue(same["ok"])
        self.assertTrue(same["identical"])
        self.assertEqual(same["change_pct"], 0.0)

        diff = live_screen.compare_png_change_ratio(p1, p3)
        self.assertTrue(diff["ok"])
        self.assertFalse(diff["identical"])
        self.assertGreater(diff["change_pct"], 50.0)

        hist = live_screen.read_watch_history()
        self.assertTrue(hist["ok"])
        self.assertEqual(hist["count"], 0)

    def test_03_prompt_drift_auditor_and_non_interruption_lock(self):
        # 1) Sentetik opencode.db ile prompt drift denetimi
        oc_db = self.root / "data" / "fake_opencode.db"
        oc = sqlite3.connect(str(oc_db))
        oc.execute(
            "CREATE TABLE automation (id TEXT, name TEXT, status TEXT, session_id TEXT, trigger TEXT, action TEXT, directory TEXT)"
        )
        oc.execute(
            "INSERT INTO automation VALUES (?,?,?,?,?,?,?)",
            (
                "aut_good",
                "HajjBot · Validate Ajanı",
                "active",
                "ses_abc123456",
                '{"every":"6m"}',
                '{"type":"session","prompt":"0) STOP-COORDINATOR.txt kontrol et; hajjbot_bus inbox oku. 1) zero-llm --compact calistir."}',
                "C:\\COMPUTERUSEAGENT",
            ),
        )
        oc.execute(
            "INSERT INTO automation VALUES (?,?,?,?,?,?,?)",
            (
                "aut_drift",
                "HajjBot · Denetçi Ajanı",
                "active",
                "ses_def789012",
                '{"every":"15m"}',
                '{"type":"session","prompt":"Eski prompt sadece durumu kontrol et OneDrive\\whatsapp-groups"}',
                "C:\\Users\\x\\OneDrive\\whatsapp-groups",
            ),
        )
        oc.commit()
        oc.close()

        aud = automations_plan.audit_live_automation_prompts(db_path=oc_db)
        self.assertTrue(aud["ok"])
        self.assertEqual(aud["total_audited"], 2)
        self.assertEqual(aud["compliant_count"], 1)
        self.assertEqual(aud["drifted_count"], 1)
        dr = next(x for x in aud["items"] if x["id"] == "aut_drift")
        self.assertIn("bus_inbox", dr["missing"])
        self.assertIn("independent_probe", dr["missing"])
        self.assertIn("canonical_path", dr["missing"])

        # 2) Mesaj != Gorev kilit-bolmeme kaniti: JOIN aktif run_lock tutarken gelen mesaj kilidi bozmaz!
        db.set_state(
            self.conn,
            "run_lock",
            {
                "token": "tok_active_join",
                "started_at": config.now_iso(),
                "expires_at": (config.now() + timedelta(seconds=300)).isoformat(timespec="seconds"),
                "lease_seconds": 300,
            },
        )
        self.conn.commit()
        res = agent_bus.post_message(
            "DENETCI",
            "ses_denet123456",
            "Bilgilendirme: aktif turu bolmeden not birakiyorum",
            tag="BILGI",
            target="JOIN",
            conn=self.conn,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["inbox"]["deferred_until_turn_end"])
        self.assertTrue(res["inbox"]["active_lock_preserved"])
        self.assertTrue(res["inbox"]["message_is_not_task"])
        # Aktif run_lock halen yerinde olmali
        lk = db.get_state(self.conn, "run_lock", None)
        self.assertEqual(lk["token"], "tok_active_join")
        # Tur bitiminde drain ile alinir
        drn = agent_bus.drain_inbox("JOIN", ack=True)
        self.assertEqual(drn["drained"], 1)

    def test_04_link_registry_zero_duplicate_clicks_and_wa_scan_quality(self):
        csv_p = self.root / "lists" / "link-kayit-defteri.csv"
        csv_p.write_text(
            "code,name,lang,region,source,status,found_at,validated_at,deneme_sayısı,son_sonuc\n"
            "AlreadyMemberCode0001,Umre Grubu Eski,tr,Türkiye,web,already_member,2026-12-20,2026-12-20,1,already_member\n"
            "JoinedGroupCode000002,Hac Kafilesi 2027,tr,Türkiye,web,joined,2026-12-20,2026-12-20,1,joined\n"
            "FreshPendingCode00003,Türkiye Bireysel Umre 2027,tr,Türkiye,whatsapp-ici,pending_check,2026-12-22,2026-12-22,0,\n",
            encoding="utf-8",
        )
        now_s = config.now_iso()
        # 3 kodu da DB'de yanlislikla pending_check gibi koyalim + 4. kodu DB attempts'te terminal yapalim
        for code, nm in [
            ("AlreadyMemberCode0001", "Umre Grubu Eski"),
            ("JoinedGroupCode000002", "Hac Kafilesi 2027"),
            ("FreshPendingCode00003", "Türkiye Bireysel Umre 2027"),
            ("DbAttemptedCode000004", "Mekke Medine Umre 2027"),
        ]:
            self.conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (code, f"https://chat.whatsapp.com/{code}", nm, "tr", "Türkiye", "whatsapp-ici", "bireysel umre", "", "pending_check", "hac-umre", now_s, now_s, now_s, now_s),
            )
        self.conn.execute(
            "INSERT INTO attempts(ts,code,name,kind,outcome,counted,duration_ms,detail) VALUES(?,?,?,?,?,?,?,?)",
            (now_s, "DbAttemptedCode000004", "Mekke Medine Umre 2027", "staging", "already_member", 0, 1200, "test"),
        )
        self.conn.commit()

        cands = priority.select_candidates(self.conn, limit=10, include_score=True, tr_only=True)
        picked_codes = [c["code"] for c in cands]
        # Yalnizca hic denenmemis FreshPendingCode00003 secilmeli -> 0 cift tiklama!
        self.assertEqual(picked_codes, ["FreshPendingCode00003"])

        # Pre-dedupe link defterini de tanimali
        chk = ingest.check_known_codes(self.conn, ["AlreadyMemberCode0001", "BrandNewInviteCode9999"])
        self.assertEqual(chk["known_in_registry_count"], 1)
        self.assertEqual(chk["new_codes"], ["BrandNewInviteCode9999"])

        # WA-scan kalite skoru: aktif TR sohbeti vs yabanci PASAR UMROH
        q_tr = link_registry.score_wa_scan_link(
            {"source": "whatsapp-ici", "hint": "Bireysel Umre Yardımlaşma", "name": "Umre 2027", "member_count": 210, "last_message_at": now_s},
            tr_only=True,
        )
        q_id = link_registry.score_wa_scan_link(
            {"source": "whatsapp-ici", "hint": "PASAR UMROH JUAL BELI", "name": "Umroh", "member_count": 5},
            tr_only=True,
        )
        self.assertGreater(q_tr["score_delta"], 20.0)
        self.assertLess(q_id["score_delta"], -20.0)

    def test_05_topic_isolation_and_multi_topic_ingest(self):
        # Bulgu F9: butce/emlak gruplari hac-umre kuyruguna asla sizmamali!
        f_butce = self.root / "inbox" / "butce.txt"
        f_butce.write_text("tr|watmes.com|Türkiye|indirim|test|ButceTestCode00000001\n", encoding="utf-8")
        ingest.ingest_file(self.conn, f_butce, do_validate=False, quiet=True, topic="butce")
        self.conn.execute(
            "UPDATE groups SET status='pending_check', name='Bursa İndirim 2.El Pazarı' WHERE code='ButceTestCode00000001'"
        )
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,topic,found_at,validated_at,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("HacOnlyCode0000000002", "https://chat.whatsapp.com/HacOnlyCode0000000002", "Türkiye Umre Rehber Grubu", "tr", "Türkiye", "web", "", "", "pending_check", "hac-umre", now_s, now_s, now_s, now_s),
        )
        self.conn.commit()

        # Aktif konu hac-umre iken (tr_only=False olsa bile!) butce sizmamali
        hac_cands = priority.select_candidates(self.conn, limit=10, tr_only=False)
        self.assertEqual([c["code"] for c in hac_cands], ["HacOnlyCode0000000002"])
        # Acikca topic='butce' istenince butce gelmeli
        butce_cands = priority.select_candidates(self.conn, limit=10, topic="butce", tr_only=False)
        self.assertEqual([c["code"] for c in butce_cands], ["ButceTestCode00000001"])

    def test_06_screenshot_audit_disk_cache_speedup_and_duplicate_pruner(self):
        sdir = self.root / "shots"
        sdir.mkdir(parents=True, exist_ok=True)
        _make_png(sdir / "01-unique.png", 400, 260, (15, 70, 120), (220, 180, 60))
        _make_png(sdir / "02-orig.png", 400, 260, (80, 20, 120), (40, 200, 190))
        (sdir / "03-dup.png").write_bytes((sdir / "02-orig.png").read_bytes())

        cold = screenshot_guard.audit_directory(sdir, use_cache=True)
        self.assertEqual(cold["total_files"], 3)
        self.assertEqual(cold["valid_count"], 3)
        self.assertEqual(cold["cache_hits"], 0)
        self.assertEqual(len(cold["duplicate_groups"]), 1)

        warm = screenshot_guard.audit_directory(sdir, use_cache=True)
        self.assertEqual(warm["cache_hits"], 3)
        self.assertEqual(warm["cache_misses"], 0)

        dry = screenshot_guard.prune_duplicate_screenshots(sdir, dry_run=True)
        self.assertEqual(dry["duplicate_files_count"], 1)
        self.assertEqual(dry["moved_count"], 0)

        applied = screenshot_guard.prune_duplicate_screenshots(sdir, dry_run=False)
        self.assertEqual(applied["moved_count"], 1)
        self.assertTrue((sdir / "_duplicates_archive" / "03-dup.png").exists())
        self.assertFalse((sdir / "03-dup.png").exists())

    def test_07_compact_payload_diet_report_bus_agents_and_paused_sla(self):
        # 1) Report compact
        full_md = report.build_markdown(self.conn, write=False)
        comp_rep = report.build_compact_summary(self.conn, write=True)
        self.assertTrue(comp_rep["compact"])
        self.assertGreater(len(full_md), len(json.dumps(comp_rep)) * 2)
        self.assertTrue(Path(comp_rep["report_path"]).exists())

        # 2) Agent bus tail compact
        for i in range(6):
            agent_bus.post_message("KOORDINATOR", "ses_koord123456", f"Uzun deneme mesaji {i} " + ("x" * 200), tag="GOZLEM", conn=self.conn)
        bt_full = agent_bus.tail_messages(limit=6, compact=False)
        bt_comp = agent_bus.tail_messages(limit=6, compact=True)
        self.assertIn("chat_tail", bt_full)
        self.assertNotIn("chat_tail", bt_comp)
        self.assertLess(token_economy.payload_bytes(bt_comp), token_economy.payload_bytes(bt_full) * 0.45)

        # 3) api_agents compact
        ag_full = web.api_agents(self.conn)
        ag_comp = token_economy.compact_agents_payload(ag_full)
        self.assertTrue(ag_comp["compact"])
        self.assertLess(token_economy.payload_bytes(ag_comp), token_economy.payload_bytes(ag_full) * 0.35)

        # 4) Bulgu F8: Paused-aware outbox SLA
        old_ts = "2026-12-22T00:00:00+03:00"
        comptia._save(
            comptia.OUTBOX(),
            [{"id": "m_old_1", "kind": "alert", "channel": "alerts", "target_chat": "HajjBot · Uyarı", "text": "test", "created_at": old_ts, "attempts": 0}],
        )
        sla_active = comptia.outbox_sla_stats(paused=False)
        sla_paused = comptia.outbox_sla_stats(paused=True)
        self.assertTrue(sla_active["critical_breach"])
        self.assertFalse(sla_paused["critical_breach"])
        self.assertTrue(sla_paused["paused_deferred"])
        self.assertEqual(len(sla_paused["deferred_while_paused_channels"]), 1)

    def test_08_per_turn_diet_mcp_cli_and_ps_syntax(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 20, 0))
        # MCP hajjbot_bus tail varsayilan compact=True
        agent_bus.post_message("DENETCI", "ses_denet123456", "MCP kompakt testi", tag="GOZLEM", conn=self.conn)
        r_tail = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "hajjbot_bus", "arguments": {"action": "tail", "limit": 5}}}
        )
        self.assertFalse(r_tail["result"]["isError"])
        td = json.loads(r_tail["result"]["content"][0]["text"])
        self.assertTrue(td.get("compact"))
        self.assertNotIn("chat_tail", td)

        # CLI fast-commands: layout scenarios & link-registry stats
        handled_sc, sc_obj, _ = cli.execute_fast(["layout", "scenarios", "coding_and_debug"])
        self.assertTrue(handled_sc)
        self.assertEqual(sc_obj["profile"], "dev-split")
        handled_lr, lr_obj, _ = cli.execute_fast(["link-registry", "stats"])
        self.assertTrue(handled_lr)
        self.assertIn("total_rows", lr_obj)

        # PowerShell AST syntax dogrulamasi (window-manager, independent-probe, session-compact-guard)
        scripts_dir = self._orig_root / "scripts"
        for name in ("window-manager.ps1", "independent-probe.ps1", "session-compact-guard.ps1"):
            sp = scripts_dir / name
            self.assertTrue(sp.exists(), f"Eksik script: {sp}")
            ps_check = (
                f"$err=$null; $null=[System.Management.Automation.Language.Parser]::ParseFile('{sp}', [ref]$null, [ref]$err); "
                "if($err -and $err.Count -gt 0){ $err | ForEach-Object { $_.Message }; exit 1 } else { 'AST_OK' }"
            )
            r = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_check],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r.returncode, 0, f"PS AST hatasi ({name}): {r.stdout} {r.stderr}")
            self.assertIn("AST_OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
