# -*- coding: utf-8 -*-
"""Round-17 (v2.28.0) test suitesi: 17-ajan T3/T2/T1 filosu, yetki matrisi,
uzak makine envanteri (fleet_machines), OpenCode v2 CRUD istemcisi, fosil temizligi,
UIA Computer-Use surucusu ve R16 kontrol duzlemi degismezleri.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    __version__,
    automations_plan,
    comm_v2,
    config,
    doctor,
    execution_plane,
    fleet_machines,
    identities,
    mcp_server,
    opencode_client,
    opencode_control,
)


class TestR17V228FleetExpansion(unittest.TestCase):
    def test_01_version_and_invariants(self):
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 28, 0))
        cfg_t = tuple(
            int(x) for x in str(config.CONFIG.get("version") or "0.0.0").split(".")[:3]
        )
        self.assertGreaterEqual(cfg_t, (2, 28, 0))
        # Mevcut kritik degismezler 100% korunur
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        self.assertEqual(len(identities.FLEET_17_ROLES), 17)
        # R16 kontrol duzlemi 10/10 kalkan korundu
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], surf["total_surfaces"])
        self.assertGreaterEqual(surf["total_surfaces"], 10)

    def test_02_17_agent_role_contracts_and_permissions_matrix(self):
        # 3 yeni uzman rol sozlesmede ve katman profilinde tanimli
        for new_role in ("GUVENLIK", "STRATEJI", "TARAYICI"):
            self.assertIn(new_role, identities.ROLE_CONTRACTS)
            self.assertIn(new_role, identities.FLEET_TIER_PROFILES)
            c = identities.get_role_contract(new_role)
            self.assertFalse(c["can_touch_wa_tab"])
            self.assertTrue(c["can_self_compact"])
            self.assertGreaterEqual(len(c["boosted_capabilities"]), 3)

        # Degismez rol kilitleri (DENETCI / SUPERVIZOR / ANTIGRAVITY)
        self.assertTrue(identities.ROLE_CONTRACTS["DENETCI"]["can_heal"])
        self.assertFalse(identities.ROLE_CONTRACTS["DENETCI"]["can_touch_wa_tab"])
        self.assertFalse(identities.ROLE_CONTRACTS["SUPERVIZOR"]["can_heal"])
        self.assertFalse(identities.ROLE_CONTRACTS["SUPERVIZOR"]["can_touch_wa_tab"])
        self.assertFalse(identities.ROLE_CONTRACTS["ANTIGRAVITY"]["can_execute_agents"])

        # Yeni kod adlari normalize_role ile dogru kanonik role eslesir
        self.assertEqual(identities.normalize_role("KALKAN"), "GUVENLIK")
        self.assertEqual(identities.normalize_role("PUSULA"), "STRATEJI")
        self.assertEqual(identities.normalize_role("RADAR"), "TARAYICI")
        self.assertEqual(identities.normalize_role("KOMUTAN"), "KOORDINATOR")
        self.assertEqual(identities.normalize_role("NABIZ"), "SUPERVIZOR")
        self.assertEqual(identities.normalize_role("HIJYEN"), "TEMIZLIK")

        pm = identities.render_fleet_permissions_matrix()
        self.assertTrue(pm["ok"])
        self.assertGreaterEqual(pm["fleet_size"], 17)
        self.assertEqual(pm["tiers"]["T3"], 1)
        self.assertGreaterEqual(pm["tiers"]["T2"], 9)
        self.assertEqual(pm["tiers"]["T1"], 7)
        self.assertGreaterEqual(pm["registered_count"], 17)
        self.assertGreaterEqual(pm["protected_count"], 17)

    def test_03_custom_agent_profiles_exist(self):
        agents_dir = Path.home() / ".config" / "opencode" / "agents"
        expected = [
            "hajjbot-commander.md",
            "hajjbot-ops.md",
            "hajjbot-guardian.md",
            "hajjbot-researcher.md",
            "hajjbot-strategist.md",
            "hajjbot-browser.md",
        ]
        for fname in expected:
            p = agents_dir / fname
            self.assertTrue(p.is_file(), f"Eksik custom agent profili: {p}")
            txt = p.read_text(encoding="utf-8")
            self.assertIn("mode: all", txt)
            self.assertTrue(
                "opencode-go/hy4-flash#high" in txt or "muse-ember-1.1#max" in txt,
                f"Model pin eksik: {fname}",
            )

    def test_04_fossil_detection_guard_never_deletes_active_canonical(self):
        # Fosil beyaz-listesi + OneDrive kurali calisir, aktif C:\COMPUTERUSEAGENT otomasyonuna ASLA dokunmaz
        self.assertTrue(
            opencode_control._is_verified_fossil(
                {
                    "id": "aut_29850e3af001b8X9dCCC5TwW9y",
                    "name": "Eski OneDrive Join",
                    "status": "paused",
                    "directory": r"C:\Users\BasemAska\OneDrive\Documents\Default Project",
                }
            )
        )
        self.assertTrue(
            opencode_control._is_verified_fossil(
                {
                    "id": "aut_any_done",
                    "name": "TEST bridge",
                    "status": "done",
                    "directory": r"C:\COMPUTERUSEAGENT",
                }
            )
        )
        self.assertFalse(
            opencode_control._is_verified_fossil(
                {
                    "id": "aut_29c36a289001UFTf4ZRW5QJ5WO",
                    "name": "🤝 [T2] KATILIM · TR Akıllı Join (5 dk, staging)",
                    "status": "active",
                    "directory": r"C:\COMPUTERUSEAGENT",
                }
            )
        )

    def test_05_r17_automation_catalog_intervals_and_16_entries(self):
        cat = opencode_control.build_r17_automation_catalog()
        self.assertEqual(len(cat), 16)
        by_key = {c["key"]: c for c in cat}
        # R17-B1: join 4->5 dk, tr_research 2->6 dk
        self.assertEqual(by_key["join"]["every"], "5 minutes")
        self.assertEqual(by_key["join"]["interval_minutes"], 5)
        self.assertEqual(by_key["tr_research"]["every"], "6 minutes")
        self.assertEqual(by_key["tr_research"]["interval_minutes"], 6)
        # R17-B3 & R17-B5: 5 yeni/eksik otomasyon
        for k in ("liste", "cleanup", "guvenlik", "strateji", "tarayici"):
            self.assertIn(k, by_key)
            self.assertTrue(by_key[k]["session"], f"{k} oturumu bagli olmali")

    def test_06_fleet_machines_inventory_and_dry_run_masking(self):
        fake_oc = {
            "ok": True,
            "count": 1,
            "items": [{"id": "xbasemx", "status": {"type": "unpaired"}}],
        }
        with mock.patch.object(opencode_client, "machine_list", return_value=fake_oc):
            inv = fleet_machines.machines_inventory(
                include_tailscale=False, include_opencode=True
            )
        self.assertTrue(inv["ok"])
        labels = {m["name"] for m in inv["machines"]}
        self.assertNotIn("", labels)
        self.assertTrue({"BASEMASKA", "XBASEMX", "IPHONE173"}.issubset(labels))
        xb = next(m for m in inv["machines"] if m["name"] == "XBASEMX")
        self.assertTrue(xb["opencode_registered"])
        self.assertIn("summary", inv)
        dr = fleet_machines.register_opencode_machine("testworker", dry_run=True)
        self.assertTrue(dr["ok"])
        self.assertTrue(dr["dry_run"])
        self.assertIn("machine add", dr["would_call"])

    def test_07_opencode_client_session_create_uses_location_object(self):
        captured = {}

        def fake_api(method, path, data=None, timeout=15):
            captured["method"] = method
            captured["path"] = path
            captured["data"] = data
            return {
                "ok": True,
                "data": {"id": "ses_test123456", "title": data["title"]},
                "elapsed_ms": 12.0,
            }

        with mock.patch.object(opencode_client, "api_request", side_effect=fake_api):
            r = opencode_client.session_create(
                title="Test Agent",
                directory=r"C:\COMPUTERUSEAGENT",
                agent="hajjbot-ops",
                permissions=[
                    {"action": "tool", "resource": "hajjbot_*", "effect": "allow"}
                ],
            )
        self.assertTrue(r["ok"])
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["path"], "/api/session")
        self.assertEqual(
            captured["data"]["location"], {"directory": r"C:\COMPUTERUSEAGENT"}
        )
        self.assertNotIn("directory", captured["data"])
        self.assertEqual(len(captured["data"]["permissions"]), 1)

    def test_08_mcp_and_ui_driver_script_syntax(self):
        # MCP hajjbot_fleet araci yeni R16 & R17 aksiyonlarini schema enum icinde barindirir
        fleet_tool = next(
            t for t in mcp_server.MCP_TOOLS if t["name"] == "hajjbot_fleet"
        )
        enum_vals = fleet_tool["inputSchema"]["properties"]["action"]["enum"]
        for act in (
            "control_plane_status",
            "machines_inventory",
            "permissions_matrix",
            "fleet_17_verify",
        ):
            self.assertIn(act, enum_vals)

        # scripts/opencode-ui-driver.ps1 PowerShell AST sozdizimi hatasiz
        drv = ROOT / "scripts" / "opencode-ui-driver.ps1"
        self.assertTrue(drv.is_file())
        ps_cmd = (
            "$err = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{drv}', [ref]$null, [ref]$err); "
            "if ($err.Count -gt 0) { Write-Error ($err | Out-String); exit 1 } else { Write-Output 'AST_OK' }"
        )
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("AST_OK", r.stdout)

    def test_09_observe_bus_compact_sender_fix(self):
        # Canli kullanimda yakalanan compact tail_messages ('from' alani) uyumu
        fake_act = {
            "ok": True,
            "busy": False,
            "updated_iso": "2026-12-24T10:32:00+03:00",
            "steps": [],
        }
        fake_tail = {
            "messages": [
                {
                    "ts": "10:32:22",
                    "from": "GUVENLIK",
                    "to": "ALL",
                    "tag": "BILGI",
                    "msg": "hazir",
                }
            ]
        }
        with (
            mock.patch.object(
                opencode_client, "read_session_activity", return_value=fake_act
            ),
            mock.patch("hajjbot.agent_bus.tail_messages", return_value=fake_tail),
            mock.patch(
                "hajjbot.comptia.outbox_integrity_audit",
                return_value={
                    "ok": True,
                    "lost_messages_count": 0,
                    "pending_now": 0,
                    "acked_24h": 0,
                },
            ),
        ):
            obs = opencode_control.observe_opencode_execution(
                "GUVENLIK", include_context=False, include_bus=True
            )
        self.assertTrue(obs["ok"])
        self.assertEqual(len(obs["recent_bus_messages"]), 1)
        self.assertEqual(obs["recent_bus_messages"][0]["from"], "GUVENLIK")


if __name__ == "__main__":
    unittest.main()
