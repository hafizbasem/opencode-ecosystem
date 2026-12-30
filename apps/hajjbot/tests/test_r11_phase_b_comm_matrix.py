# -*- coding: utf-8 -*-
"""Round 11 Faz B — 14 Ajan Iletisim Ispatlari & Kapsama Matrisi Regresyon Testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import agent_bus, agents, comptia, config, db, identities
from hajjbot.agents_r11 import koordinator

PHASE_B_PAIRS = [
    ("DENETCI", "SUPERVIZOR", "nabiz_alarm_korelasyonu"),
    ("DENETCI", "KOORDINATOR", "alarm_eskalasyon_ve_ttl"),
    ("SUPERVIZOR", "DENETCI", "3dk_nabiz_streak_devri"),
    ("SUPERVIZOR", "KOPRU", "kopru_canlilik_gozlemi"),
    ("KOPRU", "KOMUT", "outbox_inbox_el_sikismasi"),
    ("KOPRU", "JOIN", "tab_lease_cakismasiz_koordinasyon"),
    ("KOMUT", "KOPRU", "komut_sla_teslimat_teyidi"),
    ("KOMUT", "KOORDINATOR", "riskli_komut_onay_eskalasyonu"),
    ("JOIN", "VALIDATE", "taze_tr_aday_havuzu_besleme"),
    ("JOIN", "KOPRU", "staging_tab_lease_uyumu"),
    ("VALIDATE", "ARASTIRMA", "outbox_terfi_ve_dupe_geri_bildirimi"),
    ("VALIDATE", "JOIN", "tr_uclu_sinyal_kuyruk_teslimi"),
    ("ARASTIRMA", "TR-HAC", "429_motor_rotasyon_paylasimi"),
    ("ARASTIRMA", "VALIDATE", "paket_roi_karantina_senkronu"),
    ("TR-HAC", "ARASTIRMA", "tr_sorgu_cakisma_korumasi"),
    ("TR-HAC", "JOIN", "tr_kuyruk_derinlik_dengesi"),
    ("WA-TARAMA", "VALIDATE", "whatsapp_ici_link_devri"),
    ("WA-TARAMA", "LISTE", "zengin_sohbet_snapshot_secimi"),
    ("LISTE", "WA-TARAMA", "snapshot_yeni_grup_farki"),
    ("LISTE", "RAPOR", "kategori_ve_konu_sayim_devri"),
    ("RAPOR", "LISTE", "envanter_drift_ve_rapor_uyumu"),
    ("RAPOR", "IZLEME", "24sa_token_verim_sentezi"),
    ("IZLEME", "DENETCI", "burn_rate_ve_sicrama_uyarisi"),
    ("IZLEME", "RAPOR", "saatlik_kullanim_ozet_devri"),
    ("TEMIZLIK", "ARASTIRMA", "cocuk_oturum_budama_manifesti"),
    ("TEMIZLIK", "KOORDINATOR", "14_pin_koruma_ve_temizlik_onayi"),
    ("KOORDINATOR", "DENETCI", "komuta_brifingi_ve_on_ucus"),
    ("KOORDINATOR", "KOMUT", "kullanici_baslat_karar_protokolu"),
]


class Round11PhaseBCommMatrixTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "lists").mkdir(parents=True, exist_ok=True)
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

    def test_01_all_14_agents_28_pairs_7_gates_and_coverage_matrix(self):
        partners_by_agent = {}
        for idx, (a, b, topic) in enumerate(PHASE_B_PAIRS):
            # Her ajanin ilk ciftinde WA aynasi kuyrukla (14 ayna + 28 cift tam ispat)
            res = koordinator.run_agent_pair_dialogue(
                self.conn, a, b, topic, mirror_wa=(idx % 2 == 0), drain_after=True
            )
            self.assertTrue(res["ok"], f"Failed pair {a}<->{b}: {res}")
            self.assertTrue(res["echo_verified"], f"Echo failed {a}<->{b}")
            self.assertEqual(res["turns"], 4)
            self.assertEqual(res["lost_outbox"], 0)
            self.assertEqual(res["lost_inbox"], 0)
            partners_by_agent.setdefault(a, set()).add(b)

        # Kapsama matrisi: 14 ajanin TAMAMI en az 2 farkli partnerle ispat vermis olmali!
        self.assertEqual(len(partners_by_agent), 14)
        for role, pset in partners_by_agent.items():
            self.assertGreaterEqual(len(pset), 2, f"{role} partner < 2: {pset}")

        # APPEND-ONLY sohbet butunlugu + agents_chat ayna sayisi
        integ = agent_bus.verify_chat_integrity()
        self.assertTrue(integ["ok"], integ)
        ob = comptia._load(comptia.OUTBOX(), [])
        ag_msgs = [m for m in ob if m.get("channel") == "agents_chat"]
        self.assertEqual(len(ag_msgs), 14)

    def test_02_message_is_not_task_preserves_active_agent_lock(self):
        # JOIN aktif kilit tutarken mesaj geldiginde kilidi bolmez, deferred_until_turn_end=True olur!
        agents.acquire(self.conn, "join", lease=300)
        res = agent_bus.post_message(
            "KOPRU",
            "ses_d63f5cbd2ffe7ji32HTtwIXyz7",
            "Bilgi notu: outbox tamamlandi (Mesaj!=Gorev testi).",
            tag="BILGI",
            target="JOIN",
            conn=self.conn,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["inbox"]["deferred_until_turn_end"])
        self.assertTrue(res["inbox"]["active_lock_preserved"])
        self.assertTrue(res["inbox"]["message_is_not_task"])

    def test_03_all_14_roles_observe_peer_readonly_without_mutation(self):
        roles = [
            "DENETCI", "SUPERVIZOR", "KOPRU", "KOMUT", "JOIN", "VALIDATE",
            "ARASTIRMA", "TR-HAC", "WA-TARAMA", "LISTE", "RAPOR", "IZLEME",
            "TEMIZLIK", "KOORDINATOR",
        ]
        for i, obs in enumerate(roles):
            peer = roles[(i + 1) % len(roles)]
            r = koordinator.observe_peer_readonly(self.conn, obs, peer)
            self.assertTrue(r["ok"], f"{obs}->{peer}")
            self.assertTrue(r["readonly"])
            self.assertTrue(r["message_is_not_task"])
            self.assertTrue(len(r["observed_summary"]) > 10)


if __name__ == "__main__":
    unittest.main()
