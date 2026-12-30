# -*- coding: utf-8 -*-
"""Round 11 Ajan 5/14 — JOIN (#gWwLQp) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import config, core, db, tab_lease, zero_llm
from hajjbot.agents_r11 import join_agent


class Round11Agent05JoinTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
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
        config.CONFIG.clear()
        config.CONFIG.update(self._orig_cfg)
        self.tmp.cleanup()

    def test_01_prepare_join_packet_and_defer_policy(self):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,validated_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("TrUmreJoin000000000001", "https://chat.whatsapp.com/TrUmreJoin000000000001", "İstanbul Umre Kafilesi 2027", "tr", "Türkiye", "web", "pending_check", now_s, now_s, now_s, now_s),
        )
        self.conn.commit()
        pkt = join_agent.prepare_join_packet(self.conn, tr_only=True)
        self.assertTrue(pkt["ok"])
        self.assertLess(pkt["bytes"], 450)
        self.assertTrue(pkt["packet"]["ready"])
        self.assertEqual(pkt["packet"]["candidate"]["code"], "TrUmreJoin000000000001")

        self.assertEqual(join_agent.defer_policy_for_reason("tab_busy")["defer_seconds"], 120)
        self.assertEqual(join_agent.defer_policy_for_reason("rate_limited")["defer_seconds"], 21600)
        self.assertTrue(join_agent.defer_policy_for_reason("expired")["terminal"])

    def test_02_zero_llm_tab_lease_skip_and_cadence_5min_alignment(self):
        cfg = json.loads((self._orig_root / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["agent_schedules"]["join"]["interval_minutes"], 5)
        self.assertEqual(cfg["automation"]["interval_minutes"], 5)
        self.assertGreaterEqual(cfg["agent_schedules"]["join"]["interval_minutes"] * 60, cfg["pace"]["min_interval_seconds"])

        # tab_lease bridge tarafindan kilitliyse zero-llm 0 tokenle cikmali!
        tab_lease.acquire(self.conn, owner="bridge", lease_seconds=120)
        z = zero_llm.evaluate_turn(self.conn, "join")
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])
        self.assertEqual(z["action"], "skip_tab_lease_busy")

    def test_03_funnel_analytics_top_tr_check_and_cleanup(self):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,validated_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("JoinedTr00000000000001", "https://chat.whatsapp.com/JoinedTr00000000000001", "Ankara Hac Grubu", "tr", "Türkiye", "web", "joined", now_s, now_s, now_s, now_s),
        )
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,validated_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("PendTr0000000000000002", "https://chat.whatsapp.com/PendTr0000000000000002", "Bursa Bireysel Umre 2027", "tr", "Türkiye", "web", "pending_check", now_s, now_s, now_s, now_s),
        )
        self.conn.commit()
        f = join_agent.join_funnel_analytics(self.conn)
        self.assertTrue(f["ok"])
        self.assertEqual(f["funnel"]["joined_chat"], 1)
        self.assertEqual(f["funnel"]["conversion_pct"], 100.0)

        tq = join_agent.verify_top_tr_queue(self.conn, limit=5)
        self.assertTrue(tq["ok"])
        self.assertEqual(tq["pass_rate_pct"], 100.0)

        ip = config.ROOT / "data" / "agent_inbox" / "join.jsonl"
        ip.write_text(json.dumps({"id": "j1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = join_agent.clean_join_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
