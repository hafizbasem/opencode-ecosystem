# -*- coding: utf-8 -*-
"""Round 11 Ajan 9/14 — WA-TARAMA (#TZtvm8) birim ve entegrasyon testleri."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from hajjbot import automations_plan, config, db, identities, zero_llm
from hajjbot.agents_r11 import wa_tarama


class Round11Agent09WaTaramaTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self.tmp = tempfile.TemporaryDirectory()
        config.ROOT = Path(self.tmp.name)
        (config.ROOT / "data" / "agent_inbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (config.ROOT / "config.json").write_text((self._orig_root / "config.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.conn = db.connect()
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        config.ROOT = self._orig_root
        self.tmp.cleanup()

    def test_01_incremental_top25_batch_and_readonly_js_contract(self):
        chats = [f"Umre Grubu {i}" for i in range(100)] + ["HajjBot · Durum & Rapor", "LINK"]
        sel = wa_tarama.select_incremental_scan_batch(chat_names=chats, batch_size=25)
        self.assertTrue(sel["ok"])
        self.assertEqual(sel["total_eligible_chats"], 100)
        self.assertEqual(sel["batch_size"], 25)
        self.assertEqual(sel["scope_reduction_pct"], 75.0)

        # Salt-okunur JS kontrati: 0 navigate, 0 click, 0 send, Node.js gecerli ifade
        js_p = self._orig_root / "browser" / "wa_scan_readonly_expr.js"
        txt = js_p.read_text(encoding="utf-8")
        self.assertNotIn("tools.browse.navigate", txt)
        self.assertNotIn(".click(", txt)
        self.assertNotIn("execCommand", txt)
        r = subprocess.run(
            ["node", "-e", "const m=require(process.argv[1]); console.log(m.buildReadonlyMainScanExpr().length);", str(js_p)],
            capture_output=True, text=True, check=True,
        )
        self.assertGreater(int(r.stdout.strip()), 200)

    def test_02_ingest_pre_dedupe_checkpoint_and_zero_llm_interval(self):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("KnownScanCode000000001", "https://chat.whatsapp.com/KnownScanCode000000001", "G", "tr", "TR", "web", "pending_check", now_s, now_s, now_s),
        )
        self.conn.commit()
        ing = wa_tarama.ingest_wa_scan_results(
            self.conn,
            "Bireysel Umre Grubu",
            ["KnownScanCode000000001", "FreshScanCode000000002", "FreshScanCode000000002"],
            write_outbox=True,
        )
        self.assertTrue(ing["ok"])
        self.assertEqual(ing["fresh_written"], 1)
        self.assertEqual(ing["dupes_skipped"], 1)
        self.assertTrue(Path(ing["outbox_file"]).exists())
        self.assertTrue((config.ROOT / "logs" / "wa-scan-last.json").exists())

        # 6 saat dolmadigi icin zero-llm 0 tokenle cikmali!
        z = zero_llm.evaluate_turn(self.conn, "wa-scan")
        self.assertFalse(z["needs_llm"])
        self.assertEqual(z["action"], "skip_interval_not_due")

    def test_03_strict_role_boundaries_spec_and_cleanup(self):
        for act in ("mesaj_gonderme", "grup_katilimi", "liste_degistirme", "open_wa_tab"):
            self.assertFalse(identities.check_role_permission("WA-TARAMA", act)["allowed"], act)
        specs = {s["key"]: s for s in automations_plan.build_all_agent_specs()}
        self.assertIn("wa_scan", specs)
        self.assertIn("STOP-COORDINATOR.txt", specs["wa_scan"]["prompt"])

        ip = config.ROOT / "data" / "agent_inbox" / "wa-tarama.jsonl"
        ip.write_text(json.dumps({"id": "w1", "read": False, "text": "test"}) + "\n", encoding="utf-8")
        cl = wa_tarama.clean_wa_tarama_artifacts(dry_run=False)
        self.assertEqual(cl["inbox_unread_after"], 0)


if __name__ == "__main__":
    unittest.main()
