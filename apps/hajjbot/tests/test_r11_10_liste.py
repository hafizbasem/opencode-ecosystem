# -*- coding: utf-8 -*-
"""Round 11 Ajan 10/14 — LISTE (#FYm5LG) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, token_economy, zero_llm
from hajjbot.agents_r11 import liste


class Round11Agent10ListeTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "lists").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs").mkdir(parents=True, exist_ok=True)
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_inventory_audit_and_wa_lists_sync_plan(self):
        (config.ROOT / "lists" / "link-kayit-defteri.csv").write_text("code,status\nA,pending\nB,joined\n", encoding="utf-8")
        (config.ROOT / "lists" / "kullanici-gruplari-snapshot.json").write_text(
            json.dumps({"gruplar": [{"ad": "Umre Grubu 1"}, {"ad": "Hac Grubu 2"}]}), encoding="utf-8"
        )
        (config.ROOT / "lists" / "whatsapp-listeleri-tanimlari.json").write_text(
            json.dumps({"listeler": [{"ad": "Türkçe İslami", "gruplar": [f"G{i}" for i in range(25)]}]}), encoding="utf-8"
        )
        inv = liste.audit_lists_inventory(self.conn)
        self.assertTrue(inv["ok"])
        self.assertEqual(inv["files_count"], 3)
        self.assertEqual(inv["link_registry_rows"], 2)

        sp = liste.build_wa_lists_sync_plan(chunk_size=10)
        self.assertTrue(sp["ok"])
        self.assertEqual(sp["lists_count"], 1)
        self.assertEqual(sp["total_chunks"], 3)

    def test_02_incremental_export_hash_guard_and_zero_llm(self):
        sp = config.ROOT / "logs" / "exp.json"
        r1 = liste.export_lists_incremental(self.conn, state_path=sp, dry_run=False)
        self.assertFalse(r1["unchanged"])
        self.assertTrue(r1["written"])
        r2 = liste.export_lists_incremental(self.conn, state_path=sp, dry_run=False)
        self.assertTrue(r2["unchanged"])
        self.assertFalse(r2["written"])

        z = zero_llm.evaluate_turn(self.conn, "liste")
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])

    def test_03_budget_role_spec_compact_brief_and_cleanup(self):
        self.assertEqual(token_economy.ROLE_CONTEXT_BUDGETS["liste"], 60_000)
        self.assertEqual(token_economy._infer_budget_role("HajjBot · Liste ve Envanter #FYm5LG"), "liste")

        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("liste", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["liste"]["prompt"])

        br = liste.liste_compact_brief(self.conn)
        self.assertLess(br["bytes"], 360)

        ip = config.ROOT / "data" / "agent_inbox" / "liste.jsonl"
        ip.write_text(json.dumps({"id": "l1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = liste.clean_liste_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
