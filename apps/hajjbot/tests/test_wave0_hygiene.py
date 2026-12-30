# -*- coding: utf-8 -*-
"""Wave 0 (v3.0) real data hygiene & self-invite shield regression tests."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from hajjbot import agent_bus, config, db, fleet_machines, ingest  # noqa: E402


class TestWave0Hygiene(unittest.TestCase):
    def test_01_ingest_wa_group_info_goes_directly_to_already_member(self):
        with tempfile.TemporaryDirectory() as td:
            orig_root = config.ROOT
            orig_db = config.PATHS.get("db")
            conn = None
            try:
                config.ROOT = Path(td)
                (Path(td) / "logs").mkdir(parents=True, exist_ok=True)
                config.PATHS["db"] = str(Path(td) / "test.sqlite3")
                conn = db.connect()
                db.init_db(conn, force=True)
                in_file = Path(td) / "self_invite.txt"
                in_file.write_text(
                    "tr|wa-group-info-invite-r25b|Turkiye|Bireysel UMRE Yardımlaşma|kendi grubumuz|SelfInviteTestCode1234\n",
                    encoding="utf-8",
                )
                res = ingest.ingest_file(conn, in_file, do_validate=False, quiet=True)
                row = conn.execute(
                    "SELECT status FROM groups WHERE code=?",
                    ("SelfInviteTestCode1234",),
                ).fetchone()
                self.assertEqual(res.get("added"), 0)
                self.assertEqual(res.get("inventory_added"), 1)
                self.assertEqual(row["status"], "already_member")
            finally:
                if conn is not None:
                    conn.close()
                config.ROOT = orig_root
                if orig_db is not None:
                    config.PATHS["db"] = orig_db

    def test_02_agent_bus_resolve_alarm_clears_and_audits(self):
        with tempfile.TemporaryDirectory() as td:
            orig_root = config.ROOT
            try:
                config.ROOT = Path(td)
                (Path(td) / "logs").mkdir(parents=True, exist_ok=True)
                alarms_path = Path(td) / "logs" / "alarms-active.json"
                alarms_path.write_text(
                    json.dumps(
                        [
                            {
                                "content_hash": "abc123def456",
                                "title": "tab_lost_wa_join",
                                "ts": "2026-12-24T10:00:00+03:00",
                            },
                            {
                                "content_hash": "fff999eee888",
                                "title": "other_active_alarm",
                                "ts": "2026-12-28T19:59:00+03:00",
                            },
                        ],
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
                res = agent_bus.resolve_alarm("abc123def456", resolver="ANTIGRAVITY #f8365f", note="verified healthy")
                self.assertTrue(res["ok"])
                self.assertTrue(res["resolved"])
                self.assertEqual(res["active_remaining"], 1)
                audit_file = Path(td) / "logs" / "alarms-resolved.jsonl"
                self.assertTrue(audit_file.exists())
                self.assertIn("abc123def456", audit_file.read_text(encoding="utf-8"))
            finally:
                config.ROOT = orig_root

    def test_03_fleet_machines_runtime_writes_stay_out_of_git_tracked_file(self):
        with tempfile.TemporaryDirectory() as td:
            orig_root = config.ROOT
            try:
                config.ROOT = Path(td)
                (Path(td) / "data").mkdir(parents=True, exist_ok=True)
                (Path(td) / "logs").mkdir(parents=True, exist_ok=True)
                tracked = Path(td) / "data" / "machines_fleet.json"
                initial = {
                    "schema_version": 1,
                    "updated_at": "2026-12-24T00:00:00+03:00",
                    "machines": {"BASEMASKA": {"id": "BASEMASKA", "role": "primary"}},
                }
                tracked.write_text(json.dumps(initial, indent=2), encoding="utf-8")
                mtime_before = tracked.stat().st_mtime_ns
                fleet_machines._save_registry(
                    {
                        "schema_version": 1,
                        "updated_at": "2026-12-28T22:00:00+03:00",
                        "machines": {"BASEMASKA": {"id": "BASEMASKA", "role": "primary"}},
                    }
                )
                self.assertEqual(tracked.stat().st_mtime_ns, mtime_before)
                rt = Path(td) / "logs" / "runtime" / "machines_fleet_runtime.json"
                self.assertTrue(rt.exists())
            finally:
                config.ROOT = orig_root

    def test_04_harvest_codes_name_normalization_and_self_shield(self):
        import harvest_codes

        self.assertEqual(
            harvest_codes._norm_name("  Bireysel UMRE Yardımlaşma!! "),
            harvest_codes._norm_name("bireysel umre yardimlasma"),
        )


if __name__ == "__main__":
    unittest.main()
