# -*- coding: utf-8 -*-
"""Round 11 Ajan 7/14 — ARASTIRMA (#yDdyTc) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import config, db
from hajjbot.agents_r11 import arastirma


class Round11Agent07ArastirmaTests(unittest.TestCase):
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

    def test_01_smart_spawn_budget_child_hard_cap_and_warn(self):
        b_ok = arastirma.smart_spawn_budget(self.conn, child_sessions_count=50)
        self.assertEqual(b_ok["recommended_max_concurrency"], 3)
        self.assertFalse(b_ok["should_skip_turn"])

        b_warn = arastirma.smart_spawn_budget(self.conn, child_sessions_count=250)
        self.assertEqual(b_warn["recommended_max_concurrency"], 1)

        b_hard = arastirma.smart_spawn_budget(self.conn, child_sessions_count=460)
        self.assertEqual(b_hard["recommended_max_concurrency"], 0)
        self.assertTrue(b_hard["should_skip_turn"])

    def test_02_cross_pack_query_guard_and_subagent_footer(self):
        gp = config.ROOT / "logs" / "qguard.json"
        r1 = arastirma.cross_pack_query_guard("tr-hac-umre", ['"chat.whatsapp.com" umre 2027', '"chat.whatsapp.com" hac kafilesi'], state_path=gp)
        self.assertEqual(r1["fresh_count"], 2)
        self.assertEqual(r1["blocked_duplicate_count"], 0)

        # Baska paket ayni sorguyu tekrar calistirmaya kalkarsa engellenmeli!
        r2 = arastirma.cross_pack_query_guard("tr-balkan", ['"chat.whatsapp.com" umre 2027', '"chat.whatsapp.com" balkan umre'], state_path=gp)
        self.assertEqual(r2["fresh_count"], 1)
        self.assertEqual(r2["blocked_duplicate_count"], 1)
        self.assertEqual(r2["blocked"][0]["prev_pack"], "tr-hac-umre")

        ft = arastirma.build_subagent_guard_footer("social-radar", max_sec=450)
        self.assertIn("450s", ft)
        self.assertIn("finally", ft)

    def test_03_scorecard_compact_brief_and_cleanup(self):
        sc = arastirma.pack_roi_scorecard(self.conn)
        self.assertTrue(sc["ok"])
        self.assertGreaterEqual(sc["packs_count"], 16)

        br = arastirma.arastirma_compact_brief(self.conn, child_sessions_count=450)
        self.assertTrue(br["ok"])
        self.assertLess(br["bytes"], 350)
        self.assertTrue(br["brief"]["skip"])

        ip = config.ROOT / "data" / "agent_inbox" / "arastirma.jsonl"
        ip.write_text(json.dumps({"id": "a1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = arastirma.clean_arastirma_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
