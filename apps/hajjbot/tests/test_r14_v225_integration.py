"""Round-14 v2.25.0 entegrasyon testi: Web API (/api/r14/*), MCP (r14_*), CLI, Web UI ve canli kanit dosyalari."""

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import __version__, cli, config, mcp_server, web  # noqa: E402


class TestRound14V225Integration(unittest.TestCase):
    def test_01_version_ui_cli_and_live_artifacts(self):
        ver_t = tuple(int(x) for x in __version__.split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 25, 0), f"unexpected version: {__version__}")
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg.get("version"), __version__)

        html = (ROOT / "src" / "hajjbot" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-view="autonomy_mesh"', html)
        self.assertIn("renderAutonomyMeshStudio", html)
        self.assertIn("/api/r14/telemetry", html)
        self.assertIn("/api/r14/mesh", html)

        # CLI parser & canli calistirma (R14-B29 _j -> out regresyon testi)
        import contextlib
        import io

        for cmd in (
            ["r14-telemetry"],
            ["r14-presence"],
            ["r14-decisions", "--limit", "5"],
            ["r14-m5-queue"],
            ["pre-resume"],
            ["coord-brief"],
            ["sla-scorecard"],
            ["data-quality"],
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cli.main(cmd)
            parsed = json.loads(buf.getvalue())
            self.assertIsInstance(parsed, dict, f"CLI {cmd} did not return JSON object")
            if cmd == ["pre-resume"]:
                self.assertIn("checks", parsed)
                self.assertEqual(parsed.get("total"), 10)
            elif cmd == ["r14-presence"]:
                self.assertEqual(parsed.get("total_agents"), 14)
                self.assertEqual(len(parsed.get("agents") or []), 14)
            else:
                self.assertTrue(parsed.get("ok"), f"CLI {cmd} returned not ok: {parsed}")

        # Canli full-mesh & otonomi kanit dosyalari
        mesh = json.loads((ROOT / "logs" / "round14-full-mesh-matrix.json").read_text(encoding="utf-8"))
        self.assertTrue(mesh.get("ok"))
        self.assertEqual(mesh.get("unique_pairs_verified"), 91)
        self.assertEqual(mesh.get("directed_cells_verified"), 182)
        self.assertEqual(mesh.get("signed_messages_exchanged"), 364)
        self.assertEqual(mesh.get("lost_outbox"), 0)
        self.assertEqual(mesh.get("lost_inbox"), 0)
        self.assertEqual(mesh.get("wa_pair_mirror_ledger_entries"), 91)
        self.assertEqual(mesh.get("wa_agents_chat_outbox_digests"), 14)

        auto = json.loads((ROOT / "logs" / "round14-autonomy-proofs.json").read_text(encoding="utf-8"))
        self.assertTrue(auto.get("ok"))
        self.assertEqual(auto.get("agents_proven"), 14)
        self.assertEqual(auto.get("m5_brakes_verified"), 14)

    def test_02_web_routes_and_mcp_actions(self):
        # MCP hajjbot_fleet r14_* aksiyonlari
        for act in ("r14_telemetry", "r14_mesh", "r14_autonomy", "r14_presence", "r14_decisions", "r14_m5_queue"):
            res = mcp_server.call_tool("hajjbot_fleet", {"action": act})
            self.assertFalse(res.get("isError"), f"MCP {act} failed: {res}")
            payload = json.loads(res["content"][0]["text"])
            if act == "r14_presence":
                self.assertEqual(payload.get("total_agents"), 14)
            else:
                self.assertTrue(payload.get("ok"), f"MCP {act} payload not ok: {payload}")

        # Ephemeral ThreadingHTTPServer uzerinden 6 yeni GET /api/r14/* rotasi
        srv = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            for route in (
                "/api/r14/telemetry",
                "/api/r14/mesh",
                "/api/r14/autonomy",
                "/api/r14/presence",
                "/api/r14/decisions?limit=15",
                "/api/r14/m5-queue",
            ):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{route}", timeout=8) as r:
                    self.assertEqual(r.status, 200)
                    data = json.loads(r.read().decode("utf-8"))
                    if route == "/api/r14/presence":
                        self.assertEqual(data.get("total_agents"), 14)
                    else:
                        self.assertTrue(data.get("ok"), f"{route} returned not ok: {data}")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
