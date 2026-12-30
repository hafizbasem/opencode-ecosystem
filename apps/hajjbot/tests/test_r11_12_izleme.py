# -*- coding: utf-8 -*-
"""Round 11 Ajan 12/14 — IZLEME / SAATLIK (#FxdSTb) birim ve entegrasyon testleri."""

import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, identities, token_economy, zero_llm
from hajjbot.agents_r11 import izleme


class Round11Agent12IzlemeTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs").mkdir(parents=True, exist_ok=True)
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def _make_fake_ocdb(self, tok_1h=200_000_000, name="fake_oc.db"):
        dbp = config.ROOT / name
        c = sqlite3.connect(str(dbp))
        try:
            c.execute("CREATE TABLE session_v2 (id TEXT PRIMARY KEY, title TEXT)")
            c.execute("CREATE TABLE session_message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT)")
            c.execute("INSERT INTO session_v2 VALUES ('ses_aaa111', 'HajjBot · Araştırma #yDdyTc')")
            now_ms = int(time.time() * 1000)
            c.execute(
                "INSERT INTO session_message VALUES ('m1', 'ses_aaa111', ?, ?)",
                (now_ms - 600_000, json.dumps({"tokens": {"input": 1000, "output": 500, "cache": {"read": tok_1h, "write": 0}}})),
            )
            c.commit()
        finally:
            c.close()
        return dbp

    def test_01_turkish_dotted_i_budget_bug_and_role_aliases(self):
        # R11-B3: "İzleme" artik coordinator degil 'usage' (50K) olarak taninmali!
        self.assertEqual(token_economy._infer_budget_role("HajjBot · OpenCode İzleme #FxdSTb"), "usage")
        self.assertEqual(token_economy._infer_budget_role("HajjBot · WA İçi Tarama (6s) #TZtvm8"), "wa_scan")
        # R11-B2: Tum Turkce/alias rol adlari kanonik role donmeli!
        self.assertEqual(identities.normalize_role("usage"), "IZLEME")
        self.assertEqual(identities.normalize_role("SAATLİK"), "IZLEME")
        self.assertEqual(identities.normalize_role("Süpervizör"), "SUPERVIZOR")
        self.assertEqual(identities.normalize_role("Köprü"), "KOPRU")
        self.assertEqual(identities.normalize_role("Temizlik"), "TEMIZLIK")

    def test_02_burn_rate_forecast_and_spike_detector(self):
        dbp = self._make_fake_ocdb(tok_1h=200_000_000)
        fc = izleme.burn_rate_forecast(db_path=dbp, daily_budget_tokens=1_000_000_000)
        self.assertTrue(fc["ok"])
        self.assertEqual(fc["tokens_1h_M"], 200.0)
        self.assertGreater(fc["quota_eta_hours"], 0.0)

        sp = izleme.detect_session_token_spikes(db_path=dbp, spike_1h_tokens=150_000_000)
        self.assertFalse(sp["ok"])
        self.assertEqual(sp["spikes_count"], 1)
        self.assertEqual(sp["spikes"][0]["escalation_target"], "DENETCI")

        z = izleme.zero_llm_usage_execute(db_path=self._make_fake_ocdb(tok_1h=5_000_000, name="fake_oc_low.db"))
        self.assertTrue(z["ok"])
        self.assertFalse(z["needs_llm"])
        self.assertGreater(z["tokens_saved_est"], 150000)

    def test_03_usage_inbox_migration_template_v6_and_spec(self):
        old_p = config.ROOT / "data" / "agent_inbox" / "usage.jsonl"
        old_p.write_text(json.dumps({"id": "u1", "read": False, "text": "not"}) + "\n", encoding="utf-8")
        mig = izleme.migrate_usage_inbox_to_izleme(dry_run=False)
        self.assertTrue(mig["ok"])
        self.assertEqual(mig["usage_records_migrated"], 1)
        self.assertTrue(mig["usage_file_removed"])
        self.assertTrue(mig["izleme_inbox_exists"])

        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("opencode_usage", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["opencode_usage"]["prompt"])


if __name__ == "__main__":
    unittest.main()
