"""Round-14 Ajan 1/14 (DENETCI #CCxItY) iletisim & otonomi birim testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import config, db
from hajjbot.agents_r14 import a01_denetci


class Round14Agent01DenetciTests(unittest.TestCase):
    def setUp(self):
        self._old_root = config.ROOT
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        (self.tmp / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (self.tmp / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp / "STOP-COORDINATOR.txt").write_text("stop", encoding="utf-8")
        (self.tmp / "config.json").write_text((self._old_root / "config.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.conn = db.connect()
        config.ROOT = self.tmp

    def tearDown(self):
        config.ROOT = self._old_root
        self.conn.close()
        self._td.cleanup()

    def test_denetci_5_improvements_and_autonomous_cycle(self):
        res = a01_denetci.run_autonomous_cycle(self.conn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["improvements_count"], 5)
        self.assertEqual(res["c1_silent_audit"]["nudges_sent"], 1)
        self.assertTrue(res["c2_autonomy_proof"]["m5_blocked_unsafe_action"])
        self.assertTrue(res["c3_escalation_bridge"]["escalate"])
        self.assertEqual(res["c4_standup"]["participants"], 14)
        self.assertTrue(res["c5_m5_and_eval"]["code_blocked"])
        self.assertTrue(res["c5_m5_and_eval"]["wa_tab_blocked"])


if __name__ == "__main__":
    unittest.main()
