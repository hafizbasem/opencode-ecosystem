"""Round-14 Ajan 11/14 (RAPOR #WkZb1G) iletisim & otonomi birim testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import config, db
from hajjbot.agents_r14 import a11_rapor


class Round14Agent11RaporTests(unittest.TestCase):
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

    def test_rapor_5_improvements_and_standup_autonomy(self):
        res = a11_rapor.run_autonomous_cycle(self.conn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["improvements_count"], 5)
        self.assertEqual(res["c1_standup_sources"], 5)
        self.assertEqual(res["c3_raw_leaks"], 0)
        self.assertTrue(res["c4_autonomy_proof"]["m5_blocked_unsafe_action"])


if __name__ == "__main__":
    unittest.main()
