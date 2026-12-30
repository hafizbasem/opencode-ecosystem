# -*- coding: utf-8 -*-
"""Round 11 Ajan 8/14 — TR-HAC (#E9edd8) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import agents, automations_plan, config, db, identities, zero_llm
from hajjbot.agents_r11 import tr_hac


class Round11Agent08TrHacTests(unittest.TestCase):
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

    def test_01_role_contract_complete_for_all_14_and_canonical_spec(self):
        # R11-B1 kapanisi: 14 kanonik rolden HICBIRI ROLE_CONTRACTS disinda kalmamali!
        reg = json.loads((self._orig_root / "data" / "agent_registry.json").read_text(encoding="utf-8"))
        reg_roles = {v["role"] for v in reg["agents"].values()}
        missing = reg_roles - set(identities.ROLE_CONTRACTS.keys())
        self.assertEqual(missing, set())
        self.assertFalse(identities.check_role_permission("TR-HAC", "wa_tab")["allowed"])

        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("tr_research", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["tr_research"]["prompt"])

    def test_02_clean_platform_queries_and_prefilter(self):
        nq = tr_hac.tr_hac_next_queries(self.conn, limit=6)
        self.assertTrue(nq["ok"])
        self.assertEqual(nq["selected_count"], 6)
        self.assertIn("instagram", [q["platform"] for q in nq["queries"]])

        cands = [
            {"code": "TrUmreValid00000000001", "name": "Bursa Bireysel Umre 2027", "lang": "tr", "region": "Türkiye"},
            {"code": "ForeignBad000000000002", "name": "PASAR UMROH INDONESIA", "lang": "tr", "region": "Indonesia"},
            {"code": "short", "name": "Invalid", "lang": "tr", "region": "TR"},
        ]
        pf = tr_hac.tr_hac_prefilter_candidates(self.conn, cands)
        self.assertEqual(pf["accepted_count"], 1)
        self.assertEqual(pf["rejected_count"], 2)

    def test_03_zero_llm_lock_collision_cadence_and_cleanup(self):
        cfg = json.loads((self._orig_root / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["agent_schedules"]["tr_research"]["interval_minutes"], 6)

        # Paylasimli kilit cakismasi -> 0 token cikis!
        agents.acquire(self.conn, "research-tr-hac-umre", lease=300)
        z = zero_llm.evaluate_turn(self.conn, "tr-research")
        self.assertFalse(z["needs_llm"])
        self.assertEqual(z["action"], "skip_shared_pack_lock_collision")

        br = tr_hac.tr_hac_compact_brief(self.conn)
        self.assertLess(br["bytes"], 260)

        ip = config.ROOT / "data" / "agent_inbox" / "tr-hac.jsonl"
        ip.write_text(json.dumps({"id": "t1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = tr_hac.clean_tr_hac_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
