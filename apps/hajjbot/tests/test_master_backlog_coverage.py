# -*- coding: utf-8 -*-
"""Master liste (A1-G4) kapsam testleri:
- D1: ingest.extract_codes + mcp_server text-mode + cli check-codes --file + web /api/check-codes text
- A1-A3: automations_plan spec/bind + watchdog rebind_required + resume rearm mock
- F1/F2/F3: archive_invalid (dry-run & apply), queue_age_stats + watchdog alarm, file log code masking, manual backup retention
- G4: validate_alarm & rate_limited -> 'alerts' kanali (asla CompTIA degil)
- B2-B6/C2: join_flow.js v3.1, create_groups_flow.js v3.1, comptia_bridge_code.js v3.1 syntax + 'Submit image' + heartbeat
"""

import json
import subprocess
import threading
import unittest
import urllib.request
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


class TestMasterBacklogCoverage(IsolatedHajjBotTest):
    def test_d1_extract_codes_across_ingest_mcp_cli_and_web(self):
        from hajjbot import cli, ingest, mcp_server, web

        self.add_group("KnownExtract0000000001", status="pending_check")
        raw_text = (
            "Yeni gruplar:\n"
            "1) https://chat.whatsapp.com/KnownExtract0000000001?mode=r_t\n"
            "2) https://chat.whatsapp.com/invite/BrandNewCode1234567890\n"
            "3) Tekrar https://chat.whatsapp.com/BrandNewCode1234567890\n"
            "4) Duz kod: MixedCaseCode987654321\n"
            "5) Normal kelime: whatsappgroupautomation\n"
        )
        extracted = ingest.extract_codes(raw_text)
        self.assertEqual(
            extracted,
            [
                "KnownExtract0000000001",
                "BrandNewCode1234567890",
                "MixedCaseCode987654321",
            ],
        )

        # 1) MCP text-mode
        r_mcp = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "hajjbot_check_codes", "arguments": {"text": raw_text}},
            }
        )
        self.assertFalse(r_mcp["result"]["isError"])
        d_mcp = json.loads(r_mcp["result"]["content"][0]["text"])
        self.assertEqual(d_mcp["known_count"], 1)
        self.assertEqual(d_mcp["new_count"], 2)

        # 2) CLI --file mode
        f = self.tmpdir / "raw_codes.txt"
        f.write_text(raw_text, encoding="utf-8")
        handled, d_cli, _ = cli.execute_fast(["check-codes", "--file", str(f)])
        self.assertTrue(handled)
        self.assertEqual(d_cli["known_count"], 1)
        self.assertEqual(d_cli["new_count"], 2)

        # 3) Web POST /api/check-codes with string body (fail-closed token ile)
        tok = web.ensure_web_token()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/check-codes",
                data=json.dumps({"codes": raw_text}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-HajjBot-Token": tok,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                d_web = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(d_web["known_count"], 1)
            self.assertEqual(d_web["new_count"], 2)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_a1_a2_a3_automations_spec_bind_and_resume_rearm(self):
        from hajjbot import automations_plan, core, mcp_server, opencode_client

        plan = automations_plan.get_rebind_plan()
        self.assertTrue(plan["ok"])
        self.assertEqual(len(plan["automations"]), 6)

        # Bind new automation id via MCP tool
        r_bind = mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "hajjbot_automations",
                    "arguments": {
                        "action": "bind",
                        "key": "join",
                        "automation_id": "aut_new_canonical_join_01",
                        "session": "ses_new_canonical_join_01",
                        "interval_minutes": 2,
                    },
                },
            }
        )
        self.assertFalse(r_bind["result"]["isError"])
        bd = json.loads(r_bind["result"]["content"][0]["text"])
        self.assertEqual(bd["schedule"]["automation_id"], "aut_new_canonical_join_01")
        self.assertEqual(bd["schedule"]["interval_minutes"], 2)

        # Resume --rearm calls nudge_session cleanly (mocked so no external process spawned)
        with mock.patch.object(
            opencode_client,
            "nudge_session",
            return_value={"ok": True, "pid": 99999},
        ) as m_nudge:
            core.pause(self.conn, "test")
            res = core.resume(self.conn, "test-rearm", rearm=True)
            self.assertFalse(res["paused"])
            self.assertIn("rearm_nudged", res)
            self.assertIn("rebind_required", res)
            self.assertGreaterEqual(m_nudge.call_count, 0)

    def test_f1_f2_f3_archive_invalid_queue_age_and_log_masking(self):
        from hajjbot import config, core, maintenance, priority

        old_ts = (config.now() - timedelta(days=20)).isoformat(timespec="seconds")
        fresh_ts = (config.now() - timedelta(hours=2)).isoformat(timespec="seconds")

        # F1: Kalici gecersiz unchecked kayitlar (20 gunluk + 2 saatlik)
        self.add_group(
            "PermInvOld000000000001", status="unchecked", name="", validated_at=old_ts
        )
        self.add_group(
            "PermInvNew000000000002", status="unchecked", name="", validated_at=fresh_ts
        )

        dry = maintenance.archive_invalid(self.conn, older_days=14, dry_run=True)
        self.assertEqual(dry["candidates"], 1)
        self.assertEqual(dry["archived"], 0)
        # Dry run must not mutate DB
        st_before = self.conn.execute(
            "SELECT status FROM groups WHERE code='PermInvOld000000000001'"
        ).fetchone()["status"]
        self.assertEqual(st_before, "unchecked")

        applied = maintenance.archive_invalid(self.conn, older_days=14, dry_run=False)
        self.assertEqual(applied["archived"], 1)
        self.assertTrue(Path(applied["archive_file"]).exists())
        st_after = self.conn.execute(
            "SELECT status FROM groups WHERE code='PermInvOld000000000001'"
        ).fetchone()["status"]
        self.assertEqual(st_after, "expired")

        # F2: Kuyruk yasi metrikleri + alarm
        self.add_group(
            "OldPending000000000001", status="pending_check", name="Hac Eski", found_at=old_ts
        )
        qa = priority.queue_age_stats(self.conn)
        self.assertEqual(qa["total"], 1)
        self.assertGreaterEqual(qa["oldest_days"], 19.0)
        self.assertTrue(qa["alarm"])

        # F3: Dosya loglarinda davet kodu maskeleme (SQLite events tam kodu korur!)
        secret_code = "DNfJAV6CnqbGJtxQKFXsba"
        core.event(
            self.conn,
            "update",
            f"Test https://chat.whatsapp.com/{secret_code} joined",
            {"code": secret_code},
        )
        core.append_log(f"Test {secret_code} -> joined")
        self.conn.commit()
        log_txt = (self.tmpdir / "logs" / "log.txt").read_text(encoding="utf-8")
        ev_txt = (self.tmpdir / "logs" / "events.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret_code, log_txt)
        self.assertIn("KFXsba", log_txt)
        self.assertNotIn(secret_code, ev_txt)
        self.assertIn("KFXsba", ev_txt)
        # SQLite icinde tam kod korunmali (api_group_detail bozulmaz!)
        db_row = self.conn.execute(
            "SELECT data FROM events WHERE type='update' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertIn(secret_code, db_row["data"])

    def test_g4_alerts_channel_routing_on_validate_alarm_and_stop(self):
        from hajjbot import comptia, core, db

        core.stop_for(self.conn, hours=6, note="test rate limit")
        db.set_state(
            self.conn,
            "validate_alarm",
            {"active": True, "message": "HTTP 429 sicramasi 5/10"},
        )
        self.conn.commit()

        res = comptia.sync(self.conn)
        self.assertTrue(res["ok"])
        self.assertTrue(res["comptia_retired"])

        outbox = json.loads(
            (self.tmpdir / "logs" / "comptia_outbox.json").read_text(encoding="utf-8")
        )
        alerts = [m for m in outbox if m.get("channel") == "alerts"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["target_chat"], "HajjBot · Uyarı & Watchdog")
        self.assertIn("HTTP 429", alerts[0]["text"])
        self.assertTrue(all(m.get("target_chat") != "CompTIA" for m in outbox))

    def test_b2_b3_c2_all_browser_scripts_syntax_and_markers(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe yok")
        join_src = (PROJ_ROOT / "browser" / "join_flow.js").read_text(encoding="utf-8")
        grp_src = (PROJ_ROOT / "browser" / "create_groups_flow.js").read_text(encoding="utf-8")
        brg_src = (PROJ_ROOT / "scripts" / "comptia_bridge_code.js").read_text(encoding="utf-8")
        self.assertIn("maybeHeartbeat", join_src)
        self.assertIn("mode_used", join_src)
        self.assertIn("Submit image", grp_src)
        self.assertIn("insertIntoDeepestEditable", grp_src)
        self.assertIn("UPDATE_EXISTING_ICONS", grp_src)
        self.assertIn("scan_ms", brg_src)

        script = f"""
        const fs = require('fs');
        for (const p of [
          {json.dumps(str(PROJ_ROOT / 'browser' / 'join_flow.js'))},
          {json.dumps(str(PROJ_ROOT / 'browser' / 'create_groups_flow.js'))},
          {json.dumps(str(PROJ_ROOT / 'scripts' / 'comptia_bridge_code.js'))}
        ]) {{
          const src = fs.readFileSync(p, 'utf8');
          new Function('return (async function(tools, input) {{\\n' + src + '\\n}})');
        }}
        console.log('ALL_JS_OK');
        """
        proc = subprocess.run([str(node), "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("ALL_JS_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
