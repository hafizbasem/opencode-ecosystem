# -*- coding: utf-8 -*-
"""Round 8 (HajjBot v2.19.0) birim & entegrasyon testleri:
- Gorev 1: Chrome temiz baslatma & Preferences/tab_lease disiplini
- Gorev 2: 5 sifir-ortusmeli ekran yerlesim profili, DWM/overlay filtresi, ortusme & temizlik skoru (0-100),
           Chrome Win32-minimize yasagi, odak disiplini sozlesmesi
- Gorev 3: OpenCode Browse 0.5.1 yetenek entegrasyonu (named tab 'wa-join', compact/delta snapshot,
           CDP trusted fill, human handoff, WebMCP, screenshot_diff, settings uyum denetimi, sizintisiz probe)
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tests._helpers import IsolatedHajjBotTest  # noqa: E402


class Round8ScreenAndBrowseTests(IsolatedHajjBotTest):
    def test_1_all_5_layout_profiles_mathematically_zero_overlap_and_chrome_never_minimized(self):
        from hajjbot import screen_layout

        for wa in ((0, 0, 1920, 1032), (0, 0, 2560, 1400), (0, 0, 1366, 720)):
            wx, wy, ww, wh = wa
            for pname in ("tri-command", "ops-split", "dev-split", "agent-pair", "focus-wa"):
                spec = screen_layout.compute_profile_rects(pname, work_area=wa)
                self.assertTrue(spec["ok"])
                # Chrome ASLA minimize listesinde olmamali (occlusion throttling korumasi!)
                min_lower = [p.lower() for p in spec["minimize_processes"]]
                self.assertNotIn("chrome", min_lower, f"chrome {pname} profilinde minimize edilmemeli!")

                zones = list(spec["zones"].values())
                self.assertGreaterEqual(len(zones), 2)
                for z in zones:
                    l, t, r, b = z["rect"]
                    self.assertGreaterEqual(l, wx)
                    self.assertGreaterEqual(t, wy)
                    self.assertLessEqual(r, wx + ww)
                    self.assertLessEqual(b, wy + wh)
                    self.assertGreater(r - l, 150)
                    self.assertGreater(b - t, 150)
                # Tum bolge ciftleri arasinda 0 piksel ortusme!
                for i in range(len(zones)):
                    for j in range(i + 1, len(zones)):
                        ov = screen_layout._rect_intersection_area(zones[i]["rect"], zones[j]["rect"])
                        self.assertEqual(
                            ov,
                            0,
                            f"{pname} ({wa}) profilinde {zones[i]['zone']} ile {zones[j]['zone']} ortustu: {ov}px",
                        )

    def test_2_desktop_audit_catches_before_chaos_filters_overlays_and_scores_clean_100(self):
        from hajjbot import screen_layout

        # BEFORE senaryosu (masaustu-durum-oncesi.png birebir geometrisi):
        # 7 windows-mcp-flash katmani + 11 zombi Chrome + tam-ekran OpenCode + Antigravity + WindowsTerminal + Taskmgr
        messy = [
            {"process": "python", "title": "windows-mcp-flash", "minimized": False, "visible_rect": [0, 0, 1920, 56]},
            {"process": "python", "title": "windows-mcp-flash", "minimized": False, "visible_rect": [0, 1024, 1920, 1080]},
            {"process": "explorer", "title": "Program Manager", "minimized": False, "visible_rect": [0, 0, 1920, 1080]},
            {"process": "Antigravity", "title": "Work Computer Setup", "minimized": False, "visible_rect": [0, 0, 960, 1032]},
            {"process": "opencode-desktop", "title": "OpenCode", "minimized": False, "visible_rect": [0, 0, 1920, 1032]},
            {"process": "WindowsTerminal", "title": "powershell.exe", "minimized": False, "visible_rect": [148, 156, 1277, 791]},
            {"process": "Taskmgr", "title": "Task Manager", "minimized": False, "visible_rect": [234, 234, 1014, 824]},
        ]
        for k in range(11):
            messy.append(
                {
                    "process": "chrome",
                    "title": "New Tab - Google Chrome" if k < 8 else "about:blank - Google Chrome",
                    "minimized": False,
                    "visible_rect": [20 + k * 5, 20 + k * 5, 1300 + k * 5, 920 + k * 5],
                }
            )
        rep_before = screen_layout.audit_desktop_windows(messy, work_area=(0, 0, 1920, 1032))
        self.assertFalse(rep_before["ok"])
        self.assertEqual(rep_before["filtered_overlays_count"], 3)
        self.assertEqual(rep_before["chrome_window_count"], 11)
        self.assertEqual(rep_before["zombie_chrome_count"], 11)
        self.assertEqual(rep_before["stray_clutter_count"], 2)
        self.assertGreater(rep_before["overlapping_pairs_count"], 20)
        self.assertLessEqual(rep_before["cleanliness_score"], 10)

        # AFTER senaryosu (tri-command %0 ortusme + tek WhatsApp Chrome + minimize yardimcilar):
        clean = [
            {"process": "Antigravity", "title": "Work Computer Setup", "minimized": False, "visible_rect": [0, 0, 845, 1032]},
            {"process": "opencode-desktop", "title": "OpenCode", "minimized": False, "visible_rect": [845, 0, 1920, 537]},
            {"process": "chrome", "title": "(205) WhatsApp - Google Chrome", "minimized": False, "visible_rect": [845, 537, 1920, 1032]},
            {"process": "Taskmgr", "title": "Task Manager", "minimized": True, "visible_rect": [0, 0, 0, 0]},
        ]
        rep_after = screen_layout.audit_desktop_windows(clean, work_area=(0, 0, 1920, 1032))
        self.assertTrue(rep_after["ok"])
        self.assertEqual(rep_after["cleanliness_score"], 100)
        self.assertEqual(rep_after["overlapping_pairs_count"], 0)
        self.assertEqual(rep_after["chrome_window_count"], 1)
        self.assertTrue(rep_after["wa_chrome_present"])
        self.assertFalse(rep_after["wa_chrome_minimized"])
        self.assertEqual(rep_after["stray_clutter_count"], 0)

        # WhatsApp Chrome minimize edilirse ceza vermeli!
        clean[2]["minimized"] = True
        rep_min = screen_layout.audit_desktop_windows(clean, work_area=(0, 0, 1920, 1032))
        self.assertTrue(rep_min["wa_chrome_minimized"])
        self.assertLess(rep_min["cleanliness_score"], 100)

    def test_3_browse_v05_helpers_nodejs_integration_and_zero_navigate_invariant(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary bulunamadi")

        # Tum browser/bridge JS dosyalarinda SIFIR tools.browse.navigate garantisi!
        for rel in (
            "browser/browse_v05_helpers.js",
            "browser/join_flow.js",
            "browser/create_groups_flow.js",
            "browser/wa_lists_flow.js",
            "scripts/comptia_bridge_code.js",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("tools.browse.navigate", src, f"{rel} icinde yasak tools.browse.navigate bulundu!")

        hp = str(ROOT / "browser" / "browse_v05_helpers.js").replace("\\", "\\\\")
        js = f"""
        const assert = require('assert');
        const h = require('{hp}');
        (async () => {{
          // 1) Named id='wa-join' onceligi + kopya WA sayimi
          const resolved = h.resolveWaJoinTab({{
            tabs: [
              {{ tab: 101, url: 'https://web.whatsapp.com/', group: 'other' }},
              {{ tab: 202, id: 'wa-join', url: 'https://web.whatsapp.com/', group: 'wa-join', keepOpen: true, window: 55 }}
            ]
          }});
          assert.strictEqual(resolved.found, true);
          assert.strictEqual(resolved.tab, 202);
          assert.strictEqual(resolved.handle, 'wa-join');
          assert.strictEqual(resolved.keepOpen, true);
          assert.strictEqual(resolved.duplicate_wa_tabs_count, 1);

          // 2) Compact / scoped / delta snapshot argumanlari
          const sa = h.buildCompactSnapshotArgs('wa-join', {{ within: '[role=dialog]', interactive: true, delta: true, maxItems: 50 }});
          assert.strictEqual(sa.within, '[role=dialog]');
          assert.strictEqual(sa.interactive, true);
          assert.strictEqual(sa.delta, true);
          assert.strictEqual(sa.maxItems, 50);

          // 3) CDP trusted fill + fallback
          let fillCalls = 0;
          const mockTools = {{
            browse: {{
              fill: async (a) => {{ fillCalls++; return {{ filled: a.value }}; }},
              handoff: async (a) => ({{ outcome: 'continued', msg: a.message }}),
              webmcp: async () => ({{ available: true, tools: [{{ name: 'search' }}] }}),
              screenshot_diff: async () => ({{ matches: false, changedRatio: 0.14 }})
            }}
          }};
          const f1 = await h.safeTrustedFill(mockTools, 'wa-join', {{ selector: '#composer', value: 'Selam' }});
          assert.strictEqual(f1.ok, true);
          assert.strictEqual(f1.method, 'browse_fill_trusted');
          assert.strictEqual(fillCalls, 1);

          // 4) Handoff, WebMCP ve screenshot_diff
          const ho = await h.requestHumanHandoff(mockTools, 'wa-join', 'QR girisi');
          assert.strictEqual(ho.ok, true);
          assert.strictEqual(ho.outcome, 'continued');
          const wm = await h.probeWebMcpTools(mockTools, 'wa-join');
          assert.strictEqual(wm.available, true);
          assert.strictEqual(wm.tools.length, 1);
          const sd = await h.checkVisualDiff(mockTools, 'wa-join', 'base.png');
          assert.strictEqual(sd.ok, true);
          assert.strictEqual(sd.result.matches, false);

          // 5) Settings uyum denetimi
          const bad = h.checkBrowseSettingsCompliance({{ settings: {{ window: {{ effective: 'current' }}, muteTabs: {{ effective: 'off' }} }} }});
          assert.strictEqual(bad.ok, false);
          assert.ok(bad.drifts.some(d => d.key === 'muteTabs'));
          const good = h.checkBrowseSettingsCompliance({{ settings: h.BROWSE_RECOMMENDED_SETTINGS }});
          assert.strictEqual(good.ok, true);

          console.log('BROWSE_V05_OK');
        }})();
        """
        r = subprocess.run([node_bin, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("BROWSE_V05_OK", r.stdout)

    def test_4_browse_health_settings_audit_and_leak_free_probe(self):
        from hajjbot import browse_health

        # Drift tespiti (canli eski degerler: muteTabs=off, handoffNotifications=recording)
        drifted = {
            "settings": {
                "window": {"effective": "current"},
                "grouping": {"effective": "shared"},
                "groupCollapse": {"effective": "auto"},
                "idleMinutes": {"effective": 10},
                "muteTabs": {"effective": "off"},
                "handoffNotifications": {"effective": "recording"},
            }
        }
        a_bad = browse_health.audit_browse_settings(settings_override=drifted)
        self.assertFalse(a_bad["ok"])
        drift_keys = {d["key"] for d in a_bad["drifts"]}
        self.assertIn("muteTabs", drift_keys)
        self.assertIn("handoffNotifications", drift_keys)

        # Uyumlu ayarlar -> ok=True
        good = {"settings": {k: {"effective": v} for k, v in browse_health.RECOMMENDED_BROWSE_SETTINGS.items()}}
        a_good = browse_health.audit_browse_settings(settings_override=good)
        self.assertTrue(a_good["ok"])
        self.assertEqual(a_good["drifts"], [])

        # Sizintisiz probe: windowOf='wa-join' kullanmali ve close basarisizsa finally'de group close cagirmali!
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            m = mock.Mock()
            if "--json" in cmd:
                m.returncode = 0
                m.stdout = json.dumps({"tab": 1234})
                m.stderr = ""
            elif "--tab" in cmd:
                # Kapatma hatasi simule et -> finally grup temizligini tetiklemeli!
                m.returncode = 1
                m.stdout = ""
                m.stderr = "close timeout"
            else:
                m.returncode = 0
                m.stdout = "{}"
                m.stderr = ""
            return m

        fake_exe = self.tmpdir / "browse.exe"
        fake_exe.write_bytes(b"MZ")
        with mock.patch("subprocess.run", side_effect=fake_run):
            pr = browse_health.probe_target_lifecycle(browse_exe=fake_exe, timeout_sec=5, window_of="wa-join")
        self.assertTrue(pr["reused_wa_window"])
        self.assertTrue(any("--group" in c and "browse-doctor-probe" in c for c in calls))

    def test_5_cli_layout_fast_commands_and_config_v219(self):
        from hajjbot import cli

        live_cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        ver_t = tuple(int(x) for x in str(live_cfg.get("version") or "0.0.0").split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 19, 0))
        self.assertIn("screen_layout", live_cfg)
        self.assertIn("browse_policy", live_cfg)
        self.assertEqual(live_cfg["browse_policy"]["muteTabs"], "on")
        self.assertEqual(live_cfg["browse_policy"]["handoffNotifications"], "always")

        # Python 3.14 argparse strict %% kontrolu + fast CLI
        parser = cli.build_parser()
        self.assertIn("layout", parser.format_help())
        h_pr, p_pr, _ = cli.execute_fast(["layout", "profiles"])
        self.assertTrue(h_pr and p_pr["ok"])
        self.assertEqual(len(p_pr["profiles"]), 5)
        h_po, p_po, _ = cli.execute_fast(["layout", "policy"])
        self.assertTrue(h_po and p_po["ok"])
        self.assertTrue(p_po["focus_policy"]["single_foreground_owner"])

    def test_6_window_manager_ps1_profiles_and_list(self):
        wm = ROOT / "scripts" / "window-manager.ps1"
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wm), "profiles"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        d = json.loads(r.stdout)
        self.assertTrue(d["ok"])
        self.assertIn("tri-command", d["profiles"])
        self.assertIn("ops-split", d["profiles"])
        self.assertIn("dev-split", d["profiles"])


if __name__ == "__main__":
    unittest.main()
