# -*- coding: utf-8 -*-
"""Round-20 (v2.31.0) Ileri Seviye 12x6 + 6 Canli Izleme Ozelligi + 10 Ek Ciddi Is Test Suitesi:
- D1 / X1: In-process Python IUIAutomation (comtypes) verify_opencode_fast & inspect_opencode_surfaces
- D2: Zero-subprocess chrome_wa_attachment_audit + chrome_health_score + classify_chrome_windows
- D3-D6: wa_fast_ops.js v2 & research_google.js v3 & 12/12 Node.js harness + group_inventory_fast / join_eta_forecast / fuzzy_group_search
- D4 / X7: 8-kanal channels_health_matrix + opencode coalesce + preflight_channel_icons
- D7-D9 / X6: SQLite FTS5 + bm25() yerel bilgi indeksi, expand_search_queries, domain itibar, dedupe/mutate, 4-konu plan, parallel preview
- D10 / X2: Zero-copy CreateDIBSection capture_screen_v2 + StretchBlt 9x8 dHash skip + PrintWindow(PW_RENDERFULLCONTENT) + before_after_diff
- D11 / X8: PID-cached list_windows, 4-yon scroll_smooth (background WM_MOUSEWHEEL/HWHEEL), snap_window, workspace save/restore, audit_ergonomics
- D12 / M1..M6 / X3 / X9 / X10: live_telemetry (p50/p95/p99 + Z-score anomali), live_visual_watch, diagnose_live_bottlenecks, opencode_app_control_panel, build_r20_sse_frame, opencode_client.list_automations_fast, r20_4x_suite, CLI/MCP/Web wiring.
"""

import json
import subprocess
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
    cli,
    comm_v2,
    comptia,
    config,
    core,
    db,
    execution_plane,
    fast_uia,
    fast_win32,
    identities,
    live_telemetry,
    mcp_server,
    opencode_client,
    priority,
    r20_4x_suite,
    search_accelerator,
)


