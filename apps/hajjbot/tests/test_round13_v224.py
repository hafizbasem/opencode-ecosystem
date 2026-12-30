"""Round-13 (v2.24.0) birim ve entegrasyon testleri:
- R13-D1: data_quality normalizasyon (kaymis alan adi, bilesik dil, ?) + audit/heal + ingest onleme
- R13-F1: Gercek-zamanli SSE (/api/stream?once=1)
- R13-F2: 8-asamali uctan-uca filo kuru-kosu simulatoru
- R13-F3: 4-eksenli ongorucu anomali, kuyruk yaslanma & OLS regresyon motoru
- R13-UI: 4 yeni Web Panel Studyosu (Komuta, Bus, Konular/Kampanya, Doctor/Kalite/Ongoru) + Ctrl+K + SSE
- R13-OPS: C:\\COMPUTERUSEAGENT\\scripts\\stack-health.ps1 AST & v2.24.0 sozlesmesi
"""

import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from hajjbot import (
    __version__,
    anomaly_predictor,
    config,
    data_quality,
    db,
    fleet_simulator,
    ingest,
)


class Round13V224Tests(unittest.TestCase):
    def test_01_data_quality_normalize_shifted_domains_and_composites(self):
        # Kaymis alan adi + TR grup adi (region='id' yanlis bile olsa TR adi one gecmeli!)
        cl, cr, cs, rsn = data_quality.normalize_lang_and_region(
            "facebook",
            "id",
            name="TÜRKİYE LASTİKÇİ ESNAFI WHATSAP GRUBU",
            source="ecosia",
        )
        self.assertEqual(cl, "tr")
        self.assertEqual(cr, "")
        self.assertTrue(rsn.startswith("shifted_domain"))

        # Kaymis alan adi + gercek ISO region
        cl2, cr2, cs2, rsn2 = data_quality.normalize_lang_and_region(
            "www.youtube.com",
            "en",
            name="Modern Tours & Travels",
            source="youtube-html",
        )
        self.assertEqual(cl2, "en")
        self.assertEqual(cr2, "")
        self.assertTrue(rsn2.startswith("shifted_domain"))

        # Kaymis alan adi + Arapca ad
        cl3, cr3, _, _ = data_quality.normalize_lang_and_region(
            "areestravel.com", "ar", name="أريس للسفر والسياحة", source="ecosia"
        )
        self.assertEqual(cl3, "ar")

        # Bilesik dil & multi & ?
        self.assertEqual(
            data_quality.normalize_lang_and_region("en-ur-hi", "IN", "Haj Guide")[0],
            "en",
        )
        self.assertEqual(
            data_quality.normalize_lang_and_region("multi", "global", "General Group")[
                0
            ],
            "mul",
        )
        self.assertEqual(
            data_quality.normalize_lang_and_region("?", "?", "(link sıfırlanmış)")[0],
            "mul",
        )

    def test_02_ingest_parse_canonical_prevents_domain_in_lang_forever(self):
        line = "www.youtube.com|youtube-html|id|Umroh Travel 2027|test note|AbCdEfGhIjKlMnOpQrStUv"
        p = ingest.parse_canonical(line)
        self.assertIsNotNone(p)
        self.assertEqual(p["lang"], "id")
        self.assertEqual(p["region"], "")
        self.assertEqual(p["codes"], ["AbCdEfGhIjKlMnOpQrStUv"])

    def test_03_data_quality_heal_on_isolated_temp_db(self):
        with tempfile.TemporaryDirectory() as td:
            dbp = Path(td) / "dq.sqlite3"
            conn = sqlite3.connect(str(dbp))
            conn.row_factory = sqlite3.Row
            conn.execute(
                "CREATE TABLE groups (id INTEGER PRIMARY KEY, code TEXT, name TEXT, lang TEXT, region TEXT, source TEXT, status TEXT, topic TEXT, activity_score REAL, updated_at TEXT)"
            )
            conn.execute(
                "INSERT INTO groups VALUES (1, 'AAAAAAAAAAAAAAAAAAAAAA', 'Umre Kafile 2027', 'diyanet.no', 'tr', 'ecosia', 'pending_check', 'hac-umre', 0.5, '')"
            )
            conn.execute(
                "INSERT INTO groups VALUES (2, 'BBBBBBBBBBBBBBBBBBBBBB', 'Good Group', 'tr', 'TR', 'web', 'pending_check', 'hac-umre', 0.8, '')"
            )
            conn.commit()
            try:
                dry = data_quality.heal_data_quality(conn, apply=False)
                self.assertEqual(dry["rows_to_heal"], 1)
                self.assertEqual(dry["rows_healed"], 0)
                applied = data_quality.heal_data_quality(conn, apply=True)
                self.assertEqual(applied["rows_healed"], 1)
                self.assertEqual(applied["after_invalid_langs"], 0)
                self.assertEqual(applied["after_score"], 100.0)
                self.assertTrue(applied["composite_index_ensured"])
                row1 = conn.execute(
                    "SELECT lang, region FROM groups WHERE id=1"
                ).fetchone()
                self.assertEqual(row1["lang"], "tr")
                self.assertEqual(row1["region"], "")
            finally:
                conn.close()

    def test_04_live_db_data_quality_is_100_clean(self):
        conn = db.connect()
        try:
            aud = data_quality.audit_data_quality(conn)
            self.assertEqual(
                aud["invalid_lang_rows"],
                0,
                f"Remaining invalid langs: {aud.get('sample_issues')}",
            )
            self.assertEqual(aud["quality_score"], 100.0)
            self.assertGreaterEqual(aud["sqlite"]["indexes_count"], 14)
        finally:
            conn.close()

    def test_05_e2e_8_stage_fleet_simulator_passes_readonly(self):
        from unittest import mock
        from hajjbot import comptia

        # Canli Chrome WA sekmesi gecici olarak Agents grubundan ayrildiginda biriken outbox yasi
        # birim testini flake etmesin diye yalniz outbox_sla zamani deterministik sabitlenir (diger 7 asama + 17/18 doctor canli okunur).
        clean_sla = {
            "outbox_total": 0,
            "inbox_unanswered": 0,
            "inbox_oldest_minutes": 0.0,
            "by_channel": {},
            "max_outbox_minutes": 0.0,
            "paused_deferred": False,
            "command_sla_breach": False,
            "alerts_sla_breach": False,
            "celebrations_sla_breach": False,
            "status_sla_breach": False,
            "outbox_stalled": False,
            "critical_breach": False,
            "warn_channels": [],
            "critical_channels": [],
            "deferred_while_paused_channels": [],
        }
        conn = db.connect()
        try:
            real_read_text = Path.read_text

            def _isolated_read_text(self_p, *a, **kw):
                if self_p.name == "alarms-active.json":
                    return "[]"
                return real_read_text(self_p, *a, **kw)

            with (
                mock.patch.object(comptia, "outbox_sla_stats", return_value=clean_sla),
                mock.patch.object(Path, "read_text", _isolated_read_text),
            ):
                sim = fleet_simulator.run_e2e_fleet_simulation(
                    conn, include_restore_drill=False
                )
            self.assertEqual(sim["mode"], "readonly_e2e_dry_run_zero_wa_touch")
            self.assertEqual(sim["stages_total"], 8)
            self.assertEqual(sim["stages_passed"], 8, f"Failed stages: {sim['stages']}")
            self.assertEqual(sim["readiness_score"], 100.0)
            z = sim["stages"]["3_zero_llm_12_role_matrix"]
            self.assertEqual(z["roles_checked"], 12)
            self.assertGreater(z["tokens_saved_per_cycle_est"], 1_000_000)
        finally:
            conn.close()

    def test_06_anomaly_predictor_4_axes_and_ols_slope(self):
        self.assertGreater(anomaly_predictor._linear_slope([10, 12, 14, 16]), 1.9)
        self.assertLess(anomaly_predictor._linear_slope([100, 95, 90, 85]), -4.9)
        self.assertEqual(anomaly_predictor._linear_slope([50, 50]), 0.0)

        conn = db.connect()
        try:
            pred = anomaly_predictor.predict_fleet_anomalies(conn)
            self.assertTrue(pred["ok"])
            self.assertIn(pred["risk_level"], ("low", "medium", "high"))
            self.assertGreaterEqual(pred["queue"]["total_pending"], 0)
            self.assertGreater(pred["disk"]["total_tracked_mb"], 0)
            self.assertIn("quota_life_extension_multiplier", pred["token_runway"])
        finally:
            conn.close()

    def test_07_web_ui_4_studios_sse_and_command_palette(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 24, 0))
        self.assertEqual(str(config.CONFIG.get("version")), __version__)

        html = (config.ROOT / "src" / "hajjbot" / "static" / "index.html").read_text(
            encoding="utf-8"
        )
        for needle in (
            'data-view="command_center"',
            'data-view="bus"',
            'data-view="topics"',
            'data-view="doctor"',
            'id="ssePill"',
            'new EventSource("/api/stream")',
            "openCommandPalette",
            "/api/campaign/plan",
            "/api/ops/restore-drill",
            "/api/bus/post",
            "/api/data-quality",
            "/api/fleet/simulate",
            "/api/fleet/predict",
        ):
            self.assertIn(needle, html, f"Web UI missing {needle}")

    def test_08_stack_health_ps1_ast_syntax(self):
        sp = Path(r"C:\COMPUTERUSEAGENT\scripts\stack-health.ps1")
        self.assertTrue(sp.exists(), str(sp))
        cmd = [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('{sp}', [ref]$null, [ref]$e) | Out-Null; if ($e.Count -gt 0) {{ $e | ForEach-Object {{ $_.Message }}; exit 1 }}",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, f"PS1 syntax error: {r.stdout} {r.stderr}")


if __name__ == "__main__":
    unittest.main()
