# -*- coding: utf-8 -*-
"""Round 10 (v2.21.0) tam kapanis birim, entegrasyon ve sozlesme testleri.

Kapsam: K1-K6, O1-O8, Ku1-Ku6, Y1-Y8 + Node.js WA regresyon harness + PowerShell AST.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (
    __version__,
    agent_bus,
    agents,
    cadence_scaler,
    campaign,
    cli,
    comptia,
    config,
    daily_digest,
    db,
    doctor,
    identities,
    link_health,
    linked_devices,
    maintenance,
    mcp_server,
    priority,
    query_intel,
    reconcile,
    topics,
    web,
)


class Round10FullSuiteTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for sub in ("data", "data/backups", "logs", "logs/ajan-sohbet", "logs/watcher-screenshots", "lists", "inbox", "reports"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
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
        self.tmp.cleanup()

    def test_01_utc_timestamp_standard_and_age_math(self):
        u = config.now_utc_iso()
        self.assertTrue(u.endswith("Z"))
        # +03:00 ve Z ayni an icin esit UTC uretmeli
        self.assertEqual(config.to_utc_iso("2026-12-23T12:00:00+03:00"), "2026-12-23T09:00:00Z")
        self.assertEqual(config.to_utc_iso("2026-12-23T09:00:00Z"), "2026-12-23T09:00:00Z")
        ref = datetime(2026, 12, 23, 9, 5, 0, tzinfo=timezone.utc)
        age = config.age_seconds_utc("2026-12-23T12:00:00+03:00", ref_now=ref)
        self.assertAlmostEqual(age, 300.0, delta=1.0)

    def test_02_unified_outbox_inbox_ack_purge_guard_and_channel_contract(self):
        # K1: purge guard sadece korumasiz auto_periodic status'u dusurebilir
        self.assertTrue(comptia.is_droppable_auto_periodic({"kind": "status", "channel": "status", "meta": {"auto_periodic": True}}))
        self.assertFalse(comptia.is_droppable_auto_periodic({"kind": "status", "channel": "status", "meta": {"auto_periodic": True, "protected": True}}))
        self.assertFalse(comptia.is_droppable_auto_periodic({"kind": "status", "channel": "opencode", "meta": {"auto_periodic": True}}))
        self.assertFalse(comptia.is_droppable_auto_periodic({"kind": "daily_report", "channel": "status", "meta": {"protected": True}}))

        # Ku4: kanal sozlesmesi kodda zorlama (status'a atilan research -> research'e, alert -> alerts'e)
        q1 = comptia.queue_message("Paket verimi %40", kind="research_digest", channel="status")
        self.assertEqual(q1["channel"], "research")
        q2 = comptia.queue_message("Kritik uyari", kind="alert", channel="status")
        self.assertEqual(q2["channel"], "alerts")

        # K6: OS-kilitli + defterli inbox enqueue & ack
        added = comptia.mark_inbox_message({"id": "in_101", "channel": "command", "sender": "User", "text": "/durum"})
        self.assertTrue(added)
        self.assertFalse(comptia.mark_inbox_message({"id": "in_101", "channel": "command", "sender": "User", "text": "/durum"}))
        uni1 = comptia.unified_messaging_integrity_audit()
        self.assertTrue(uni1["ok"])
        self.assertEqual(uni1["inbox"]["pending_now"], 1)
        ack_r = comptia.ack(["in_101"])
        self.assertEqual(ack_r["acked"], 1)
        uni2 = comptia.unified_messaging_integrity_audit()
        self.assertTrue(uni2["ok"])
        self.assertEqual(uni2["inbox"]["acked_count"], 1)

        # O6: Command latency istatistigi outbox_sla_stats icinde donmeli
        sla = comptia.outbox_sla_stats(paused=False)
        self.assertIn("command_latency", sla)
        self.assertEqual(sla["command_latency"]["command_priority"], 90)

    def test_03_tr_triple_signal_and_pending_spam_dupe_clean(self):
        # K2: PASAR UMROH lang=tr dahi olsa uclu sinyal reddeder!
        r_bad = priority.evaluate_tr_triple_signal({"name": "PASAR UMROH JUAL BELI", "lang": "tr", "region": "Türkiye"})
        self.assertFalse(r_bad["ok"])
        self.assertEqual(r_bad["reason"], "non_tr_id_ms_name")
        r_reg = priority.evaluate_tr_triple_signal({"name": "Travel Info 2027", "lang": "tr", "region": "Indonesia"})
        self.assertFalse(r_reg["ok"])
        self.assertEqual(r_reg["reason"], "non_tr_foreign_region")
        r_ok = priority.evaluate_tr_triple_signal({"name": "Türkiye Bireysel Umre Kafilesi 2027", "lang": "tr", "region": "Türkiye"})
        self.assertTrue(r_ok["ok"])
        self.assertGreaterEqual(r_ok["score"], 90)

        # Pending spam & kopya temizligi
        now_s = config.now_iso()
        for code, nm in [
            ("SpamCodeA0000000000001", "cair 2juta/ hari, wa 0895 0924"),
            ("SpamCodeB0000000000002", "cair 2juta/ hari, wa 0895 0924"),
            ("DupGroupA0000000000003", "Türkiye Umre Rehberi"),
            ("DupGroupB0000000000004", "Türkiye Umre Rehberi"),
        ]:
            self.conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,hint,note,status,found_at,validated_at,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (code, f"https://chat.whatsapp.com/{code}", nm, "tr", "Türkiye", "web", "", "", "pending_check", now_s, now_s, now_s, now_s),
            )
        self.conn.commit()
        dry = maintenance.clean_pending_spam_and_dupes(self.conn, dry_run=True)
        self.assertEqual(dry["candidates"], 3)  # 2 spam + 1 duplicate extra
        app = maintenance.clean_pending_spam_and_dupes(self.conn, dry_run=False)
        self.assertEqual(app["applied"], 3)
        rem = self.conn.execute("SELECT code FROM groups WHERE status='pending_check'").fetchall()
        self.assertEqual([r["code"] for r in rem], ["DupGroupA0000000000003"])

    def test_04_wa_flow_regression_harness_nodejs(self):
        # O3: browser/wa_flow_harness.js Node.js regresyon paketi 7/7 PASS vermeli!
        harness = self._orig_root / "browser" / "wa_flow_harness.js"
        self.assertTrue(harness.exists())
        r = subprocess.run(["node", str(harness)], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(r.returncode, 0, f"Harness hatasi: {r.stdout}\n{r.stderr}")
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["passed"], 7)

    def test_05_reconcile_code_extraction_plan_and_closed_loop_intel(self):
        # O4: Snapshot'ta kodu eksik gruplarda DB ad-adayi P0 en uste cikmali
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("PendMatchCode000000001", "https://chat.whatsapp.com/PendMatchCode000000001", "Medine Umre Dostları", "tr", "Türkiye", "web", "pending_check", now_s, now_s, now_s),
        )
        self.conn.commit()
        snap_p = self.root / "lists" / "kullanici-gruplari-snapshot.json"
        snap_p.write_text(
            json.dumps(
                {
                    "gruplar": [
                        {"ad": "Rastgele Grup 1", "invite_code": None},
                        {"ad": "Medine Umre Dostları", "invite_code": None},
                        {"ad": "Kodlu Grup", "invite_code": "HasCode123456789012345"},
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        plan = reconcile.build_code_extraction_plan(self.conn, snapshot_path=snap_p, max_items=10)
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["missing_invite_code_count"], 2)
        self.assertEqual(plan["p0_db_candidates_count"], 1)
        self.assertEqual(plan["next_batch"][0]["name"], "Medine Umre Dostları")
        self.assertEqual(plan["next_batch"][0]["priority"], "P0_db_pending_match")

        # O1: Kapali devre motor/recete geri bildirimi
        query_intel.record_query_outcome(self.conn, "tr-hac-umre", "google", query="umre", found=0, added=0, dupes=0, outcome="429")
        query_intel.record_query_outcome(self.conn, "tr-hac-umre", "google", query="hac", found=0, added=0, dupes=0, outcome="429")
        fb = query_intel.closed_loop_rotation_feedback(self.conn)
        self.assertTrue(fb["ok"])
        self.assertGreaterEqual(fb["packs_evaluated"], 1)

    def test_06_log_retention_o1_tail_and_isolated_restore_drill(self):
        # O7: Eski .1 logu ve eski watcher PNG'si retention ile temizlenmeli
        old_log = self.root / "logs" / "events.jsonl.1"
        old_png = self.root / "logs" / "watcher-screenshots" / "old.png"
        old_log.write_text("old\n", encoding="utf-8")
        old_png.write_bytes(b"\x89PNG" + b"0" * 100)
        old_ts = time.time() - 20 * 86400
        os.utime(old_log, (old_ts, old_ts))
        os.utime(old_png, (old_ts, old_ts))
        dry = maintenance.enforce_log_retention(max_age_days=14, watcher_png_days=7, dry_run=True)
        self.assertEqual(dry["candidates_count"], 2)
        app = maintenance.enforce_log_retention(max_age_days=14, watcher_png_days=7, dry_run=False)
        self.assertEqual(app["removed_count"], 2)
        self.assertFalse(old_log.exists())

        # O7: O(1) tail okuma
        big_p = self.root / "logs" / "big.jsonl"
        big_p.write_text("\n".join(f'{{"i":{i}}}' for i in range(1500)) + "\n", encoding="utf-8")
        tail = agent_bus._read_tail_lines(big_p, max_lines=5, chunk_bytes=2048)
        self.assertEqual(len(tail), 5)
        self.assertIn("1499", tail[-1])

        # O8: Izole backup restore provasi
        bkp = maintenance.backup_db(self.conn, tag="testdrill")
        self.assertTrue(bkp["ok"])
        drill = maintenance.restore_drill(backup_path=bkp["path"], conn=self.conn)
        self.assertTrue(drill["ok"])
        self.assertEqual(drill["integrity_check"], "ok")
        self.assertTrue(drill["write_read_ok"])
        self.assertTrue(drill["isolated_temp_cleaned"])

    def test_07_topics_calendar_dashboard_rotate_and_activity_freq(self):
        # Y4: messages_per_day frekans sinyali
        a_high = topics.compute_activity_score(member_count=120, last_message_at=config.now_iso(), messages_per_day=25.0)
        a_low = topics.compute_activity_score(member_count=5, messages_per_day=0.05)
        self.assertGreater(a_high["activity_bonus"], 20.0)
        self.assertLess(a_low["activity_bonus"], 0.0)

        # Y1: Konu takvimi + dashboard + tek komut rotasyon
        cal = topics.topic_discovery_calendar(self.conn)
        self.assertTrue(cal["ok"])
        self.assertEqual(len(cal["schedule"]), 4)
        rot = topics.rotate_to_next_topic(self.conn)
        self.assertTrue(rot["ok"])
        self.assertNotEqual(rot["active_topic"], rot["previous_topic"])
        dash = topics.topic_yield_dashboard(self.conn)
        self.assertTrue(dash["ok"])
        self.assertGreaterEqual(len(dash["topics"]), 4)

    def test_08_campaign_engine_template_optout_dedupe_ledger_and_pacing(self):
        now_s = config.now_iso()
        for code, nm in [
            ("CampGrp000000000000001", "İstanbul Umre Grubu"),
            ("CampGrp000000000000002", "Ankara Umre Grubu"),
            ("CampGrp000000000000003", "İzmir Umre Grubu"),
        ]:
            self.conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,status,topic,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (code, f"https://chat.whatsapp.com/{code}", nm, "tr", "Türkiye", "web", "joined", "hac-umre", now_s, now_s, now_s),
            )
        self.conn.commit()

        # 1) Opt-out + 1) Onceki gonderim (mukerrer koruma)
        campaign.add_optout("CampGrp000000000000002", reason="admin_requested")
        campaign.record_delivery("ramazan-2027", "CampGrp000000000000003", "İzmir Umre Grubu", outcome="sent")

        plan = campaign.plan_campaign(
            self.conn,
            "ramazan-2027",
            "Merhaba {{group_name}}, {{topic}} duyurusu ({{date}})",
            topic="hac-umre",
            min_interval_seconds=180,
            daily_cap=10,
            now=datetime(2026, 12, 23, 14, 0, 0, tzinfo=config.TZ),
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["counts"]["skipped_optout"], 1)
        self.assertEqual(plan["counts"]["skipped_duplicate"], 1)
        self.assertEqual(plan["counts"]["scheduled_in_batch"], 1)
        self.assertIn("İstanbul Umre Grubu", plan["batch"][0]["rendered_preview"])

    def test_09_link_health_preprobe_alive_expired_and_transient_safe(self):
        now_s = config.now_iso()
        for code in ("AliveLink0000000000001", "DeadLink00000000000002", "RateLimLink00000000003"):
            self.conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,validated_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (code, f"https://chat.whatsapp.com/{code}", "Test", "tr", "Türkiye", "web", "pending_check", now_s, now_s, now_s, now_s),
            )
        self.conn.commit()

        def fake_probe(c):
            # validate.check_code 3-tuple sozlesmesini (code, status, info) birebir test et!
            if c.startswith("Alive"):
                return (c, "VALID", "Canlı Umre Grubu")
            if c.startswith("RateLim"):
                return (c, "TRANSIENT", "HTTP 429")
            return (c, "INVALID", "no og:title")

        self.assertTrue(callable(getattr(link_health.validate, "check_code", None)))
        res = link_health.probe_pending_health(self.conn, limit=10, apply=True, probe_fn=fake_probe)
        self.assertTrue(res["ok"])
        self.assertEqual(res["alive"], 1)
        self.assertEqual(res["expired"], 1)
        self.assertEqual(res["transient"], 1)
        self.assertEqual(res["applied_expired"], 1)
        # 429 transient ASLA expired yapilmamali!
        st_429 = self.conn.execute("SELECT status FROM groups WHERE code='RateLimLink00000000003'").fetchone()["status"]
        st_dead = self.conn.execute("SELECT status FROM groups WHERE code='DeadLink00000000000002'").fetchone()["status"]
        self.assertEqual(st_429, "pending_check")
        self.assertEqual(st_dead, "expired")

    def test_10_daily_digest_idempotency_and_protected_flag(self):
        dt_21 = datetime(2026, 12, 23, 21, 5, 0, tzinfo=config.TZ)
        dt_10 = datetime(2026, 12, 23, 10, 0, 0, tzinfo=config.TZ)
        r_early = daily_digest.maybe_queue_daily_digest(self.conn, target_hour=21, force=False, now=dt_10)
        self.assertFalse(r_early["queued"])
        r1 = daily_digest.maybe_queue_daily_digest(self.conn, target_hour=21, force=False, now=dt_21)
        self.assertTrue(r1["queued"])
        # Ayni gun ikinci kez kuyruklamaz
        r2 = daily_digest.maybe_queue_daily_digest(self.conn, target_hour=21, force=False, now=dt_21)
        self.assertFalse(r2["queued"])
        self.assertEqual(r2["reason"], "already_sent_today")

    def test_11_linked_devices_inventory_parser_and_unknown_device_p0_alarm(self):
        raw = "Link a device\nGoogle Chrome (Windows) Last active today at 10:40\nSafari (macOS) Last active today at 10:42"
        parsed = linked_devices.parse_linked_devices_text(raw)
        self.assertEqual(len(parsed), 2)
        ev = linked_devices.evaluate_linked_devices(self.conn, parsed, alarm_on_unknown=True, queue_wa_alert=False)
        self.assertFalse(ev["ok"])
        self.assertEqual(ev["known_count"], 1)
        self.assertEqual(ev["unknown_count"], 1)
        self.assertTrue(ev["alarm"]["routed"])
        # Onaylandiktan sonra ok=True olmali
        linked_devices.approve_device("Safari (macOS)", platform="macOS")
        ev2 = linked_devices.evaluate_linked_devices(self.conn, parsed, alarm_on_unknown=True, queue_wa_alert=False)
        self.assertTrue(ev2["ok"])
        self.assertEqual(ev2["unknown_count"], 0)

    def test_12_dynamic_cadence_doctor_18_schema_audit_and_ps_ast(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 21, 0))
        # Y8 dinamik kadans
        cp = cadence_scaler.compute_cadence_plan(self.conn)
        self.assertTrue(cp["ok"])
        self.assertEqual(len(cp["items"]), 6)
        # Ku5 API schema tutarliligi
        sa = web.api_schema_consistency_audit(self.conn)
        self.assertTrue(sa["ok"])
        # Doctor 18-degismez + lines!=None + paused SLA
        db.set_state(self.conn, "paused", True)
        self.conn.commit()
        doc = doctor.run_doctor(self.conn, fix=False)
        self.assertEqual(doc["total_checks"], 18)
        chat_chk = next(c for c in doc["checks"] if c["key"] == "chat_log_append_only")
        self.assertNotIn("lines=None", chat_chk["summary"])
        # CLI parser strict %% ve fast commands
        p = cli.build_parser()
        self.assertIn("cadence", p.format_help())
        h_cd, obj_cd, _ = cli.execute_fast(["cadence"])
        self.assertTrue(h_cd and obj_cd["ok"])
        # PowerShell AST dogrulamasi
        scripts_dir = self._orig_root / "scripts"
        for name in ("mcp-session-refresh.ps1", "post-commit-sentinel-check.ps1"):
            sp = scripts_dir / name
            self.assertTrue(sp.exists())
            ps_check = (
                f"$err=$null; $null=[System.Management.Automation.Language.Parser]::ParseFile('{sp}', [ref]$null, [ref]$err); "
                "if($err -and $err.Count -gt 0){ $err | ForEach-Object { $_.Message }; exit 1 } else { 'AST_OK' }"
            )
            r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_check], capture_output=True, text=True, timeout=15)
            self.assertEqual(r.returncode, 0, f"PS AST hatasi ({name}): {r.stdout} {r.stderr}")
            self.assertIn("AST_OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
