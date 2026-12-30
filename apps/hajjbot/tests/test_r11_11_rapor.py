# -*- coding: utf-8 -*-
"""Round 11 Ajan 11/14 — RAPOR (#WkZb1G) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import config, db, zero_llm
from hajjbot.agents_r11 import rapor


class Round11Agent11RaporTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "reports").mkdir(parents=True, exist_ok=True)
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_report_delta_and_unchanged_zero_llm_skip(self):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("RepCode000000000000001", "https://chat.whatsapp.com/RepCode000000000000001", "Umre 1", "tr", "TR", "web", "joined", now_s, now_s, now_s),
        )
        self.conn.commit()
        d1 = rapor.compute_report_delta(self.conn, save_snapshot=True)
        self.assertTrue(d1["ok"])
        self.assertIn("Son Turdan Bu Yana", d1["delta_box"])
        d2 = rapor.compute_report_delta(self.conn, save_snapshot=False)
        self.assertTrue(d2["unchanged"])

        br = rapor.rapor_compact_brief(self.conn)
        self.assertLess(br["bytes"], 320)
        z = zero_llm.evaluate_turn(self.conn, "report", execute_deterministic=True, since_hash=br["hash"])
        self.assertTrue(z["ok"])
        self.assertTrue(z["unchanged"])
        self.assertFalse(z["needs_llm"])
        self.assertEqual(z["action"], "skip_report_unchanged")

    def test_02_multi_topic_breakdown_and_report_pruning(self):
        tb = rapor.multi_topic_executive_breakdown(self.conn)
        self.assertTrue(tb["ok"])
        self.assertGreaterEqual(tb["topics_count"], 4)

        for i in range(5):
            (config.ROOT / "reports" / f"rapor-2026120{i}.md").write_text(f"r{i}", encoding="utf-8")
        pr = rapor.prune_old_reports(keep=3, dry_run=False)
        self.assertEqual(pr["kept_count"], 3)
        self.assertEqual(pr["archived_count"], 2)

    def test_03_mask_verification_and_cleanup(self):
        vm = rapor.verify_report_masked("Link: https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQrStUv", sanitize=True)
        self.assertFalse(vm["ok"])
        self.assertEqual(vm["raw_invite_hits"], 1)
        self.assertNotIn("AbCdEfGhIjKlMnOpQrStUv", vm["text"])

        ip = config.ROOT / "data" / "agent_inbox" / "rapor.jsonl"
        ip.write_text(json.dumps({"id": "r1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = rapor.clean_rapor_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
