# -*- coding: utf-8 -*-
"""Round-19 (v2.30.0) 4x Hiz & Kalite Motorlari Birim Test Suitesi:
- Pure-ctypes Win32 pencere kontrolu, Chrome WA minimize/hide kilidi, 4-yonlu kaydirma & BitBlt WebP/PNG + 64-bit dHash
- Birlesik cok-motorlu arama hizlandiricisi (L1/L2 kanonik onbellek, URL/Jaccard dedupe, 429 backoff, SQLite invite on-eleme)
- SQLite 64MB mmap + PRAGMA data_version zero-staleness cache invalidation
- Tek-baglanti 20-oturum opencode.db batch okuyucu + API okuma onbellegi yazma gecersizlestirme
- Browse health onbellek doldurma + chrome_wa_attachment_audit 4 teshis yolu
- wa_fast_ops.js, research_google.js v2, window-manager.ps1 (status/scroll), opencode-ui-driver.ps1 (CacheRequest)
- CLI/MCP/Web/r19_4x_benchmark baglantilari ve tum kalici degismezler.
"""

import json
import sqlite3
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
    browse_health,
    cli,
    comm_v2,
    config,
    core,
    db,
    execution_plane,
    fast_win32,
    identities,
    mcp_server,
    opencode_client,
    r19_4x_benchmark,
    search_accelerator,
)


