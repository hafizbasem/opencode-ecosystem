"""Round-12 (v2.23.0) birim ve entegrasyon testleri:
- R12-F1: 14-Ajan SLA karnesi
- R12-F2: Canli/sentetik token tasarruf simulasyonu
- R12-F3: Salt-okunur otomasyon migrasyon paketi
- R12-F4: Capraz-ajan zaman cizelgesi
- R12-F5: Kilometre-tasi korumali akilli yedek saklama
- R12-BUG1: opencode-usage-template v6 temiz gecis + gercek [ref=] yakalama
- R12-BUG2: agent_bus mojibake onarimi
- R12-UI/OS: Web UI 14-Ajan Komuta Merkezi + PS1 AST sozdizimi + v2.23.0 sozlesmesi
"""

import json
import sqlite3
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from hajjbot import __version__, agent_bus, config, db, fleet_intel, identities
from hajjbot.agents_r11 import izleme


class Round12V223Tests(unittest.TestCase):
    def test_01_fleet_sla_scorecard_all_14_agents_and_grades(self):
        conn = db.connect()
        try:
            res = fleet_intel.fleet_sla_scorecard(conn)
            self.assertEqual(res["agents_count"], 14)
            self.assertIn(res["fleet_grade"], ("A+", "A", "B", "C", "D"))
            roles = {a["role"] for a in res["agents"]}
            for must in ("KOORDINATOR", "DENETCI", "SUPERVIZOR", "KOPRU", "KOMUT", "JOIN", "VALIDATE", "ARASTIRMA", "TR-HAC", "WA-TARAMA", "LISTE", "RAPOR", "IZLEME", "TEMIZLIK"):
                self.assertIn(must, roles)
            for a in res["agents"]:
                self.assertTrue(a["checks"]["contract"], f"missing contract: {a['role']}")
                self.assertTrue(a["checks"]["budget"], f"missing budget: {a['role']}")
                self.assertGreater(a["budget_tokens"], 0)
        finally:
            conn.close()

    def test_02_token_savings_simulator_with_synthetic_opencode_db(self):
        with tempfile.TemporaryDirectory() as td:
            oc_db = Path(td) / "opencode.db"
            c = sqlite3.connect(str(oc_db))
            c.execute("CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT)")
            c.execute("CREATE TABLE session_message (session_id TEXT, time_created INTEGER, data TEXT)")
            now_ms = int(time.time() * 1000)
            # Gercek kayitli oturum ID'lerinden 2 tanesine sentetik tuketim yaz
            reg = identities.list_registered_agents()
            sids = {identities.normalize_role(a["role"]): a["session_id"] for a in reg}
            sup_sid = sids["SUPERVIZOR"]
            val_sid = sids["VALIDATE"]
            c.execute("INSERT INTO session_v2 VALUES (?, NULL)", (sup_sid,))
            c.execute("INSERT INTO session_v2 VALUES (?, NULL)", (val_sid,))
            c.execute("INSERT INTO session_v2 VALUES ('child_val_1', ?)", (val_sid,))
            msg_sup = json.dumps({"role": "assistant", "tokens": {"input": 1000, "output": 10, "reasoning": 0, "cache": {"read": 1_000_000, "write": 0}}})
            msg_val = json.dumps({"role": "assistant", "tokens": {"input": 2000, "output": 50, "reasoning": 0, "cache": {"read": 2_000_000, "write": 0}}})
            c.execute("INSERT INTO session_message VALUES (?, ?, ?)", (sup_sid, now_ms - 1000, msg_sup))
            c.execute("INSERT INTO session_message VALUES (?, ?, ?)", ("child_val_1", now_ms - 500, msg_val))
            c.commit()
            c.close()

            sim = fleet_intel.token_savings_simulator(hours=24, db_path=oc_db)
            self.assertTrue(sim["ok"])
            self.assertTrue(sim["is_simulation"])
            self.assertTrue(sim["db_available"])
            self.assertGreater(sim["before_total_M"], 2.9)
            self.assertGreater(sim["projected_saved_M"], 2.5)
            self.assertGreater(sim["projected_reduction_pct"], 80.0)

    def test_03_automation_migration_bundle_readonly(self):
        with tempfile.TemporaryDirectory() as td:
            oc_db = Path(td) / "opencode.db"
            c = sqlite3.connect(str(oc_db))
            c.execute("CREATE TABLE automation (id TEXT PRIMARY KEY, name TEXT, status TEXT, session_id TEXT, trigger TEXT, action TEXT, directory TEXT, run_count INTEGER)")
            c.execute("INSERT INTO automation VALUES ('aut_old', 'Eski Join', 'paused', 'ses_old', 'FREQ=MINUTELY;INTERVAL=4', '{\"prompt\":\"eski prompt\"}', 'C:\\\\Users\\\\OneDrive\\\\whatsapp-groups', 10)")
            c.execute("INSERT INTO automation VALUES ('aut_new', 'HajjBot Join', 'paused', 'ses_new', 'FREQ=MINUTELY;INTERVAL=5', '{\"prompt\":\"wa.ps1 claim\"}', 'C:\\\\COMPUTERUSEAGENT\\\\whatsapp-groups', 5)")
            c.commit()
            c.close()

            b = fleet_intel.automation_migration_bundle(write_plan=False, db_path=oc_db)
            self.assertTrue(b["ok"])
            self.assertTrue(b["readonly_opencode_db"])
            self.assertEqual(b["canonical_specs_total"], 14)
            self.assertGreaterEqual(len(b["safe_steps"]), 4)

    def test_04_cross_agent_event_timeline_and_error_clustering(self):
        conn = db.connect()
        try:
            tl = fleet_intel.cross_agent_event_timeline(conn, limit=15)
            self.assertTrue(tl["ok"])
            self.assertLessEqual(tl["returned"], 15)
            self.assertIsInstance(tl["error_clusters"], list)
            self.assertIsInstance(tl["items"], list)
        finally:
            conn.close()

    def test_05_backup_smart_retention_preserves_milestones_and_days(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            # 12 dosya: 1 milestone (eski), 1 eski gun, 10 yeni ara yedek
            names = [
                "hajjbot-pre-round10-20261221-100000.sqlite3",  # milestone -> KORUNMALI
                "hajjbot-step-20261222-090000.sqlite3",         # 20261222 eski -> budanabilir
                "hajjbot-step-20261222-180000.sqlite3",         # 20261222 en yeni -> KORUNMALI
                "hajjbot-pre-r11-phase-b-20261223-120000.sqlite3",  # milestone -> KORUNMALI
            ] + [f"hajjbot-step-20261223-12{i:02d}00.sqlite3" for i in range(1, 9)]

            base_t = time.time() - 3600
            for idx, nm in enumerate(names):
                p = bdir / nm
                p.write_bytes(b"x" * 4096)
                t = base_t + idx * 60
                import os
                os.utime(p, (t, t))

            dry = fleet_intel.backup_smart_retention(keep_recent=5, dry_run=True, backups_dir=bdir)
            self.assertTrue(dry["ok"])
            self.assertEqual(dry["before_count"], 12)
            self.assertGreaterEqual(dry["pruned_count"], 3)
            self.assertNotIn("hajjbot-pre-round10-20261221-100000.sqlite3", dry["pruned_files"])
            self.assertNotIn("hajjbot-pre-r11-phase-b-20261223-120000.sqlite3", dry["pruned_files"])
            self.assertNotIn("hajjbot-step-20261222-180000.sqlite3", dry["pruned_files"])
            # dry_run gercek dosya silmemeli
            self.assertEqual(len(list(bdir.glob("*.sqlite3"))), 12)

            applied = fleet_intel.backup_smart_retention(keep_recent=5, dry_run=False, backups_dir=bdir)
            self.assertEqual(len(list(bdir.glob("*.sqlite3"))), applied["after_count"])
            self.assertTrue((bdir / "hajjbot-pre-round10-20261221-100000.sqlite3").exists())
            self.assertTrue((bdir / "hajjbot-pre-r11-phase-b-20261223-120000.sqlite3").exists())

    def test_06_usage_template_v6_validator_catches_real_ref_leak_and_passes_clean(self):
        # Canli sablon temiz gecmeli
        live = izleme.validate_usage_template_v6()
        self.assertTrue(live["ok"], f"live template failed: {live}")
        self.assertEqual(live["violations"], [])

        # Gercek [ref=e12] govde sizintisi yakalanmali
        old_root = config.ROOT
        try:
            with tempfile.TemporaryDirectory() as td:
                tp = Path(td) / "logs" / "opencode-usage-template.md"
                tp.parent.mkdir(parents=True, exist_ok=True)
                tp.write_text("*Ozet*\nToplam: 10M [ref=e42]\n---\nKurallar (v6): test\n", encoding="utf-8")
                config.ROOT = Path(td)
                bad = izleme.validate_usage_template_v6()
                self.assertFalse(bad["ok"])
                self.assertIn("contains_snapshot_ref", bad["violations"])
                self.assertIn("contains_hr_separator", bad["violations"])
        finally:
            config.ROOT = old_root

    def test_07_agent_bus_mojibake_sanitizer_and_utf8_karar(self):
        broken = "Karar: uygula Ã§Ã¼nkÃ¼ test geÃ§ti"
        fixed = agent_bus.sanitize_mojibake(broken)
        self.assertIn("çünkü", fixed)
        self.assertIn("geçti", fixed)
        self.assertNotIn("Ã§", fixed)
        fmt = agent_bus.format_message("KOORDINATOR", "ses_test_123456", broken, tag="KARAR")
        self.assertIn("çünkü", fmt["text"])
        self.assertNotIn("Ã§", fmt["text"])

    def test_08_web_ui_command_center_and_ps1_syntax_and_v223_endpoints(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 23, 0))
        self.assertEqual(str(config.CONFIG.get("version")), __version__)

        html = (config.ROOT / "src" / "hajjbot" / "static" / "index.html").read_text(encoding="utf-8")
        for must_ep in (
            'data-view="command_center"',
            "/api/coordinator/brief",
            "/api/coordinator/pre-resume",
            "/api/fleet/sla-scorecard",
            "/api/token-economy/savings-sim",
            "/api/channels/telemetry",
            "/api/join/funnel",
            "/api/validate/diagnose",
            "/api/research/scorecard",
            "/api/lists/audit",
            "/api/usage/forecast",
            "/api/hygiene/audit",
            "/api/phase-b/matrix",
            "/api/automations/migration-bundle",
            "/api/fleet/timeline",
        ):
            self.assertIn(must_ep, html, f"Web UI missing {must_ep}")

        # Yeni OS-kalici PowerShell betiklerinin AST sozdizimi dogrulamasi
        ps_scripts = [
            config.ROOT / "scripts" / "Start-WebPanel.ps1",
            config.ROOT / "scripts" / "install-webpanel-task.ps1",
            config.ROOT / "scripts" / "web-start.ps1",
        ]
        for sp in ps_scripts:
            self.assertTrue(sp.exists(), str(sp))
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('{sp}', [ref]$null, [ref]$e) | Out-Null; if ($e.Count -gt 0) {{ $e | ForEach-Object {{ $_.Message }}; exit 1 }}",
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            self.assertEqual(r.returncode, 0, f"PS1 syntax error in {sp}: {r.stdout} {r.stderr}")


if __name__ == "__main__":
    unittest.main()
