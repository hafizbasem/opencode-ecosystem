# -*- coding: utf-8 -*-
"""Round-18 (v2.29.0) test suitesi: 20-ajan filosu, 9 native custom agent,
15/19 OpenCode Native Code-Mode (0-token) otomasyon katalogu, auto-compact devre kesicisi,
fleet_machines.probe_all_machines, r18_task_bench, UIA v2 Computer-Use surucusu ve
DENEY'in canli yakaladigi mcp_server maintenance UnboundLocalError regresyon korumasi.
"""

import ast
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
    execution_plane,
    fleet_machines,
    identities,
    mcp_server,
    opencode_client,
    opencode_control,
    r18_task_bench,
)


class TestR18V229Live20AgentCodeMode(unittest.TestCase):
    def test_01_version_20_agent_fleet_and_invariants(self):
        ver_t = tuple(int(x) for x in __version__.split(".")[:3])
        cfg_t = tuple(int(x) for x in str(config.CONFIG.get("version") or "0.0.0").split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 29, 0))
        self.assertGreaterEqual(cfg_t, (2, 29, 0))
        self.assertEqual(len(identities.FLEET_20_ROLES), 20)
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        self.assertEqual(len(comm_v2.CANONICAL_14_ROLES), 14)
        surf = execution_plane.audit_direct_execution_surfaces()
        self.assertTrue(surf["ok"])
        self.assertEqual(surf["protected_count"], 10)

        for role in ("PERFORMANS", "TESTCI", "FILO-AG"):
            self.assertIn(role, identities.ROLE_CONTRACTS)
            self.assertIn(role, identities.FLEET_TIER_PROFILES)
            self.assertFalse(identities.get_role_contract(role)["can_touch_wa_tab"])

        self.assertEqual(identities.normalize_role("TURBO"), "PERFORMANS")
        self.assertEqual(identities.normalize_role("DENEY"), "TESTCI")
        self.assertEqual(identities.normalize_role("AG-KOPRU"), "FILO-AG")

        pm = identities.render_fleet_permissions_matrix()
        self.assertTrue(pm["ok"])
        self.assertEqual(pm["fleet_size"], 20)
        self.assertEqual(pm["registered_count"], 20)
        self.assertEqual(pm["protected_count"], 20)
        self.assertEqual(pm["tiers"], {"T3": 1, "T2": 12, "T1": 7})

    def test_02_9_native_custom_agent_profiles_exist(self):
        agents_dir = Path.home() / ".config" / "opencode" / "agents"
        for fname in (
            "hajjbot-commander.md",
            "hajjbot-ops.md",
            "hajjbot-guardian.md",
            "hajjbot-researcher.md",
            "hajjbot-strategist.md",
            "hajjbot-browser.md",
            "hajjbot-optimizer.md",
            "hajjbot-qa.md",
            "hajjbot-infra.md",
        ):
            p = agents_dir / fname
            self.assertTrue(p.is_file(), f"Eksik custom agent profili: {p}")

    def test_03_r18_19_automation_catalog_with_15_native_code_mode(self):
        cat = opencode_control.build_r18_automation_catalog()
        self.assertEqual(len(cat), 19)
        code_items = [c for c in cat if c.get("action_type") == "code"]
        self.assertEqual(len(code_items), 15)
        by_key = {c["key"]: c for c in cat}
        # En yuksek 2 token tuketicisi (KOPRU & NABIZ) artik Native Code-Mode (0 idle token!)
        self.assertEqual(by_key["comptia_bridge"]["action_type"], "code")
        self.assertEqual(by_key["supervisor"]["action_type"], "code")
        self.assertEqual(by_key["performans"]["action_type"], "code")
        self.assertEqual(by_key["filo_ag"]["action_type"], "code")
        for c in code_items:
            self.assertIn("return { state:", c["code"])

    def test_04_auto_compact_bloated_sessions_circuit_breaker(self):
        fake_reg = {
            "agents": {
                "ses_a11111": {"role": "SUPERVIZOR", "session_id": "ses_a11111"},
                "ses_b22222": {"role": "GUVENLIK", "session_id": "ses_b22222"},
            }
        }

        def fake_ctx(sid):
            return {"measured_tokens": 350000 if sid == "ses_a11111" else 20000}

        with mock.patch.object(identities, "load_registry", return_value=fake_reg), \
             mock.patch.object(opencode_client, "session_context_usage", side_effect=fake_ctx), \
             mock.patch.object(opencode_control, "compact_agent_session", return_value={"ok": True, "compaction_id": "msg_c1"}) as m_cmp:
            dr = opencode_control.auto_compact_bloated_sessions(threshold_tokens=220000, dry_run=True)
            self.assertEqual(dr["bloated_count"], 1)
            self.assertEqual(dr["compacted_count"], 0)
            m_cmp.assert_not_called()

            ap = opencode_control.auto_compact_bloated_sessions(threshold_tokens=220000, dry_run=False)
            self.assertEqual(ap["bloated_count"], 1)
            self.assertEqual(ap["compacted_count"], 1)
            m_cmp.assert_called_once()

    def test_05_mcp_server_no_shadowed_imports_and_restore_drill_ok(self):
        # DENEY (#pP8gYl) canli yakaladigi UnboundLocalError regresyon korumasi!
        p = ROOT / "src" / "hajjbot" / "mcp_server.py"
        tree = ast.parse(p.read_text(encoding="utf-8"))
        top_imports = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    top_imports.add(a.asname or a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    top_imports.add(a.asname or a.name)
        shadowed = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "call_tool":
                for sub in ast.walk(node):
                    if isinstance(sub, (ast.Import, ast.ImportFrom)):
                        for a in sub.names:
                            nm = a.asname or a.name.split(".")[0]
                            if nm in top_imports:
                                shadowed.append((sub.lineno, nm))
        self.assertEqual(shadowed, [], f"call_tool icinde golgelenmis global import bulundu: {shadowed}")

        # Canli MCP call_tool('hajjbot_fleet', {'action': 'restore_drill'}) artik UnboundLocalError vermeden 100% PASS!
        res = mcp_server.call_tool("hajjbot_fleet", {"action": "restore_drill"})
        self.assertFalse(res.get("isError"), f"restore_drill hata dondu: {res}")
        payload = json.loads(res["content"][0]["text"])
        self.assertTrue(payload.get("ok"), f"restore_drill ok=False: {payload}")

    def test_06_fleet_machines_probe_and_r18_task_bench(self):
        fake_oc = {"ok": True, "count": 1, "items": [{"id": "xbasemx", "status": {"type": "unpaired"}}]}
        with mock.patch.object(opencode_client, "machine_list", return_value=fake_oc):
            pr = fleet_machines.probe_all_machines(include_tailscale=False, include_opencode=True)
        self.assertTrue(pr["ok"])
        self.assertGreaterEqual(pr["offload_ready_count"], 1)
        self.assertEqual(len(r18_task_bench.REAL_COMPLEX_TASKS_20), 20)
        self.assertEqual(r18_task_bench.REAL_COMPLEX_TASKS_20[0]["role"], "KOORDINATOR")
        sm = r18_task_bench.evals_summary()
        self.assertEqual(sm["target_count"], 20)
        self.assertEqual(sm["passed_count"], 20)
        self.assertEqual(sm["avg_score_pct"], 100.0)

    def test_07_opencode_ui_driver_v2_ast_and_automation_ids(self):
        drv = ROOT / "scripts" / "opencode-ui-driver.ps1"
        txt = drv.read_text(encoding="utf-8")
        for tok in ("select-session", "send-prompt", "verify-session", "$aid -eq 'prompt'", "$aid -eq 'submit'", "$aid -eq 'agent'"):
            self.assertIn(tok, txt)
        ps_cmd = (
            "$err = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{drv}', [ref]$null, [ref]$err); "
            "if ($err.Count -gt 0) { Write-Error ($err | Out-String); exit 1 } else { Write-Output 'AST_OK' }"
        )
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("AST_OK", r.stdout)

    def test_08_cli_zero_llm_supports_all_13_roles_via_mcp(self):
        # Canli Code-Mode testinde yakalanan cli.py:2785 eksik 6 rol (bridge/usage/tr-research/wa-scan/liste/cleanup) regresyon testi
        for role in ("join", "validate", "report", "chat", "research", "tr-research", "bridge", "auditor", "supervisor", "wa-scan", "liste", "cleanup", "usage"):
            res = mcp_server.call_tool("hajjbot_cli", {"args": ["zero-llm", role]})
            self.assertFalse(res.get("isError"), f"zero-llm {role} MCP hatasi: {res}")
            d = json.loads(res["content"][0]["text"])
            self.assertTrue(d.get("ok"), f"zero-llm {role} ok=False: {d}")


if __name__ == "__main__":
    unittest.main()