class TestR19V2304xEngines(unittest.TestCase):
    def test_01_version_230_and_all_invariants(self):
        ver_t = tuple(int(x) for x in __version__.split(".")[:3])
        cfg_t = tuple(int(x) for x in str(config.CONFIG.get("version") or "0.0.0").split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 30, 0))
        self.assertGreaterEqual(cfg_t, (2, 30, 0))
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        self.assertEqual(len(identities.FLEET_20_ROLES), 20)
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], 10)
        self.assertEqual(config.CONFIG.get("pace", {}).get("min_interval_seconds"), 300)
        self.assertEqual(config.CONFIG.get("pace", {}).get("daily_cap"), 100)
        self.assertFalse(config.CONFIG.get("staging", {}).get("fallback_direct", True))

    def test_02_fast_win32_windows_and_wa_minimize_guard(self):
        if not fast_win32.IS_WINDOWS:
            self.skipTest("Windows only")
        st = fast_win32.window_control("opencode", "status")
        self.assertTrue(st["ok"])
        self.assertGreaterEqual(st["count"], 1)
        self.assertLess(st["elapsed_ms"], 250.0)

        fake_wa = {
            "hwnd": 999999,
            "pid": 1234,
            "process": "chrome",
            "title": "(10) WhatsApp - Google Chrome",
            "left": 1000,
            "top": 0,
            "width": 920,
            "height": 1030,
            "iconic": False,
            "maximized": False,
            "foreground": False,
        }
        with mock.patch.object(fast_win32, "find_app_window", return_value=fake_wa):
            r_min = fast_win32.window_control("chrome-wa", "minimize")
            self.assertFalse(r_min["ok"])
            self.assertTrue(r_min.get("blocked"))
            r_hide = fast_win32.window_control("chrome-wa", "hide")
            self.assertFalse(r_hide["ok"])
            self.assertTrue(r_hide.get("blocked"))

    def test_03_fast_win32_bitblt_webp_png_and_dhash_skip(self):
        if not fast_win32.IS_WINDOWS:
            self.skipTest("Windows only")
        with tempfile.TemporaryDirectory() as td:
            p_webp = Path(td) / "shot.webp"
            r1 = fast_win32.capture_screen_fast(p_webp, fmt="webp", region=(0, 0, 320, 200), quality=80)
            self.assertTrue(r1["ok"])
            self.assertFalse(r1["skipped_unchanged"])
            self.assertTrue(p_webp.exists())
            self.assertEqual(len(r1["dhash"]), 16)
            self.assertGreater(r1["bytes"], 100)

            r2 = fast_win32.capture_screen_fast(
                p_webp, fmt="webp", region=(0, 0, 320, 200), skip_if_unchanged=True, prev_dhash=r1["dhash"]
            )
            self.assertTrue(r2["ok"])
            self.assertTrue(r2["skipped_unchanged"])

            p_png = Path(td) / "shot.png"
            r3 = fast_win32.capture_screen_fast(p_png, fmt="png", region=(0, 0, 200, 120))
            self.assertTrue(r3["ok"])
            self.assertTrue(p_png.exists())

    def test_04_fast_win32_chrome_wa_attachment_audit_all_states(self):
        wa_w = [{"hwnd": 1, "pid": 10, "process": "chrome", "title": "(5) WhatsApp - Google Chrome", "iconic": False}]
        with mock.patch.object(fast_win32, "list_windows", return_value=wa_w):
            with mock.patch.object(browse_health, "check_relay_health", return_value={"port_open": True, "extension_connected": True, "active_targets": 0}):
                a1 = fast_win32.chrome_wa_attachment_audit()
                self.assertEqual(a1["diagnosis"], "wa_visible_but_detached_from_agents_group")
                self.assertTrue(a1["wa_visible_detached"])
            with mock.patch.object(browse_health, "check_relay_health", return_value={"port_open": True, "extension_connected": True, "active_targets": 2}):
                a2 = fast_win32.chrome_wa_attachment_audit()
                self.assertEqual(a2["diagnosis"], "attached_and_healthy")
                self.assertTrue(a2["ok"])
            with mock.patch.object(browse_health, "check_relay_health", return_value={"port_open": False, "extension_connected": False, "active_targets": 0}):
                a3 = fast_win32.chrome_wa_attachment_audit()
                self.assertEqual(a3["diagnosis"], "browse_relay_degraded")
        with mock.patch.object(fast_win32, "list_windows", return_value=[]):
            with mock.patch.object(browse_health, "check_relay_health", return_value={"port_open": True, "extension_connected": True, "active_targets": 0}):
                a4 = fast_win32.chrome_wa_attachment_audit()
                self.assertEqual(a4["diagnosis"], "wa_window_missing_in_chrome")

    def test_05_search_accelerator_canonical_cache_dedupe_429_and_invites(self):
        # Word-order invariant canonicalization
        q1 = search_accelerator.canonicalize_query("Turkiye Hac Umre 2027 WhatsApp")
        q2 = search_accelerator.canonicalize_query("whatsapp 2027 umre hac turkiye!")
        self.assertEqual(q1, q2)

        # URL canonicalizer strips tracking params & www
        u1 = search_accelerator.canonicalize_url("https://www.Example.com/hac/?utm_source=x&id=5&fbclid=abc")
        u2 = search_accelerator.canonicalize_url("https://example.com/hac?id=5")
        self.assertEqual(u1, u2)

        # Jaccard dedupe
        dd = search_accelerator.deduplicate_results(
            [
                {"url": "https://a.com/1?utm_medium=fb", "title": "Turkiye Hac Umre 2027 WhatsApp Grubu"},
                {"url": "https://a.com/1", "title": "Duplicate URL"},
                {"url": "https://b.com/2", "title": "Turkiye Hac Umre 2027 WhatsApp Grubu Yeni"},
                {"url": "https://c.com/3", "title": "Istanbul Emlak Kiralik Daireler"},
            ]
        )
        self.assertEqual(dd["unique_count"], 2)
        self.assertEqual(dd["dupes_removed"], 2)

        # Isolated L1/L2 cache & 429 adaptive backoff
        with tempfile.TemporaryDirectory() as td:
            cf = Path(td) / "search_cache.json"
            ef = Path(td) / "search_engines.json"
            old_l1 = dict(search_accelerator._L1_CACHE)
            search_accelerator._L1_CACHE.clear()
            try:
                with mock.patch.object(search_accelerator, "_cache_file", return_value=cf), mock.patch.object(
                    search_accelerator, "_engine_state_file", return_value=ef
                ):
                    search_accelerator.cache_put("hac umre whatsapp", {"count": 3}, engine="exa", topic="hac-umre")
                    h1 = search_accelerator.cache_get("whatsapp umre hac", engine="exa", topic="hac-umre")
                    self.assertTrue(h1["hit"])
                    self.assertEqual(h1["layer"], "L1")
                    search_accelerator._L1_CACHE.clear()
                    h2 = search_accelerator.cache_get("whatsapp umre hac", engine="exa", topic="hac-umre")
                    self.assertTrue(h2["hit"])
                    self.assertEqual(h2["layer"], "L2")

                    search_accelerator.record_engine_outcome("google", "429", retry_after_sec=300)
                    picked = search_accelerator.pick_best_engines(limit=3)
                    self.assertNotIn("google", picked["selected"])
                    urls = search_accelerator.build_multi_engine_urls("hac umre 2027")
                    self.assertGreaterEqual(len(urls), 2)
            finally:
                search_accelerator._L1_CACHE.clear()
                search_accelerator._L1_CACHE.update(old_l1)

        # SQLite pre-dedupe invite extractor
        mem = sqlite3.connect(":memory:")
        mem.execute("CREATE TABLE groups (code TEXT PRIMARY KEY)")
        mem.execute("INSERT INTO groups VALUES ('KnownCode123456789012')")
        ex = search_accelerator.extract_and_filter_invites(
            mem,
            "links: https://chat.whatsapp.com/KnownCode123456789012 and chat.whatsapp.com/FreshCode987654321098",
        )
        mem.close()
        self.assertEqual(ex["extracted"], 2)
        self.assertEqual(ex["new_codes"], ["FreshCode987654321098"])
        self.assertEqual(ex["known_codes"], ["KnownCode123456789012"])

    def test_06_sqlite_mmap_and_data_version_cache_invalidation(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            dbp = Path(td) / "test.sqlite3"
            with mock.patch.object(config, "rel_path", return_value=dbp):
                c1 = db.connect()
                try:
                    db.init_db(c1)
                    dv1 = db.data_version(c1)
                    self.assertIsInstance(dv1, tuple)
                    self.assertEqual(len(dv1), 2)

                    now = config.now_iso()
                    c1.execute(
                        "INSERT INTO groups (code, url, status, lang, region, name, created_at, updated_at) VALUES ('TestCode11111111111111', 'https://chat.whatsapp.com/TestCode11111111111111', 'pending_check', 'tr', 'Türkiye', 'Hac Grubu 1', ?, ?)",
                        (now, now),
                    )
                    c1.commit()
                    res1 = core.next_candidates(c1, limit=5, include_score=True)
                    self.assertEqual(len(res1), 1)
                    res2 = core.next_candidates(c1, limit=5, include_score=True)
                    self.assertEqual(len(res2), 1)

                    c2 = db.connect()
                    try:
                        c2.execute(
                            "INSERT INTO groups (code, url, status, lang, region, name, created_at, updated_at) VALUES ('TestCode22222222222222', 'https://chat.whatsapp.com/TestCode22222222222222', 'pending_check', 'tr', 'Türkiye', 'Umre Grubu 2', ?, ?)",
                            (now, now),
                        )
                        c2.commit()
                    finally:
                        c2.execute("PRAGMA mmap_size=0")
                        c2.close()
                    self.assertNotEqual(db.data_version(c1), dv1)
                    res3 = core.next_candidates(c1, limit=5, include_score=True)
                    self.assertEqual(len(res3), 2)
                finally:
                    c1.execute("PRAGMA mmap_size=0")
                    c1.close()

    def test_07_opencode_client_read_sessions_batch_and_cache_invalidation(self):
        reg = identities.load_registry(auto_seed=True)
        sids = [m["session_id"] for m in (reg.get("agents") or {}).values() if m.get("session_id")]
        self.assertEqual(len(sids), 20)
        batch = opencode_client.read_sessions_batch(sids, max_steps=3)
        self.assertEqual(len(batch), 20)
        live_ok = sum(1 for v in batch.values() if v.get("ok"))
        self.assertEqual(live_ok, 20)

        # Cache invalidation on write
        opencode_client._API_READ_CACHE["auto:test"] = (999999999.0, {"ok": True})
        opencode_client._invalidate_api_cache("auto:")
        self.assertNotIn("auto:test", opencode_client._API_READ_CACHE)

    def test_08_browse_health_cache_populates_on_refresh(self):
        browse_health._RELAY_HEALTH_CACHE.clear()
        with mock.patch.object(browse_health, "_port_open", return_value=True), mock.patch.object(
            browse_health, "analyze_relay_log", return_value={"zombie_half_open": False, "extension_disconnected_long": False}
        ):
            r1 = browse_health.check_relay_health(run_cli_status=False, use_cache=False)
            self.assertTrue(r1["ok"])
            r2 = browse_health.check_relay_health(run_cli_status=False, use_cache=True)
            self.assertTrue(r2.get("cached"))

    def test_09_js_and_ps1_engines_syntax_and_contracts(self):
        wa_fast = ROOT / "browser" / "wa_fast_ops.js"
        self.assertTrue(wa_fast.exists())
        txt = wa_fast.read_text(encoding="utf-8")
        for sym in ("waitForDom", "simulateFullClick", "setReactInput", "findExactChatSpan", "fastOpenChat", "extractInvitesFromMain"):
            self.assertIn(sym, txt)
        r_node = subprocess.run(["node", "-c", str(wa_fast)], capture_output=True, text=True, timeout=10)
        self.assertEqual(r_node.returncode, 0, r_node.stderr)

        rg = ROOT / "browser" / "research_google.js"
        self.assertTrue(rg.exists())
        rg_txt = rg.read_text(encoding="utf-8")
        self.assertIn("blockedEngines", rg_txt)
        r_rg = subprocess.run(
            ["node", "-e", f"const fs=require('fs'); new Function('return async function(){{' + fs.readFileSync({json.dumps(str(rg))}, 'utf8') + '}}');"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(r_rg.returncode, 0, r_rg.stderr)

        for ps_rel in ("scripts/window-manager.ps1", "scripts/opencode-ui-driver.ps1"):
            ps_p = ROOT / ps_rel
            self.assertTrue(ps_p.exists())
            ps_txt = ps_p.read_text(encoding="utf-8-sig")
            if "window-manager" in ps_rel:
                self.assertIn("'status'", ps_txt)
                self.assertIn("'scroll'", ps_txt)
                self.assertIn("dual-chrome-ergonomic", ps_txt)
            else:
                self.assertIn("CacheRequest", ps_txt)
            r_ps = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    f"$t=$null;$e=$null;[System.Management.Automation.Language.Parser]::ParseFile('{str(ps_p)}',[ref]$t,[ref]$e)|Out-Null; exit $e.Count",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r_ps.returncode, 0)

    def test_10_r19_cockpit_cli_and_mcp_wiring(self):
        for cmd in ("fast-win", "search-accel", "r19-bench"):
            self.assertIn(cmd, cli.FAST_COMMANDS)
        fleet_tool = next(t for t in mcp_server.MCP_TOOLS if t["name"] == "hajjbot_fleet")
        actions = set(fleet_tool["inputSchema"]["properties"]["action"]["enum"])
        for act in (
            "fast_win",
            "fast_screenshot",
            "chrome_wa_audit",
            "search_accel_status",
            "search_accel_urls",
            "search_accel_cache",
            "live_4x",
            "r19_benchmarks",
            "r19_realwork",
        ):
            self.assertIn(act, actions)
        conn = db.connect()
        try:
            ck = r19_4x_benchmark.live_4x_cockpit(conn)
            self.assertTrue(ck["ok"])
            self.assertEqual(ck["fleet"]["sessions_total"], 20)
            self.assertEqual(ck["fleet"]["sessions_live"], 20)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