class TestR20V231Advanced4x(unittest.TestCase):
    def test_01_version_231_and_all_invariants(self):
        v_tuple = tuple(int(x) for x in __version__.split(".")[:3])
        self.assertGreaterEqual(v_tuple, (2, 31, 0))
        self.assertEqual(config.CONFIG.get("version"), __version__)
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        self.assertEqual(len(identities.FLEET_20_ROLES), 20)
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], 10)
        self.assertEqual(config.CONFIG["pace"]["min_interval_seconds"], 300)
        self.assertEqual(config.CONFIG["pace"]["daily_cap"], 100)
        self.assertFalse(config.CONFIG["staging"]["fallback_direct"])

    def test_02_fast_uia_inprocess_comtypes_verify_and_inspect(self):
        if not fast_win32.IS_WINDOWS:
            self.skipTest("Windows only")
        ver = fast_uia.verify_opencode_fast(include_header=True)
        self.assertTrue(ver["ok"], str(ver))
        self.assertEqual(ver["via"], "comtypes_uia_inprocess")
        self.assertTrue(ver["has_composer"])
        self.assertLess(ver["elapsed_ms"], 800.0)
        ins = fast_uia.inspect_opencode_surfaces(max_nodes=30)
        self.assertTrue(ins["ok"])
        self.assertGreaterEqual(len(ins["nav_surfaces"]), 3)

    def test_03_fast_win32_v2_dib_stretchblt_printwindow_diff(self):
        if not fast_win32.IS_WINDOWS:
            self.skipTest("Windows only")
        with tempfile.TemporaryDirectory() as td:
            p_jpg = Path(td) / "v2.jpg"
            r1 = fast_win32.capture_screen_v2(p_jpg, fmt="jpeg", region=(0, 0, 320, 200), quality=80)
            self.assertTrue(r1["ok"])
            self.assertTrue(p_jpg.exists())
            self.assertEqual(len(r1["dhash"]), 16)

            r2 = fast_win32.capture_screen_v2(
                p_jpg, fmt="jpeg", region=(0, 0, 320, 200), skip_if_unchanged=True, prev_dhash=r1["dhash"]
            )
            self.assertTrue(r2["ok"])
            self.assertEqual(len(r2["dhash"]), 16)

            pw = fast_win32.capture_window_printwindow("opencode", out_path=Path(td) / "pw.jpg", fmt="jpeg")
            self.assertTrue(pw["ok"])
            self.assertEqual(pw["via"], "printwindow_renderfullcontent")
            self.assertGreater(pw["bytes"], 1000)

        from PIL import Image

        a = Image.new("RGB", (160, 90), (20, 20, 20))
        b = Image.new("RGB", (160, 90), (20, 20, 20))
        for x in range(10, 50):
            for y in range(10, 40):
                b.putpixel((x, y), (240, 240, 240))
        df = fast_win32.capture_before_after_diff(a, b)
        self.assertTrue(df["ok"])
        self.assertGreater(df["changed_pct"], 5.0)
        self.assertIsNotNone(df["bbox"])

    def test_04_windows_ergonomics_workspace_snap_and_bg_scroll(self):
        if not fast_win32.IS_WINDOWS:
            self.skipTest("Windows only")
        ergo = fast_win32.audit_ergonomics()
        self.assertTrue(ergo["ok"])
        self.assertGreaterEqual(ergo["score"], 0)
        self.assertLessEqual(ergo["score"], 100)

        ch = fast_win32.classify_chrome_windows()
        self.assertTrue(ch["ok"])

        # Isolated workspace snapshot file
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "ws.json"
            with mock.patch.object(fast_win32, "_workspace_snap_path", return_value=sp):
                sv = fast_win32.save_workspace_layout("unit_test")
                self.assertTrue(sv["ok"])
                self.assertGreaterEqual(sv["saved_windows"], 1)
                self.assertTrue(sp.exists())

        sc = fast_win32.scroll_smooth("opencode", direction="down", ticks=2, steps=2, background=True)
        self.assertTrue(sc["ok"])
        self.assertTrue(sc["background"])

    def test_05_search_accelerator_v2_fts5_bm25_expand_reputation_plan(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            ftsp = Path(td) / "fts.sqlite3"
            repp = Path(td) / "rep.json"
            with mock.patch.object(search_accelerator, "_fts_db_path", return_value=ftsp), mock.patch.object(
                search_accelerator, "_domain_rep_file", return_value=repp
            ):
                ix = search_accelerator.fts_index_results(
                    [
                        {"url": "https://chat.whatsapp.com/HacTest11111111111111", "title": "Türkiye Diyanet Umre Kafilesi 2027", "snippet": "Mekke Medine bireysel umre yardımlaşma"},
                        {"url": "https://zoom.us/webinar/spam", "title": "Free Crypto Webinar", "snippet": "Join our webinar now"},
                    ],
                    query="umre 2027",
                    engine="exa",
                    topic="hac-umre",
                )
                self.assertTrue(ix["ok"])
                self.assertEqual(ix["indexed"], 2)

                res = search_accelerator.fts_search("umre mekke", limit=5, topic="hac-umre")
                self.assertTrue(res["ok"])
                self.assertGreaterEqual(res["count"], 1)
                self.assertIn("bm25", res["items"][0])

                sp_rep = search_accelerator.score_domain_reputation("https://zoom.us/webinar/123")
                self.assertLessEqual(sp_rep["score"], 20)
                search_accelerator.record_domain_yield("https://example.org/groups", new_count=8, dupe_count=1)
                gd_rep = search_accelerator.score_domain_reputation("https://example.org/groups")
                self.assertGreaterEqual(gd_rep["score"], 75)

        exp = search_accelerator.expand_search_queries("turkiye hac umre whatsapp", topic="hac-umre", max_variants=6)
        self.assertGreaterEqual(len(exp), 4)
        dd = search_accelerator.dedupe_agent_queries(["hac umre 2027", "2027 umre hac", "emlak istanbul"])
        self.assertEqual(dd["unique_count"], 2)
        self.assertEqual(dd["removed_dupes"], 1)
        mut = search_accelerator.mutate_high_dupe_query("hac umre whatsapp", dupe_rate_pct=90.0)
        self.assertTrue(mut["mutated"])
        self.assertGreaterEqual(len(mut["queries"]), 4)
        plan = search_accelerator.build_topic_search_plan(topic="all", per_topic=2)
        self.assertEqual(len(plan["topics"]), 4)

    def test_06_live_telemetry_m1_to_m6_percentiles_zscore_diagnose_sse(self):
        # M1: Z-score anomaly detection on synthetic series
        for _ in range(25):
            live_telemetry.record_latency("agent", 10.0, op="steady", ok=True)
        anom = live_telemetry.record_latency("agent", 500.0, op="spike", ok=True)
        self.assertTrue(anom["anomaly"])
        self.assertGreater(abs(anom["z_score"]), 3.0)
        snap = live_telemetry.telemetry_snapshot()
        self.assertTrue(snap["ok"])
        self.assertGreaterEqual(snap["anomalies_count"], 1)
        self.assertGreaterEqual(snap["categories"]["agent"]["p99_ms"], 100.0)

        conn = db.connect()
        try:
            # M5: Auto-diagnosis
            dg = live_telemetry.diagnose_live_bottlenecks(conn)
            self.assertTrue(dg["ok"])
            self.assertIsInstance(dg["findings"], list)
            # M6: Unified OpenCode app control panel
            ap = live_telemetry.opencode_app_control_panel(conn, include_uia=False)
            self.assertTrue(ap["ok"])
            self.assertEqual(ap["fleet"]["sessions_total"], 20)
            self.assertGreaterEqual(ap["fleet"]["automations_total"], 15)
            # M4: SSE frame builder
            fr = live_telemetry.build_r20_sse_frame(conn)
            self.assertTrue(fr["ok"])
            self.assertEqual(fr["fleet"]["sessions_live"], 20)
        finally:
            conn.close()

    def test_07_opencode_fast_automations_and_data_version_batch(self):
        af = opencode_client.list_automations_fast()
        self.assertTrue(af["ok"])
        self.assertGreaterEqual(af["count"], 15)
        self.assertGreaterEqual(af["code_mode_count"], 10)
        af2 = opencode_client.list_automations_fast()
        self.assertTrue(af2.get("cached"))

    def test_08_groups_inventory_eta_fuzzy_and_channels_matrix(self):
        conn = db.connect()
        try:
            inv = priority.group_inventory_fast(conn)
            self.assertTrue(inv["ok"])
            self.assertGreaterEqual(inv["total"], 100)
            eta = priority.join_eta_forecast(conn)
            self.assertTrue(eta["ok"])
            self.assertEqual(eta["min_interval_seconds"], 300)
            self.assertEqual(eta["daily_cap"], 100)
            fz = priority.fuzzy_group_search(conn, "umre", limit=10)
            self.assertTrue(fz["ok"])
            self.assertGreaterEqual(fz["count"], 1)
        finally:
            conn.close()
        cm = comptia.channels_health_matrix()
        self.assertTrue(cm["ok"])
        self.assertEqual(cm["channels_count"], 8)
        self.assertEqual(cm["delivery_priority_order"][0], "alerts")
        ic = comptia.preflight_channel_icons()
        self.assertEqual(ic["total"], 8)

    def test_09_wa_fast_ops_v2_research_v3_and_12_node_harness(self):
        hr = subprocess.run(["node", str(ROOT / "browser" / "wa_flow_harness.js")], capture_output=True, text=True, timeout=15)
        self.assertEqual(hr.returncode, 0, hr.stderr)
        hd = json.loads(hr.stdout)
        self.assertTrue(hd["ok"])
        self.assertGreaterEqual(hd["passed"], 12)

        rg = ROOT / "browser" / "research_google.js"
        rg_txt = rg.read_text(encoding="utf-8")
        for sym in ("waitReadySmart", "buildEngineUrl", "ENGINE_ORDER", "finally"):
            self.assertIn(sym, rg_txt)
        r_rg = subprocess.run(
            ["node", "-e", f"const fs=require('fs'); new Function('return async function(){{' + fs.readFileSync({json.dumps(str(rg))}, 'utf8') + '}}');"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(r_rg.returncode, 0, r_rg.stderr)

    def test_10_cli_mcp_and_r20_benchmark_wiring(self):
        for cmd in ("fast-uia", "r20-bench", "live-ops"):
            self.assertIn(cmd, cli.FAST_COMMANDS)
        fleet_tool = next(t for t in mcp_server.MCP_TOOLS if t["name"] == "hajjbot_fleet")
        actions = set(fleet_tool["inputSchema"]["properties"]["action"]["enum"])
        for act in (
            "fast_uia",
            "uia_inspect",
            "uia_open_surface",
            "fast_win_ergonomics",
            "fast_win_snap",
            "fast_win_scroll_smooth",
            "live_telemetry",
            "live_diagnose",
            "live_visual_watch",
            "live_app_panel",
            "search_accel_fts",
            "search_accel_expand",
            "search_accel_topic_plan",
            "channels_health_matrix",
            "group_inventory_fast",
            "join_eta_forecast",
            "fuzzy_group_search",
            "r20_benchmarks",
            "r20_realwork",
        ):
            self.assertIn(act, actions)
        b = r20_4x_suite.load_r20_benchmarks()
        self.assertTrue(b.get("ok"))
        self.assertGreaterEqual(b.get("met_4x_count", 0), 9)


if __name__ == "__main__":
    unittest.main()
