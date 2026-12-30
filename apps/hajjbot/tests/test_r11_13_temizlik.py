# -*- coding: utf-8 -*-
"""Round 11 Ajan 13/14 — TEMIZLIK (#anRPZG) birim ve entegrasyon testleri."""

import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, token_economy
from hajjbot.agents_r11 import temizlik


class Round11Agent13TemizlikTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "data" / "agent_registry.json").write_text(
            (self._orig_root / "data" / "agent_registry.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def _make_fake_ocdb(self):
        dbp = config.ROOT / "fake_tmz.db"
        c = sqlite3.connect(str(dbp))
        try:
            c.execute("CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, time_updated INTEGER)")
            c.execute("CREATE TABLE automation (id TEXT PRIMARY KEY, name TEXT, directory TEXT, status TEXT, run_count INTEGER)")
            old_ms = int((time.time() - 10 * 3600) * 1000)
            fresh_ms = int((time.time() - 600) * 1000)
            # Korumali PIN (parent_id olsa dahi ASLA budanmamali!) + 2 eski cocuk + 1 taze cocuk
            c.execute("INSERT INTO session_v2 VALUES ('ses_d63aaebb1ffem6zcmW0danRPZG', 'ses_d66faab96ffeE81PWuCHl0tN2U', 'Temizlik Ajanı', ?)", (old_ms,))
            c.execute("INSERT INTO session_v2 VALUES ('ses_child_old_000001', 'ses_d63f60c93ffeyNUbYrt1yDdyTc', 'sub1', ?)", (old_ms,))
            c.execute("INSERT INTO session_v2 VALUES ('ses_child_old_000002', 'ses_d63c9732fffeK0FJPYQBE9edd8', 'sub2', ?)", (old_ms,))
            c.execute("INSERT INTO session_v2 VALUES ('ses_child_new_000003', 'ses_d63f60c93ffeyNUbYrt1yDdyTc', 'sub3', ?)", (fresh_ms,))
            c.execute("INSERT INTO automation VALUES ('aut_old', 'Legacy', 'C:\\Users\\X\\OneDrive\\Default', 'paused', 5)")
            c.execute("INSERT INTO automation VALUES ('aut_new', 'Live', 'C:\\COMPUTERUSEAGENT', 'active', 10)")
            c.commit()
        finally:
            c.close()
        return dbp

    def test_01_cleanup_manifest_never_includes_14_protected_pins(self):
        dbp = self._make_fake_ocdb()
        mf = temizlik.build_cleanup_manifest(max_age_hours=6.0, db_path=dbp)
        self.assertTrue(mf["ok"])
        self.assertGreaterEqual(mf["protected_pins_excluded"], 14)
        self.assertEqual(mf["prunable_count"], 2)
        self.assertEqual(mf["prunable_by_parent"]["ARASTIRMA"], 1)
        self.assertEqual(mf["prunable_by_parent"]["TR-HAC"], 1)

    def test_02_legacy_automation_plan_and_disk_hygiene(self):
        dbp = self._make_fake_ocdb()
        leg = temizlik.legacy_automation_cleanup_plan(db_path=dbp)
        self.assertTrue(leg["ok"])
        self.assertEqual(leg["legacy_count"], 1)
        self.assertEqual(leg["active_count"], 1)

        hyg = temizlik.hygiene_disk_audit()
        self.assertTrue(hyg["ok"])
        self.assertGreaterEqual(hyg["logs_mb"], 0.0)

    def test_03_cleanup_budget_inbox_init_and_spec(self):
        self.assertEqual(token_economy.ROLE_CONTEXT_BUDGETS["cleanup"], 50_000)
        self.assertEqual(token_economy._infer_budget_role("Temizlik Ajanı #anRPZG"), "cleanup")

        res = temizlik.init_temizlik_inbox_and_sync_maps(dry_run=False)
        self.assertTrue(res["ok"])
        self.assertFalse(res["temizlik_inbox_existed_before"])
        self.assertTrue(res["temizlik_inbox_exists_after"])

        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("cleanup", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["cleanup"]["prompt"])


if __name__ == "__main__":
    unittest.main()
