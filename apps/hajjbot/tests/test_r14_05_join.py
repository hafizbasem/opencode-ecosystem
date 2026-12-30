"""Round-14 Ajan 5/14 (JOIN #gWwLQp) iletisim & otonomi birim testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import config, db
from hajjbot.agents_r14 import a05_join


class Round14Agent05JoinTests(unittest.TestCase):
    def setUp(self):
        self._old_root = config.ROOT
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        (self.tmp / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (self.tmp / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp / "STOP-COORDINATOR.txt").write_text("stop", encoding="utf-8")
        (self.tmp / "config.json").write_text(
            (self._old_root / "config.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self.conn = db.connect()
        config.ROOT = self.tmp

    def tearDown(self):
        config.ROOT = self._old_root
        self.conn.close()
        self._td.cleanup()

    def test_join_5_improvements_and_tr_starvation_autonomy(self):
        res = a05_join.run_autonomous_cycle(self.conn)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["improvements_count"], 5)
        self.assertTrue(res["c1_autonomy_proof"]["m5_blocked_unsafe_action"])
        # TR eligible havuzu tukendiginde top-10 bos olur (0 hatali gecis); doluysa %%100 olmali
        self.assertIn(res["c3_tr_top10_pass_pct"], (0.0, 100.0))
        self.assertTrue(res["c5_m5_ok"])


if __name__ == "__main__":
    unittest.main()
