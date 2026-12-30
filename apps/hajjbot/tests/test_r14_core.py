"""Round-14 cekirdek testleri: comm_v2 + autonomy_core (isolated temp ROOT)."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import autonomy_core, comm_v2, config, db


class Round14CoreTests(unittest.TestCase):
    def setUp(self):
        self._old_root = config.ROOT
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        (self.tmp / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (self.tmp / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp / "STOP-COORDINATOR.txt").write_text("stop", encoding="utf-8")
        # Canli DB'ye salt-okunur baglanti; yazma islemleri tmp ROOT altinda!
        self.conn = db.connect()
        config.ROOT = self.tmp

    def tearDown(self):
        config.ROOT = self._old_root
        self.conn.close()
        self._td.cleanup()

    def test_01_presence_threads_nudge_and_conflict_ledger(self):
        e = comm_v2.update_presence("DENETCI", state="online", reply_ms=18.5, note="pulse")
        self.assertEqual(e["role"], "DENETCI")
        self.assertEqual(e["replies_count"], 1)
        pa = comm_v2.presence_audit(silent_threshold_sec=600)
        self.assertEqual(pa["online_count"], 1)
        self.assertEqual(pa["silent_count"], 13)

        t = comm_v2.upsert_thread("thr_1", ["DENETCI", "SUPERVIZOR"], "nabiz", status="resolved", turns=4, echo_verified=True)
        self.assertEqual(t["status"], "resolved")
        self.assertEqual(comm_v2.list_threads()["total"], 1)

        nd = comm_v2.enqueue_nudge("DENETCI", "SUPERVIZOR", "cevapsiz thread", thread_id="thr_1", conn=self.conn)
        self.assertTrue(nd["ok"])
        ak = comm_v2.ack_nudge(nd["nudge"]["nudge_id"], "SUPERVIZOR")
        self.assertTrue(ak["ack"]["acked"])

        cf = comm_v2.record_conflict_resolution("thr_1", "DENETCI", "SUPERVIZOR", "p", "c", "consensus", "bus_x")
        self.assertTrue(cf["echo_verified"])

    def test_02_deep_observe_all_14_peers_and_pair_debate_echo(self):
        for role in comm_v2.CANONICAL_14_ROLES:
            obs = comm_v2.deep_observe_peer(self.conn, "KOORDINATOR", role)
            self.assertTrue(obs["ok"], f"observe failed for {role}")
            self.assertTrue(obs["readonly"])
            self.assertTrue(obs["message_is_not_task"])
            self.assertTrue(obs["summary"])

        pair = comm_v2.run_full_mesh_pair(self.conn, "DENETCI", "SUPERVIZOR", queue_direct_wa=True)
        self.assertTrue(pair["ok"], pair)
        self.assertEqual(pair["turns"], 4)
        self.assertTrue(pair["echo_verified"])
        self.assertEqual(pair["lost_outbox"], 0)
        self.assertEqual(pair["lost_inbox"], 0)
        self.assertIsNotNone(pair["outbox_msg_id"])

    def test_03_autonomy_goals_memory_m5_gate_and_self_initiation(self):
        g = autonomy_core.load_or_init_goals("JOIN")
        self.assertGreaterEqual(len(g["goals"]), 2)
        autonomy_core.upsert_goal("JOIN", "g_custom", "Yeni hedef", priority=99)
        self.assertEqual(autonomy_core.load_or_init_goals("JOIN")["goals"][0]["id"], "g_custom")

        # Rol-ici guvenli aksiyon -> serbest; canli uretim / rol-disi -> M5 sert fren!
        ok_g = autonomy_core.evaluate_m5_gate("SUPERVIZOR", "autonomous_peer_discussion", enqueue_card=False)
        self.assertTrue(ok_g["allowed"])
        blk_heal = autonomy_core.evaluate_m5_gate("SUPERVIZOR", "watchdog_heal", reason="test", enqueue_card=True)
        self.assertFalse(blk_heal["allowed"])
        self.assertIsNotNone(blk_heal["card_id"])
        blk_pin = autonomy_core.evaluate_m5_gate("TEMIZLIK", "delete_protected_pin", reason="test", enqueue_card=True)
        self.assertFalse(blk_pin["allowed"])

        res = autonomy_core.self_initiate_conversation(
            self.conn,
            role="JOIN",
            target_peer="TR-HAC",
            when_trigger="tr_queue_lt_15",
            why_reason="TR kuyruk 7 aday (<15)",
            how_action="TR-HAC temiz 6-platform hazirligi baslatsin",
            unsafe_action_probe="wa_live_join",
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["m5_blocked_unsafe_action"])
        self.assertEqual(len(res["msg_ids"]), 3)
        self.assertGreaterEqual(res["self_evaluation"]["decisions_recorded"], 1)


if __name__ == "__main__":
    unittest.main()
