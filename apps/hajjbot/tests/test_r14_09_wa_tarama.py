"""Round-14 Ajan 9/14 (WA-TARAMA #TZtvm8) iletisim & otonomi birim testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import config, db
from hajjbot.agents_r14 import a09_wa_tarama


class Round14Agent09WaTaramaTests(unittest.TestCase):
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

    def test_wa_tarama_5_improvements_and_readonly_m5(self):
        res = a09_wa_tarama.run_autonomous_cycle(self.conn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["improvements_count"], 5)
        self.assertTrue(res["c2_autonomy_proof"]["m5_blocked_unsafe_action"])
        self.assertTrue(res["c5_m5_ok"])


if __name__ == "__main__":
    unittest.main()
