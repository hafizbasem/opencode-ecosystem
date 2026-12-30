# -*- coding: utf-8 -*-
"""Round 11 Ajan 1/14 — DENETCI (#CCxItY) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, zero_llm
from hajjbot.agents_r11 import denetci


class Round11Agent01DenetciTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "config.json").write_text((self._orig_root / "config.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_trend_ring_buffer_and_anomaly_detection(self):
        r1 = denetci.denetci_trend_snapshot(self.conn, record=True)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["points_stored"], 1)
        self.assertEqual(r1["max_points"], 96)
        # 105 nokta yazilinca 96 ile sinirli kalmali
        tp = config.ROOT / "logs" / "denetci-trend.jsonl"
        fake_pts = [{"ts_utc": "2026-12-23T00:00:00Z", "doctor_score": 95, "pending_check": 500, "joined_chat": 10, "outbox_pending": 0, "lost_total": 0, "paused": True} for _ in range(105)]
        tp.write_text("\n".join(json.dumps(x) for x in fake_pts) + "\n", encoding="utf-8")
        r2 = denetci.denetci_trend_snapshot(self.conn, record=True)
        self.assertEqual(r2["points_stored"], 96)

    def test_02_alarm_correlation_hysteresis_and_p0_bypass(self):
        hp = config.ROOT / "logs" / "hyst.json"
        issues = [
            {"severity": "P1", "title": "browse relay port 19988 timeout"},
            {"severity": "P1", "title": "extension zombie_half_open"},
            {"severity": "P0", "title": "WhatsApp QR ekrani tespit edildi"},
        ]
        # 1. tur: browse P1 (2 adet -> 1 kok) histerezis ile baskilanir; QR P0 bypass ile aninda gecer!
        c1 = denetci.correlate_alarms(issues, confirm_threshold=2, state_path=hp)
        self.assertEqual(c1["correlated_roots"], 2)
        self.assertEqual(c1["confirmed_count"], 1)
        self.assertEqual(c1["suppressed_flap_count"], 1)
        self.assertGreater(c1["noise_reduction_pct"], 50.0)
        # 2. ardisik tur: browse P1 artik teyit edilir!
        c2 = denetci.correlate_alarms(issues, confirm_threshold=2, state_path=hp)
        self.assertEqual(c2["confirmed_count"], 2)
        self.assertEqual(c2["suppressed_flap_count"], 0)

    def test_03_compact_pack_delta_and_zero_llm_execute(self):
        p1 = denetci.denetci_compact_pack(self.conn, record_trend=True)
        self.assertTrue(p1["ok"])
        self.assertLess(p1["bytes"], 1200)
        # Ayni hash ile 2. cagri unchanged donmeli
        p2 = denetci.denetci_compact_pack(self.conn, since_hash=p1["hash"], record_trend=False)
        self.assertTrue(p2["unchanged"])
        # 2. tick ile streak steady-state'e gelir; ayni hash ile 3. zero-llm cagrisi unchanged + 0 token doner!
        p2_steady = denetci.denetci_compact_pack(self.conn, record_trend=True)
        z = zero_llm.evaluate_turn(self.conn, "auditor", execute_deterministic=True, since_hash=p2_steady["hash"])
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])
        self.assertGreater(z["tokens_saved_est"], 200000)

    def test_04_reconcile_active_alarms_ttl_mttr_and_artifact_cleanup(self):
        old_ts = (config.now() - timedelta(hours=18)).isoformat(timespec="seconds")
        fresh_ts = (config.now() - timedelta(hours=1)).isoformat(timespec="seconds")
        ap = config.ROOT / "logs" / "alarms-active.json"
        ap.write_text(json.dumps([
            {"ts": old_ts, "severity": "P0", "title": "eski alarm"},
            {"ts": fresh_ts, "severity": "P1", "title": "taze alarm"},
        ]), encoding="utf-8")
        rec = denetci.reconcile_active_alarms(ttl_hours=12.0, dry_run=False)
        self.assertEqual(rec["before_count"], 2)
        self.assertEqual(rec["resolved_count"], 1)
        self.assertEqual(rec["after_count"], 1)
        self.assertGreater(rec["mttr_minutes"], 1000.0)

        # Log maskeleme + inbox drenaj
        lp = config.ROOT / "logs" / "denetci-alarmlar.log"
        lp.write_text("Link: https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQrStUv\n", encoding="utf-8")
        ip = config.ROOT / "data" / "agent_inbox" / "denetci.jsonl"
        ip.write_text("\n".join(json.dumps({"id": f"m{i}", "read": False, "text": "not"}) for i in range(5)) + "\n", encoding="utf-8")
        cl = denetci.clean_denetci_artifacts(dry_run=False)
        self.assertEqual(cl["raw_invites_masked"], 1)
        self.assertEqual(cl["inbox_unread_after"], 0)
        self.assertNotIn("AbCdEfGhIjKlMnOpQrStUv", lp.read_text(encoding="utf-8"))

        # Kanonik spec kontrolu (cekirdek 6 bozulmadan + extended auditor!)
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("auditor", specs)
        self.assertIn("role_contract", specs["auditor"])
        self.assertIn("STOP-COORDINATOR.txt", specs["auditor"]["prompt"])


if __name__ == "__main__":
    unittest.main()
