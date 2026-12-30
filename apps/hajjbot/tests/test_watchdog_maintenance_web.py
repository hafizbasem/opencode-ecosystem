# -*- coding: utf-8 -*-
"""Watchdog, bakim (backup/log rotasyonu/maskeleme), web panel guvenlik/API ve JS yardimci testleri."""

import json
import os
import subprocess
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


class TestWatchdogMaintenanceAndWeb(IsolatedHajjBotTest):
    def test_reap_expired_preserves_active_locks_and_closes_orphans(self):
        from hajjbot import agents, db

        # 1) Aktif gecerli kilitli ajan
        r_active = agents.acquire(self.conn, "report", 300, task="aktif")
        self.assertTrue(r_active["claimed"])

        # 2) Suresi dolmus kilitli ajan
        r_stale = agents.acquire(self.conn, "validate", 300, task="eski")
        self.assertTrue(r_stale["claimed"])
        lock = db.get_state(self.conn, "agent_lock:validate")
        lock["expires_at"] = "2020-01-01T00:00:00+03:00"
        db.set_state(self.conn, "agent_lock:validate", lock)
        self.conn.commit()

        reaped = agents.reap_expired(self.conn, reason="test")
        self.assertIn("agent_lock:validate", reaped["locks_cleared"])
        self.assertNotIn("agent_lock:report", reaped["locks_cleared"])
        self.assertEqual(reaped["runs_closed"], 1)

        # Aktif report ajani hala running kalmali!
        st_rep = self.conn.execute(
            "SELECT status FROM agents WHERE name='report'"
        ).fetchone()["status"]
        st_val = self.conn.execute(
            "SELECT status FROM agents WHERE name='validate'"
        ).fetchone()["status"]
        self.assertEqual(st_rep, "running")
        self.assertEqual(st_val, "idle")

    def test_backup_log_rotation_and_code_masking(self):
        from hajjbot import maintenance

        self.add_group("MaskTestCode0000000001", name="Hac Test")
        b = maintenance.backup_db(self.conn, keep=2, tag="auto")
        self.assertTrue(b["ok"])
        self.assertEqual(b["integrity"], "ok")
        self.assertTrue(Path(b["path"]).exists())

        # Log rotasyonu testi (kucuk esikle)
        ev_log = self.tmpdir / "logs" / "events.jsonl"
        ev_log.write_text("x" * 2048 + "\n", encoding="utf-8")
        rot = maintenance.rotate_logs(max_bytes=512, keep=2)
        self.assertTrue(rot["ok"])
        self.assertTrue(any(r["file"] == "events.jsonl" for r in rot["rotated"]))
        self.assertTrue((self.tmpdir / "logs" / "events.jsonl.1").exists())

        # Kod maskeleme
        self.assertEqual(maintenance.mask_code("DNfJAV6CnqbGJtxQKFXsba"), "********KFXsba")
        san = maintenance.sanitize_log_text(
            "Link https://chat.whatsapp.com/DNfJAV6CnqbGJtxQKFXsba ok"
        )
        self.assertNotIn("DNfJAV6CnqbGJtxQKFXsba", san)
        self.assertIn("KFXsba", san)

    def test_web_api_cli_fast_path_csrf_and_fail_closed_token_auth(self):
        from hajjbot import web

        self.add_group("WebTestCode00000000001", status="pending_check", name="Hac Web")

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"
        old_tok = os.environ.pop("HAJJBOT_WEB_TOKEN", None)
        try:
            # 0) Fail-closed: auth_required=true ama token yok -> POST 503!
            with urllib.request.urlopen(f"{base}/api/health", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(resp.headers.get("X-HajjBot-Root"), str(self.tmpdir))
                h = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(h["ok"])
                self.assertTrue(h["auth_required"])
                self.assertFalse(h["auth_enabled"])

            req503 = urllib.request.Request(
                f"{base}/api/pause",
                data=b'{"note":"misconfig"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx503:
                urllib.request.urlopen(req503, timeout=3)
            self.assertEqual(ctx503.exception.code, 503)

            # 1) data/web.token olusturulduktan sonra yetkisiz POST -> 401, yetkisiz GET -> maskeli kod!
            tok = web.ensure_web_token()
            self.assertGreaterEqual(len(tok), 32)

            req401 = urllib.request.Request(
                f"{base}/api/cli",
                data=json.dumps({"args": ["status"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx401_init:
                urllib.request.urlopen(req401, timeout=3)
            self.assertEqual(ctx401_init.exception.code, 401)

            with urllib.request.urlopen(f"{base}/api/status", timeout=3) as resp:
                st_unauth = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(st_unauth["next_codes"][0]["code"], "********000001")

            req_st_auth = urllib.request.Request(
                f"{base}/api/status",
                headers={"X-HajjBot-Token": tok},
                method="GET",
            )
            with urllib.request.urlopen(req_st_auth, timeout=3) as resp:
                st_auth = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(st_auth["next_codes"][0]["code"], "WebTestCode00000000001")

            # 2) POST /api/cli hizli yol + Idempotency-Key tekrari + unsupported fallback 501
            req = urllib.request.Request(
                f"{base}/api/cli",
                data=json.dumps({"args": ["status"]}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-HajjBot-Token": tok,
                    "Idempotency-Key": "idem-test-001",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-HajjBot-Cli-Fast"), "1")
                self.assertIsNone(resp.headers.get("X-HajjBot-Idempotent-Replay"))
                st = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(st["total_groups"], 1)

            with urllib.request.urlopen(req, timeout=3) as resp2:
                self.assertEqual(resp2.status, 200)
                self.assertEqual(resp2.headers.get("X-HajjBot-Idempotent-Replay"), "1")

            req501 = urllib.request.Request(
                f"{base}/api/cli",
                data=json.dumps({"args": ["selftest"]}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-HajjBot-Token": tok,
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx501:
                urllib.request.urlopen(req501, timeout=3)
            self.assertEqual(ctx501.exception.code, 501)
            self.assertEqual(ctx501.exception.headers.get("X-HajjBot-Fallback"), "1")

            # 3) CSRF korumasi: dis Origin -> 403
            req_csrf = urllib.request.Request(
                f"{base}/api/pause",
                data=b'{"note":"evil"}',
                headers={
                    "Content-Type": "application/json",
                    "X-HajjBot-Token": tok,
                    "Origin": "https://evil.example.com",
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx403:
                urllib.request.urlopen(req_csrf, timeout=3)
            self.assertEqual(ctx403.exception.code, 403)

            # 4) Env override HAJJBOT_WEB_TOKEN + Bearer korumasi
            os.environ["HAJJBOT_WEB_TOKEN"] = "super-secret-test-token"
            req_unauth = urllib.request.Request(
                f"{base}/api/backup",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx401:
                urllib.request.urlopen(req_unauth, timeout=3)
            self.assertEqual(ctx401.exception.code, 401)

            req_auth = urllib.request.Request(
                f"{base}/api/backup",
                data=b'{"tag":"unit"}',
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer super-secret-test-token",
                },
                method="POST",
            )
            with urllib.request.urlopen(req_auth, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                bk = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(bk["ok"])
        finally:
            if old_tok is None:
                os.environ.pop("HAJJBOT_WEB_TOKEN", None)
            else:
                os.environ["HAJJBOT_WEB_TOKEN"] = old_tok
            httpd.shutdown()
            httpd.server_close()

    def test_browser_js_syntax_and_snapshot_helpers(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe bulunamadi")
        script = f"""
        const fs = require('fs');
        const h = require({json.dumps(str(PROJ_ROOT / 'browser' / 'wa_helpers.js'))});
        for (const p of [
          {json.dumps(str(PROJ_ROOT / 'browser' / 'join_flow.js'))},
          {json.dumps(str(PROJ_ROOT / 'scripts' / 'comptia_bridge_code.js'))}
        ]) {{
          const src = fs.readFileSync(p, 'utf8');
          new Function('return (async function(b, browse, tab, state) {{\\n' + src + '\\n}})');
        }}
        const snap = 'dialog\\nbutton "Request to join" [ref=e42]\\nbutton "Cancel" [ref=e43]';
        const st = h.parseSnapshotState(snap);
        const ref = h.findExactButtonRef(st, ['Join group', 'Request to join']);
        if (!st.pop || !ref || ref.ref !== 'e42') process.exit(2);
        if (!h.isEvalUnavailableError(new Error('ReferenceError: Unknown identifier eval'))) process.exit(3);
        console.log('JS_OK');
        """
        proc = subprocess.run(
            [str(node), "-e", script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("JS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
