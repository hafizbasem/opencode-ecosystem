# -*- coding: utf-8 -*-
"""Round 11 Ajan 3/14 — KOPRU (#wIXyz7) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import comptia, config, db, zero_llm
from hajjbot.agents_r11 import kopru


class Round11Agent03KopruTests(unittest.TestCase):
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

    def test_01_channel_telemetry_and_agents_chat_mirror(self):
        res = kopru.queue_agents_chat_mirror(
            "Standup ozeti: tum kanallar saglikli.",
            sender_sig="[KOPRU #wIXyz7]",
            thread_id="r11_t1",
            partner_role="KOMUT",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["channel"], "agents_chat")
        self.assertTrue(res["protected"])
        with self.assertRaises(ValueError):
            kopru.queue_agents_chat_mirror("imzasiz", sender_sig="BAD_SIG")

        tel = kopru.channel_delivery_telemetry(window_hours=24.0)
        self.assertTrue(tel["ok"])
        self.assertTrue(tel["agents_chat_ready"])
        self.assertEqual(tel["channels"]["agents_chat"]["pending"], 1)

        cs = kopru.kopru_compact_status()
        self.assertTrue(cs["ok"])
        self.assertLess(cs["bytes"], 260)

    def test_02_fair_dispatch_priority_and_deadletter_requeue(self):
        # 5 celebration + 1 alert + 1 command + 1 agents_chat -> alert, command ve agents_chat ASLA ezilmemeli!
        items = (
            [{"id": f"c{i}", "channel": "celebrations", "text": "kutlama"} for i in range(5)]
            + [{"id": "a1", "channel": "alerts", "text": "P0"}]
            + [{"id": "cmd1", "channel": "command", "text": "yanit"}]
            + [{"id": "ag1", "channel": "agents_chat", "text": "ayna"}]
        )
        plan = kopru.plan_fair_dispatch_batch(items, max_per_turn=6, max_per_channel=3)
        ids = [m["id"] for m in plan["batch"]]
        self.assertEqual(ids[0], "a1")
        self.assertEqual(ids[1], "cmd1")
        self.assertEqual(ids[2], "ag1")
        self.assertEqual(plan["selected_count"], 6)

        # Dead-letter requeue testi
        comptia._save(comptia.DEADLETTER(), [{"id": "dl_1", "channel": "alerts", "text": "Link https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQrStUv", "attempts": 5}])
        dry = kopru.requeue_deadletter(dry_run=True)
        self.assertEqual(dry["matched_count"], 1)
        self.assertNotIn("AbCdEfGhIjKlMnOpQrStUv", dry["previews"][0]["preview"])
        app = kopru.requeue_deadletter(msg_id="dl_1", dry_run=False)
        self.assertEqual(app["requeued_count"], 1)
        self.assertEqual(app["remaining_deadletter"], 0)

    def test_03_zero_llm_bridge_gate_and_artifact_cleanup(self):
        # Bos outbox + taze inbox poll -> 0 LLM token!
        comptia._save(comptia.OUTBOX(), [])
        comptia._save(comptia.BRIDGE(), {"last_inbox_poll_at": config.now_iso()})
        z = zero_llm.evaluate_turn(self.conn, "bridge")
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])
        self.assertEqual(z["action"], "skip_empty_outbox_fresh_inbox")
        self.assertGreater(z["tokens_saved_est"], 400000)

        # STOP-COORDINATOR varken kesin 0 token
        (config.ROOT / "STOP-COORDINATOR.txt").write_text("STOP", encoding="utf-8")
        z2 = zero_llm.evaluate_turn(self.conn, "bridge")
        self.assertFalse(z2["needs_llm"])
        self.assertEqual(z2["action"], "skip_stop_coordinator")

        # Cleanup
        ip = config.ROOT / "data" / "agent_inbox" / "kopru.jsonl"
        ip.write_text(json.dumps({"id": "k1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = kopru.clean_kopru_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_before"], 1)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
