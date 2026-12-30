# -*- coding: utf-8 -*-
"""Cok-kanalli WhatsApp yonlendirici (CompTIA emekli) + HajjBot yerel MCP sunucu testleri."""

import json
import subprocess
import unittest
from pathlib import Path

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


class TestChannelsAndMcp(IsolatedHajjBotTest):
    def test_multi_channel_routing_and_comptia_retired(self):
        from hajjbot import comptia

        info = comptia.channels_info()
        self.assertTrue(info["ok"])
        self.assertTrue(info["comptia_retired"])
        self.assertGreaterEqual(len(info["channels"]), 7)
        self.assertIn("opencode", [c["channel"] for c in info["channels"]])
        self.assertNotIn("staging", info["missing_groups"])

        # Mesaj turleri ayri kanallara yonlenmeli (CompTIA'ya degil!)
        m_cel = comptia.queue_message("Yeni katilim!", kind="celebration")
        m_st = comptia.queue_message("Durum ozeti", kind="status")
        m_al = comptia.queue_message("429 alarmi", kind="alert")
        m_rp = comptia.queue_message("Komut yaniti", kind="reply")
        m_oc = comptia.queue_message("Kullanim ozeti", kind="usage", channel="opencode")
        self.assertEqual(m_cel["channel"], "celebrations")
        self.assertEqual(m_cel["target_chat"], "HajjBot · Katılımlar")
        self.assertEqual(m_st["channel"], "status")
        self.assertEqual(m_st["target_chat"], "HajjBot · Durum & Rapor")
        self.assertEqual(m_al["channel"], "alerts")
        self.assertEqual(m_al["target_chat"], "HajjBot · Uyarı & Watchdog")
        self.assertEqual(m_rp["channel"], "command")
        self.assertEqual(m_rp["target_chat"], "HajjBot · Komut")
        self.assertEqual(m_oc["channel"], "opencode")
        self.assertEqual(m_oc["target_chat"], "OpenCode · Kullanım")

        # Grup/ikon durumu guncellenebilmeli
        upd_off = comptia.configure_channel("command", created=False)
        self.assertTrue(upd_off["ok"])
        self.assertIn("command", upd_off["channels"]["missing_groups"])
        upd = comptia.configure_channel("command", created=True)
        self.assertTrue(upd["ok"])
        self.assertNotIn("command", upd["channels"]["missing_groups"])

    def test_mcp_jsonrpc_handshake_and_tools(self):
        from hajjbot import mcp_server

        self.add_group("McpTestCode00000000001", status="pending_check", name="Hac MCP Grubu", lang="tr")

        # initialize + tools/list
        r_init = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}
        )
        self.assertEqual(r_init["result"]["protocolVersion"], "2025-11-25")

        r_list = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in r_list["result"]["tools"]}
        for expected in (
            "hajjbot_status",
            "hajjbot_watchdog",
            "hajjbot_live",
            "hajjbot_next",
            "hajjbot_check_codes",
            "hajjbot_channels",
            "hajjbot_groups_search",
            "hajjbot_cli",
        ):
            self.assertIn(expected, tool_names)

        # hajjbot_status (include_watchdog=False for instant pure DB check)
        r_st = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "hajjbot_status", "arguments": {"include_watchdog": False}},
            }
        )
        self.assertFalse(r_st["result"]["isError"])
        st_data = json.loads(r_st["result"]["content"][0]["text"])
        self.assertEqual(st_data["total_groups"], 1)

        # hajjbot_next + hajjbot_check_codes + hajjbot_channels + hajjbot_groups_search + hajjbot_cli
        r_nxt = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "hajjbot_next", "arguments": {"limit": 3}}}
        )
        nxt = json.loads(r_nxt["result"]["content"][0]["text"])
        self.assertEqual(nxt[0]["code"], "McpTestCode00000000001")
        self.assertIn("priority_score", nxt[0])

        r_cc = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "hajjbot_check_codes",
                    "arguments": {"codes": ["McpTestCode00000000001", "NewMcpCode000000000002"]},
                },
            }
        )
        cc = json.loads(r_cc["result"]["content"][0]["text"])
        self.assertEqual(cc["known_count"], 1)
        self.assertEqual(cc["new_count"], 1)

        r_ch = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "hajjbot_channels", "arguments": {"action": "list"}}}
        )
        ch = json.loads(r_ch["result"]["content"][0]["text"])
        self.assertTrue(ch["comptia_retired"])

        r_srch = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "hajjbot_groups_search", "arguments": {"q": "MCP"}}}
        )
        srch = json.loads(r_srch["result"]["content"][0]["text"])
        self.assertEqual(srch["total"], 1)

        r_cli = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "hajjbot_cli", "arguments": {"args": ["agent", "list"]}}}
        )
        cli_d = json.loads(r_cli["result"]["content"][0]["text"])
        self.assertGreaterEqual(len(cli_d["agents"]), 13)

    def test_create_groups_flow_js_syntax(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe yok")
        p = PROJ_ROOT / "browser" / "create_groups_flow.js"
        script = f"""
        const fs = require('fs');
        const src = fs.readFileSync({json.dumps(str(p))}, 'utf8');
        new Function('return (async function(tools, input) {{\\n' + src + '\\n}})');
        console.log('CREATE_GROUPS_SYNTAX_OK');
        """
        proc = subprocess.run([str(node), "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("CREATE_GROUPS_SYNTAX_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
