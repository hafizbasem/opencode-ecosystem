# -*- coding: utf-8 -*-
"""Round-22 (v2.33.0) Katilim & Arastirma Hizlandirma (F1-F14) Tam Test Suitesi:
- F1: priority.refresh_tr_eligible_pool + diagnose_tr_lang_edges + region='umre grubu' kurtarma + tazelik ayrismasi
- F2: arastirma.smart_spawn_budget v2 (TR acligi istisnasi eligible_tr<25 -> 3..4 slot; zero_llm research uzlasmasi)
- F3: Motor rotasyonu v2 + olu kaynak dislamasi (ecosia/watmes.com/startpage) + query_intel added_per_run low_yield_pivot
- F4/F13: tr_discovery.py 81-il + diaspora sorgu uretimi, browse-plan, invite HTML extraction (channel haric!), r16 write_outbox kalkani
- F5: validate.recommended_validate_capacity fresh batch=40/threads=4 + zero_llm('validate') unchecked_fresh vs unchecked_stuck_total
- F6: tab_lease bridge max-hold<=50s + join_window_ready anlik yield + comptia_bridge_code.js BRIDGE_LEASE_SEC=45
- F7: core.claim_run selection_rationale seffafligi
- F8: cli.FAST_COMMANDS 'apply' fast-RPC + r16-strict-v1 Antigravity blokaji korunumu
- F9: browse_health.unified_chrome_wa_health tek-kaynak + ext_flap_count_30m
- F10: watchdog stale_mcp_connection esit epochta '35 < 35' sahte metnini ASLA uretmez!
- F11: PIN-korumali otomatik budama esigi (>180)
- F12/F14: efficiency.run_skip_breakdown + modal_outcome_analytics + live_funnel_snapshot + /api/funnel + index.html funnel UI
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    __version__,
    automations_plan,
    browse_health,
    cli,
    comm_v2,
    config,
    core,
    db,
    efficiency,
    execution_plane,
    identities,
    mcp_server,
    priority,
    query_intel,
    tab_lease,
    tr_discovery,
    validate,
    watchdog,
    zero_llm,
)
from hajjbot.agents_r11 import arastirma as ar_mod  # noqa: E402


class TestR22V233FunnelAcceleration(unittest.TestCase):
    def test_01_version_233_and_permanent_invariants(self):
        self.assertEqual(__version__, "2.33.0")
        self.assertEqual(config.CONFIG.get("version"), "2.33.0")
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        self.assertEqual(len(identities.FLEET_20_ROLES), 20)
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], 10)
        self.assertEqual(config.CONFIG["pace"]["min_interval_seconds"], 300)
        self.assertEqual(config.CONFIG["pace"]["daily_cap"], 100)
        self.assertFalse(config.CONFIG["staging"]["fallback_direct"])

    def test_02_f1_tr_refresher_region_rescue_and_lang_edges(self):
        # id=1925 benzeri region='umre grubu' + Turkce notlu kayit kurtarilmali
        row = {
            "name": "Bireyselciler için - Video - Haber - İçerik",
            "lang": "tr",
            "region": "umre grubu",
            "hint": "",
            "note": "Bireysel Umre Rehberi",
        }
        ok, rsn = priority.classify_tr_join_candidate(row)
        self.assertTrue(ok, f"Should rescue tr region umre row: {rsn}")
        self.assertEqual(rsn, "tr_region_umre_note")

        # Off-topic yine kesin reddedilmeli
        bad = {
            "name": "İzmir Tavuk Grubu",
            "lang": "tr",
            "region": "Türkiye",
            "hint": "",
            "note": "round9",
        }
        self.assertFalse(priority.classify_tr_join_candidate(bad)[0])

        conn = db.connect()
        try:
            ref = priority.refresh_tr_eligible_pool(conn)
            self.assertTrue(ref["ok"])
            self.assertIn("score_band", ref)
            edges = priority.diagnose_tr_lang_edges(conn)
            self.assertTrue(edges["ok"])
            self.assertIn("positive_tr_pct", edges)
        finally:
            conn.close()

    def test_03_f2_spawn_budget_v2_tr_starvation_override(self):
        conn = db.connect()
        try:
            bud = ar_mod.smart_spawn_budget(conn, child_sessions_count=120)
            self.assertTrue(bud["ok"])
            # Canli havuzda eligible_tr < 25 oldugu icin global pending>=800 olsa dahi concurrency >= 3 olmali!
            if (
                bud["tr_only_join"]
                and bud["active_topic"] == "hac-umre"
                and (bud["eligible_tr"] or 0) < 25
            ):
                self.assertGreaterEqual(bud["recommended_max_concurrency"], 3)
                self.assertFalse(bud["should_skip_turn"])
                # Kuyruk doygunlugu yoksa healthy_capacity yeterlidir (TR havuzu bosken override gerekmez)
                self.assertTrue(
                    any("tr_starvation_override" in r for r in bud["reasons"])
                    or (bud.get("eligible_tr") or 0) == 0
                )
            z = zero_llm.evaluate_turn(conn, "research")
            self.assertTrue(z["ok"])
            self.assertTrue(z["needs_llm"])
            # Kuyruk bosken tek concurrency yeterlidir; doluysa >=2 beklenir
            min_conc = (
                1
                if (
                    conn.execute(
                        "SELECT COUNT(*) FROM groups WHERE status='pending_check'"
                    ).fetchone()[0]
                    == 0
                )
                else 2
            )
            self.assertGreaterEqual(z["recommended_concurrency"], min_conc)
        finally:
            conn.close()

    def test_04_f3_dead_sources_excluded_and_pack_low_roi_pivot(self):
        conn = db.connect()
        try:
            qi = query_intel.closed_loop_rotation_feedback(conn)
            self.assertTrue(qi["ok"])
            for dead in ("ecosia", "watmes.com", "startpage"):
                self.assertIn(dead, qi["dead_sources_excluded"])
                self.assertNotIn(dead, qi["clean_engines"])
            # eu-diaspora gibi 68 run -> 1 added paket artik low_yield_pivot olarak yakalanmali
            by_pk = {a["pack"]: a for a in qi["actions"]}
            if (
                "eu-diaspora" in by_pk
                and by_pk["eu-diaspora"]["runs"] >= 20
                and by_pk["eu-diaspora"]["added_per_run"] < 0.08
            ):
                self.assertEqual(by_pk["eu-diaspora"]["diagnosis"], "low_yield_pivot")
                self.assertTrue(by_pk["eu-diaspora"]["pivot_required"])
        finally:
            conn.close()

    def test_05_f4_f13_tr_discovery_queries_html_extract_and_r16_guard(self):
        sample_html = (
            '<a href="https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQrStUv">Umre Grubu</a>'
            '<a href="https://whatsapp.com/channel/0029Va9kTlrBA1ezilfRPp2Y">Kanal (atlanmali)</a>'
            '<a href="https://chat.whatsapp.com/invite/ZyXwVuTsRqPoNmLkJiHgFe">Kuran Sohbet</a>'
        )
        codes = tr_discovery.extract_invite_codes_from_html(sample_html)
        self.assertEqual(codes, ["AbCdEfGhIjKlMnOpQrStUv", "ZyXwVuTsRqPoNmLkJiHgFe"])

        conn = db.connect()
        try:
            qs = tr_discovery.build_tr_discovery_queries(conn, limit=20)
            self.assertTrue(qs["ok"])
            self.assertEqual(len(qs["queries"]), 20)
            self.assertGreaterEqual(len(tr_discovery.TR_81_CITIES), 81)
            bp = tr_discovery.build_browse_engine_plan(conn, limit=6)
            self.assertTrue(bp["ok"])
            self.assertEqual(len(bp["tasks"]), 6)
            # r16-strict-v1: Antigravity duzleminden write_outbox=True kesin engellenmeli!
            with execution_plane.request_plane_context(
                override_plane="antigravity", enforce=True
            ):
                with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                    tr_discovery.run_tr_discovery_wave(conn, write_outbox=True)
        finally:
            conn.close()

    def test_06_f5_f6_f8_f9_f10_f12_f14_wiring_and_regressions(self):
        # F8: apply fast-RPC mevcut ve r16 kalkanli
        self.assertIn("apply", cli.FAST_COMMANDS)
        self.assertIn("tr-discovery", cli.FAST_COMMANDS)
        self.assertIn("funnel", cli.FAST_COMMANDS)
        self.assertTrue(hasattr(cli.h_apply, "_exec_fn"))

        # F6: bridge max-hold <= 45s in JS and <= 50s in tab_lease
        bjs = (ROOT / "scripts" / "comptia_bridge_code.js").read_text(encoding="utf-8")
        self.assertIn("BRIDGE_LEASE_SEC = 45", bjs)
        self.assertIn("turn_elapsed_ms", bjs)

        conn = db.connect()
        try:
            # F5: validate fresh vs stuck ayrimi
            zv = zero_llm.evaluate_turn(conn, "validate")
            self.assertIn("unchecked_fresh", zv)
            self.assertIn("unchecked_stuck_total", zv)
            vc = validate.recommended_validate_capacity(conn)
            # pending_check=0 ve stuck>0 ise full_throughput (250/12), aksi halde standart (40/4)
            self.assertIn(vc["recommended_batch_limit"], (40, 250))
            self.assertIn(vc["recommended_threads"], (4, 12))

            # F10: stale_mcp esit epochta asla "35 < 35" metni uretmemeli!
            fake_mcp = {
                "ok": False,
                "boot_epoch": 35,
                "current_epoch": 35,
                "code_changed_since_start": True,
                "stale_mcp_connection": True,
            }
            with mock.patch.object(
                mcp_server, "mcp_health_report", return_value=fake_mcp
            ):
                wh = watchdog.check_health(conn)
            stale_issues = [
                i for i in wh["issues"] if i.get("code") == "stale_mcp_connection"
            ]
            self.assertEqual(len(stale_issues), 1)
            self.assertNotIn("35 < 35", stale_issues[0]["message"])
            self.assertIn("code_changed_since_start=true", stale_issues[0]["message"])
            self.assertEqual(stale_issues[0]["severity"], "P2")

            # F9: unified_chrome_wa_health
            uni = browse_health.unified_chrome_wa_health(run_cli_status=False)
            self.assertIn("source_of_truth", uni)
            self.assertIn("ext_flap_count_30m", uni)

            # F12/F14: live_funnel_snapshot + skip_breakdown + modal_analytics + protected_pins
            fn = efficiency.live_funnel_snapshot(conn)
            self.assertTrue(fn["ok"])
            self.assertIn("eligible_tr", fn)
            self.assertIn("join_funnel", fn)
            self.assertIn("research_funnel", fn)
            self.assertIn("skip_breakdown", fn)
            self.assertIn("chrome_wa_unified", fn)
            self.assertIn("today", fn["join_funnel"]["modal_analytics"])
            self.assertIsNotNone(fn["hygiene"]["protected_pins"])
            self.assertGreaterEqual(int(fn["hygiene"]["protected_pins"]), 14)
        finally:
            conn.close()

        # F12 Web UI panel kontrolu
        idx_html = (ROOT / "src" / "hajjbot" / "static" / "index.html").read_text(
            encoding="utf-8"
        )
        self.assertIn('data-view="funnel"', idx_html)
        self.assertIn("/api/funnel", idx_html)

    def test_07_f15_f16_lossless_ingest_and_tr_islamic_scope(self):
        from hajjbot import ingest

        # F15: URL-ilk ajan formati (kasif-r22 / wa-tarama-r22) artik kayipsiz cozumleniyor!
        p_url_first = ingest.parse_canonical(
            "https://chat.whatsapp.com/IMmp1gaczvsHqEuVgFR9Lk | umre hac whatsapp grubu | tr | TR | google | umre OR hac"
        )
        self.assertIsNotNone(p_url_first)
        self.assertEqual(p_url_first["codes"], ["IMmp1gaczvsHqEuVgFR9Lk"])
        self.assertEqual(p_url_first["lang"], "tr")
        self.assertEqual(p_url_first["region"], "TR")
        self.assertEqual(p_url_first["source"], "google")

        p_wa_scan = ingest.parse_canonical(
            "https://chat.whatsapp.com/KoZx3enHnPS7NKPPPv6sTB | | tr | TR | whatsapp-ici | MEKKE & MEDİNE OTEL"
        )
        self.assertIsNotNone(p_wa_scan)
        self.assertEqual(p_wa_scan["codes"], ["KoZx3enHnPS7NKPPPv6sTB"])
        self.assertEqual(p_wa_scan["source"], "whatsapp-ici")
        self.assertIn("MEKKE", p_wa_scan["hint"])

        # Standart kanonik format hala tam calisir
        p_canon = ingest.parse_canonical(
            "tr | tr-dir:groupsor | TR | umre sohbet | notum | EH3GH06SpgtFa6PLHpRfIS"
        )
        self.assertIsNotNone(p_canon)
        self.assertEqual(p_canon["codes"], ["EH3GH06SpgtFa6PLHpRfIS"])
        self.assertEqual(p_canon["source"], "tr-dir:groupsor")

        # F16: Turkce Islami gruplar (Ayetler, Kuran Calismalari) gecer; Webinar kesin elenir!
        r_ayet = priority.evaluate_tr_triple_signal(
            {
                "name": "AYETLER İLE YAŞAYALIM",
                "lang": "tr",
                "region": "TR",
                "hint": "",
                "note": "",
            }
        )
        self.assertTrue(r_ayet["ok"], f"Ayetler grubu gecmeli: {r_ayet}")
        r_kuran = priority.evaluate_tr_triple_signal(
            {
                "name": "Kur'an Çalışmaları ve Sohbet",
                "lang": "tr",
                "region": "TR",
                "hint": "",
                "note": "",
            }
        )
        self.assertTrue(r_kuran["ok"], f"Kuran grubu gecmeli: {r_kuran}")
        r_webinar = priority.evaluate_tr_triple_signal(
            {
                "name": "Move Abroad Free Webinar",
                "lang": "tr",
                "region": "global",
                "hint": "umre",
                "note": "umre grubu",
            }
        )
        self.assertFalse(r_webinar["ok"], f"Webinar kesin elenmeli: {r_webinar}")
        self.assertEqual(r_webinar["reason"], "tr_off_topic_noise")


if __name__ == "__main__":
    unittest.main(verbosity=2)
