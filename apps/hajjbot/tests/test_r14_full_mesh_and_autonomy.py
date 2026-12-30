"""Round-14 Tam-Mesh (14x13 = 91 cift = 182 yonlu hucre) + 14/14 Otonomi & M5 Freni Regresyon Testleri."""

import tempfile
import unittest
from pathlib import Path

from hajjbot import agent_bus, agents, autonomy_core, comm_v2, config, db
from hajjbot.agents_r14 import (
    a01_denetci,
    a02_supervizor,
    a03_kopru,
    a04_komut,
    a05_join,
    a06_validate,
    a07_arastirma,
    a08_tr_hac,
    a09_wa_tarama,
    a10_liste,
    a11_rapor,
    a12_izleme,
    a13_temizlik,
    a14_koordinator,
)


class Round14FullMeshAndAutonomyTests(unittest.TestCase):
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

    def test_01_full_mesh_91_pairs_182_directed_cells_364_messages_lost_zero(self):
        rep = comm_v2.run_all_91_pairs_full_mesh(self.conn)
        self.assertTrue(rep["ok"], f"Full mesh failed: {rep.get('failed_pairs')}")
        self.assertEqual(rep["agents_count"], 14)
        self.assertEqual(rep["unique_pairs_verified"], 91)
        self.assertEqual(rep["directed_cells_verified"], 182)
        self.assertEqual(rep["signed_messages_exchanged"], 364)
        self.assertEqual(rep["wa_pair_mirror_ledger_entries"], 91)
        self.assertEqual(rep["wa_agents_chat_outbox_digests"], 14)
        self.assertEqual(rep["lost_outbox"], 0)
        self.assertEqual(rep["lost_inbox"], 0)
        self.assertTrue(rep["chat_integrity"]["ok"])
        self.assertEqual(rep["chat_integrity"]["missing_bus_lines"], 0)
        for role in comm_v2.CANONICAL_14_ROLES:
            self.assertEqual(len(rep["matrix"][role]), 13, f"{role} missing partners")
            for p, cell in rep["matrix"][role].items():
                self.assertTrue(cell["ok"])
                self.assertTrue(cell["echo_verified"])
                self.assertEqual(cell["turns"], 4)
                self.assertTrue(cell["peer_obs"])
                self.assertTrue(cell["wa_mirror_id"])
        pa = comm_v2.presence_audit()
        self.assertEqual(pa["online_count"], 14)
        self.assertEqual(pa["silent_count"], 0)

    def test_02_all_14_agents_autonomous_cycles_and_m5_brakes(self):
        mods = [
            a01_denetci, a02_supervizor, a03_kopru, a04_komut, a05_join, a06_validate, a07_arastirma,
            a08_tr_hac, a09_wa_tarama, a10_liste, a11_rapor, a12_izleme, a13_temizlik, a14_koordinator,
        ]
        for m in mods:
            res = m.run_autonomous_cycle(self.conn)
            self.assertTrue(res["ok"], f"Autonomy cycle failed for {m.ROLE}: {res}")
            self.assertEqual(res["improvements_count"], 5)
        decs = autonomy_core.list_decisions(limit=200)
        self.assertGreaterEqual(decs["total"], 14)
        m5 = autonomy_core.list_m5_approval_cards()
        self.assertGreaterEqual(m5["total"], 14)


if __name__ == "__main__":
    unittest.main()
