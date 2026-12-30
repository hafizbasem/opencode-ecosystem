# -*- coding: utf-8 -*-
"""Round 11 Ajan 6/14 — VALIDATE (#GSba3n) birim ve entegrasyon testleri."""

import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import config, db
from hajjbot.agents_r11 import validate_agent


class Round11Agent06ValidateTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_diagnose_unchecked_pool_and_retry_state_gc(self):
        now_s = config.now_iso()
        future_s = (config.now() + timedelta(hours=2)).isoformat(timespec="seconds")
        past_s = (config.now() - timedelta(hours=1)).isoformat(timespec="seconds")
        rows = [
            ("FreshCode0000000000001", "unchecked", None, None),
            ("BackoffCode00000000002", "unchecked", None, "HTTP 429"),
            ("DueCode000000000000003", "unchecked", None, "timeout"),
            ("StuckCode0000000000004", "unchecked", now_s, "no og:title"),
            ("PromotedCode0000000005", "pending_check", now_s, "ok"),
        ]
        for code, st, vat, note in rows:
            self.conn.execute(
                "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,validated_at,validation_note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (code, f"https://chat.whatsapp.com/{code}", "Test", "tr", "TR", "web", st, now_s, vat, note, now_s, now_s),
            )
        db.set_state(
            self.conn,
            "validate_retry_state",
            {
                "BackoffCode00000000002": {"attempts": 2, "next_retry_at": future_s},
                "DueCode000000000000003": {"attempts": 1, "next_retry_at": past_s},
                "PromotedCode0000000005": {"attempts": 1, "next_retry_at": future_s},
                "GhostCode0000000000006": {"attempts": 3, "next_retry_at": future_s},
            },
        )
        self.conn.commit()

        diag = validate_agent.diagnose_unchecked_pool(self.conn)
        self.assertEqual(diag["total_unchecked"], 4)
        self.assertEqual(diag["buckets"]["fresh_unvalidated"], 1)
        self.assertEqual(diag["buckets"]["in_backoff_waiting"], 1)
        self.assertEqual(diag["buckets"]["backoff_due_now"], 1)
        self.assertEqual(diag["buckets"]["validated_at_stuck_invalid"], 1)

        gc = validate_agent.gc_validate_retry_state(self.conn, dry_run=False)
        self.assertEqual(gc["before_entries"], 4)
        self.assertEqual(gc["removed"], 2)
        self.assertEqual(gc["after_entries"], 2)

    def test_02_adaptive_429_shield_and_prefilter(self):
        self.assertEqual(validate_agent.adaptive_429_shield(0, 50)["mode"], "full_speed")
        self.assertEqual(validate_agent.adaptive_429_shield(2, 50)["mode"], "shield_light")
        self.assertEqual(validate_agent.adaptive_429_shield(10, 50)["mode"], "shield_medium")
        hard = validate_agent.adaptive_429_shield(25, 50)
        self.assertEqual(hard["mode"], "shield_hard")
        self.assertEqual(hard["threads"], 1)

        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("KnownInDb0000000000001", "https://chat.whatsapp.com/KnownInDb0000000000001", "G", "tr", "TR", "web", "pending_check", now_s, now_s, now_s),
        )
        self.conn.commit()
        pf = validate_agent.prefilter_outbox_codes(self.conn, ["KnownInDb0000000000001", "BrandNewCode0000000002", "BrandNewCode0000000002"])
        self.assertEqual(pf["skipped_in_db"], 1)
        self.assertEqual(pf["eligible_for_http"], 1)

    def test_03_compact_summary_and_cleanup(self):
        cs = validate_agent.validate_compact_summary(self.conn)
        self.assertTrue(cs["ok"])
        self.assertLess(cs["bytes"], 280)

        (config.ROOT / "inbox" / "outbox" / "empty.txt").write_text("", encoding="utf-8")
        ip = config.ROOT / "data" / "agent_inbox" / "validate.jsonl"
        ip.write_text(json.dumps({"id": "v1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = validate_agent.clean_validate_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)
        self.assertEqual(cl["empty_outbox_files_removed"], 1)


if __name__ == "__main__":
    unittest.main()
