"""Round-14 Ajan 4/14 (KOMUT #d4MC2A) iletisim & otonomi birim testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import config, db
from hajjbot.agents_r14 import a04_komut


class Round14Agent04KomutTests(unittest.TestCase):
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

    def test_komut_5_improvements_and_security_autonomy(self):
        res = a04_komut.run_autonomous_cycle(self.conn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["improvements_count"], 5)
        self.assertTrue(res["c2_autonomy_proof"]["m5_blocked_unsafe_action"])
        self.assertTrue(res["c3_sla_nudge"])
        self.assertTrue(res["c4_injection_reported"])
        self.assertTrue(res["c5_m5_ok"])


if __name__ == "__main__":
    unittest.main()
