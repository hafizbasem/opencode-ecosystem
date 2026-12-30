# -*- coding: utf-8 -*-
"""Round 11 Ajan 2/14 — SUPERVIZOR (#Qr6qgL) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, zero_llm
from hajjbot.agents_r11 import supervizor


class Round11Agent02SupervizorTests(unittest.TestCase):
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

    def test_01_fast_pulse_delta_and_zero_llm_execute(self):
        all_ok = lambda port: True
        p1 = supervizor.supervisor_pulse(self.conn, record_log=True, port_checker=all_ok)
        self.assertTrue(p1["ok"])
        self.assertLess(p1["bytes"], 350)
        self.assertTrue(p1["sla_ok"])
        self.assertTrue((config.ROOT / "logs" / "coordinator-supervisor.log").exists())

        p2 = supervizor.supervisor_pulse(self.conn, record_log=False, since_hash=p1["hash"], port_checker=all_ok)
        self.assertTrue(p2["unchanged"])

        z = zero_llm.evaluate_turn(self.conn, "supervisor", execute_deterministic=True, since_hash=p1["hash"])
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])
        self.assertGreater(z["tokens_saved_est"], 200000)

    def test_02_consecutive_outage_streak_escalates_to_denetci(self):
        sp = config.ROOT / "logs" / "sup-state.json"
        pulse_down = {"ports": {"panel": True, "browse": False, "agentd": True}, "lost": 0}
        # 1. tur: streak=1 -> henuz eskalasyon yok
        s1 = supervizor.track_service_streaks(pulse_down, state_path=sp, update_state=True)
        self.assertEqual(s1["streaks"]["browse_19988"], 1)
        self.assertEqual(s1["escalations_count"], 0)
        # 2. tur: streak=2 -> DENETCI'ye eskalasyon uretilir!
        s2 = supervizor.track_service_streaks(pulse_down, state_path=sp, update_state=True)
        self.assertEqual(s2["streaks"]["browse_19988"], 2)
        self.assertEqual(s2["escalations_count"], 1)
        self.assertEqual(s2["escalations"][0]["target"], "DENETCI")

    def test_03_hard_role_boundaries_sla_and_cleanup(self):
        b_heal = supervizor.enforce_supervisor_sla_and_boundaries(action="heal", elapsed_sec=1.0)
        self.assertFalse(b_heal["ok"])
        self.assertFalse(b_heal["permission"]["allowed"])
        b_wa = supervizor.enforce_supervisor_sla_and_boundaries(action="wa_tab", elapsed_sec=1.0)
        self.assertFalse(b_wa["ok"])
        b_sla = supervizor.enforce_supervisor_sla_and_boundaries(action="observe", elapsed_sec=50.0)
        self.assertFalse(b_sla["sla_ok"])

        ip = config.ROOT / "data" / "agent_inbox" / "supervizor.jsonl"
        ip.write_text("\n".join(json.dumps({"id": f"s{i}", "read": False, "text": "hb"}) for i in range(6)) + "\n", encoding="utf-8")
        cl = supervizor.clean_supervizor_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_before"], 6)
        self.assertEqual(cl["inbox_unread_after"], 0)

        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("supervisor", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["supervisor"]["prompt"])


if __name__ == "__main__":
    unittest.main()
