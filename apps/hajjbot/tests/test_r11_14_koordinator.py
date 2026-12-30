# -*- coding: utf-8 -*-
"""Round 11 Ajan 14/14 — KOORDINATOR (#l0tN2U) + Faz B motoru birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import __version__, automations_plan, config, db, web
from hajjbot.agents_r11 import koordinator


class Round11Agent14KoordinatorTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "data" / "backups").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "config.json").write_text((self._orig_root / "config.json").read_text(encoding="utf-8"), encoding="utf-8")
        (config.ROOT / "data" / "agent_registry.json").write_text(
            (self._orig_root / "data" / "agent_registry.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_coordinator_brief_pre_resume_and_tab_recovery_tree(self):
        br = koordinator.coordinator_brief(self.conn)
        self.assertTrue(br["ok"])
        self.assertLess(br["bytes"], 1800)
        self.assertEqual(br["brief"]["all_agent_specs"], 14)

        pr = koordinator.pre_resume_readiness_check(self.conn)
        self.assertEqual(pr["total"], 10)

        # Sekme kurtarma karar agaci ASLA otomatik sekme acmaz / yenilemez!
        for st in ("ok", "qr", "frozen", "missing", "blank"):
            dec = koordinator.coordinator_tab_recovery_decision(st)
            self.assertFalse(dec["auto_open_tab"])
            self.assertFalse(dec["auto_reload_tab"])
        ext = koordinator.coordinator_tab_recovery_decision("ok", extension_ok=False)
        self.assertEqual(ext["action"], "run_extension_self_heal_cycle")
        dup = koordinator.coordinator_tab_recovery_decision("ok", duplicate_count=1)
        self.assertEqual(dup["action"], "close_duplicate_keep_active_wa_join")

    def test_02_threaded_dialogue_7_gates_echo_and_wa_mirror(self):
        res = koordinator.run_agent_pair_dialogue(
            self.conn, "KOORDINATOR", "DENETCI", "test_komuta_senkronu", mirror_wa=True, drain_after=True
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["turns"], 4)
        self.assertTrue(res["echo_verified"])
        self.assertTrue(all(res["gates"].values()))
        self.assertEqual(res["lost_outbox"], 0)
        self.assertEqual(res["lost_inbox"], 0)
        self.assertIsNotNone(res["wa_mirror_msg_id"])

    def test_03_registry_v2_enrichment_v222_version_and_14_specs(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 22, 0))
        self.assertEqual(len(automations_plan.build_all_agent_specs()), 14)

        enr = koordinator.enrich_agent_registry_v2(dry_run=False)
        self.assertTrue(enr["ok"])
        self.assertGreaterEqual(enr["agents_enriched"], 14)
        reg = json.loads((config.ROOT / "data" / "agent_registry.json").read_text(encoding="utf-8"))
        self.assertEqual(reg["version"], 2)
        for meta in reg["agents"].values():
            self.assertIn("budget_tokens", meta)
            self.assertIn("inbox_file", meta)

        ip = config.ROOT / "data" / "agent_inbox" / "koordinator.jsonl"
        ip.write_text("\n".join(json.dumps({"id": f"k{i}", "read": True, "text": "x"}) for i in range(10)) + "\n", encoding="utf-8")
        cl = koordinator.clean_koordinator_artifacts(dry_run=False)
        self.assertEqual(cl["archived_count"], 10)
        self.assertLess(cl["after_bytes"], cl["before_bytes"])


if __name__ == "__main__":
    unittest.main()
