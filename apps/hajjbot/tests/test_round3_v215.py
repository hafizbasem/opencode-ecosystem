# -*- coding: utf-8 -*-
"""Round 3 (HajjBot v2.15.0) — 9 Madde + EK MADDE kapsamli dogrulama testleri."""

import json
import os
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

PROJ_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJ_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _make_rgb_png(w, h, rgb=(1, 36, 86)):
    """Tek renk RGB PNG uretir (PowerShell mavi konsol ortusme testi icin)."""
    def _chunk(ctype, data):
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    r, g, b = rgb
    row = b"\x00" + bytes([r, g, b]) * w
    raw = row * h
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


class TestRound3V215(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix="hajjbot_r3_"))
        (self.tmpdir / "data").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "logs").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "reports").mkdir(parents=True, exist_ok=True)
        (self.tmpdir / "research").mkdir(parents=True, exist_ok=True)

        cfg = json.loads((PROJ_ROOT / "config.json").read_text(encoding="utf-8"))
        (self.tmpdir / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.tmpdir / "research" / "AGENT_TEMPLATE.md").write_text(
            (PROJ_ROOT / "research" / "AGENT_TEMPLATE.md").read_text(encoding="utf-8"), encoding="utf-8"
        )

        from hajjbot import agents, config, db

        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        config.ROOT = self.tmpdir
        config.reload_if_changed(force=True)
        self.conn = db.connect()
        db.init_db(self.conn)
        agents.ensure_agents(self.conn, force=True)

    def tearDown(self):
        from hajjbot import config

        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.CONFIG = self._orig_cfg

    def _add_group(self, code, status="pending_check", name="Hac 2027 Grubu", lang="tr", source="websearch"):
        now_s = datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds")
        self.conn.execute(
            "INSERT INTO groups(code,url,name,status,lang,region,source,hint,note,found_at,validated_at,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, "https://chat.whatsapp.com/" + code, name, status, lang, "TR", source, name, "", now_s, now_s, now_s, now_s),
        )
        self.conn.commit()

    # ------------------------------------------------- MADDE 1: BROWSE PROBE + DENETCI ALARM
    def test_m1_browse_probe_and_auditor_alarm(self):
        from hajjbot import agent_bus, browse_health

        fake_exe = self.tmpdir / "browse.exe"
        fake_exe.write_text("", encoding="utf-8")

        class _Proc:
            def __init__(self, rc, out, err=""):
                self.returncode = rc
                self.stdout = out
                self.stderr = err

        # Basarili probe (tabs new -> tabs close)
        with mock.patch("subprocess.run", side_effect=[_Proc(0, '{"tab":99001}'), _Proc(0, '{"closed":[99001]}')]):
            pr_ok = browse_health.probe_target_lifecycle(browse_exe=fake_exe)
        self.assertTrue(pr_ok["ok"])
        self.assertEqual(pr_ok["tab_created"], 99001)
        self.assertTrue(pr_ok["tab_closed"])

        # Basarisiz probe -> zombie_half_open + Denetci P0 alarm!
        with mock.patch("subprocess.run", return_value=_Proc(1, "", "browse extension is not connected")):
            pr_bad = browse_health.probe_target_lifecycle(browse_exe=fake_exe)
        self.assertFalse(pr_bad["ok"])
        hlth = {"ok": False, "state": "zombie_half_open", "active_targets": 12, "log": {"ms0_not_connected_since_connect": 5}}
        al = browse_health.notify_auditor_if_unhealthy(self.conn, hlth, probe=pr_bad, cooldown_minutes=15)
        self.assertTrue(al["routed"])
        self.assertIn("inbox:SUPERVIZOR", al["paths_delivered"])
        self.assertIn("wa_alerts_outbox", al["paths_delivered"])
        self.assertGreaterEqual(agent_bus.read_inbox("KOORDINATOR")["unread_count"], 1)

    # ------------------------------------------------- MADDE 2: TAB_LEASE TRY_ACQUIRE FAIL-FAST + HEALTH HB
    def test_m2_tab_lease_try_acquire_fail_fast_and_health_heartbeat(self):
        from hajjbot import tab_lease

        # 1) join try_acquire alir -> bridge try_acquire ASLA kuyruga girmez (fail-fast!)
        j = tab_lease.try_acquire(self.conn, "join", lease_seconds=120, purpose="join-test", tab_id=1001)
        self.assertTrue(j["acquired"])
        self.assertEqual(j["mode"], "fail_fast")
        self.assertTrue(j["must_check_acquired"])

        b = tab_lease.try_acquire(self.conn, "bridge", lease_seconds=90, purpose="bridge-test", tab_id=1001)
        self.assertFalse(b["acquired"])
        self.assertFalse(b["queued"])
        self.assertEqual(tab_lease.status(self.conn)["queue_length"], 0)

        # 2) eval_error gozlemi unhealthy_streak'i artirir ama tab_id_drift_count'i artirmaz; saglikli hb bunu sifirlar!
        tab_lease.observe_tab(self.conn, tab_id=1001, url="https://web.whatsapp.com/", state_hint="eval_error", observer="bridge", notify=False)
        st1 = tab_lease.status(self.conn)
        self.assertEqual(st1["baseline"]["state"], "eval_error")
        self.assertEqual(st1["baseline"]["unhealthy_streak"], 1)
        self.assertEqual(st1["baseline"]["tab_id_drift_count"], 0)

        hb = tab_lease.heartbeat(self.conn, "join", j["token"], lease_seconds=180, tab_id=1001, tab_state="ok", tab_url="https://web.whatsapp.com/")
        self.assertTrue(hb["ok"])
        st2 = tab_lease.status(self.conn)
        self.assertEqual(st2["baseline"]["state"], "ok")
        self.assertEqual(st2["baseline"]["unhealthy_streak"], 0)
        self.assertFalse(st2["baseline"]["qr_required"])

        # 3) Node.js live harness: join_flow & bridge try_acquire ile strict acquired===true zorunlulugu
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if node.exists():
            js = f"""
            const fs = require('fs');
            const joinSrc = fs.readFileSync({json.dumps(str(PROJ_ROOT / "browser" / "join_flow.js"))}, 'utf8');
            const bridgeSrc = fs.readFileSync({json.dumps(str(PROJ_ROOT / "scripts" / "comptia_bridge_code.js"))}, 'utf8');
            if (joinSrc.indexOf('action: "try_acquire"') < 0) process.exit(2);
            if (bridgeSrc.indexOf('action: "try_acquire"') < 0) process.exit(3);
            const runJoin = new Function('tools', 'return (async () => {{\\n' + joinSrc.replace('"__CODE_1__"', '"FailFastCode0000000001"') + '\\n}})();');
            (async () => {{
              const calls = [];
              const res = await runJoin({{
                shell: async () => ({{ output: '{{}}' }}),
                hajjbot: {{
                  hajjbot_tab_lease: async (a) => {{ calls.push(a); return {{ ok: true, acquired: false, queued: false, holder: 'bridge' }}; }}
                }},
                browse: {{
                  tabs: async () => ({{ tabs: [{{ tab: 777, group: 'wa-join', url: 'https://web.whatsapp.com/' }}] }}),
                  eval: async () => {{ throw new Error('SHOULD_NOT_EVAL_WHEN_LEASE_BUSY'); }},
                  navigate: async () => {{ throw new Error('FORBIDDEN_NAV'); }}
                }}
              }});
              if (!calls.some(c => c.action === 'try_acquire')) process.exit(4);
              if (!res[0] || String(res[0].res).indexOf('TAB_LEASE_BUSY:bridge') !== 0) process.exit(5);
              console.log('R3_M2_FAILFAST_OK');
            }})().catch(e => {{ console.error(e); process.exit(99); }});
            """
            p = subprocess.run([str(node), "-e", js], capture_output=True, text=True, timeout=15)
            self.assertEqual(p.returncode, 0, msg=p.stderr + p.stdout)
            self.assertIn("R3_M2_FAILFAST_OK", p.stdout)

    # ------------------------------------------------- MADDE 3: MCP EPOCH STALE CONNECTION GUARD
    def test_m3_mcp_epoch_stale_connection_detection(self):
        from hajjbot import mcp_server

        ep_file = self.tmpdir / "data" / "mcp_epoch.json"
        ep_file.write_text(json.dumps({"epoch": mcp_server._BOOT_EPOCH + 2, "reloaded_at": "2026-12-22T11:30:00+03:00"}), encoding="utf-8")
        rep = mcp_server.mcp_health_report(include_processes=False)
        self.assertTrue(rep["stale_mcp_connection"])
        self.assertEqual(rep["recommended_action"], "reload_mcp_or_cli_fallback")
        self.assertEqual(rep["current_epoch"], mcp_server._BOOT_EPOCH + 2)

        # hajjbot_status server_meta bunu dogrudan dondurmeli
        r_st = mcp_server.handle_message({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "hajjbot_status", "arguments": {"include_watchdog": False}}})
        st_payload = json.loads(r_st["result"]["content"][0]["text"])
        self.assertTrue(st_payload["server_meta"]["stale_mcp_connection"])

    # ------------------------------------------------- MADDE 4: SCREENSHOT POWERSHELL OCCLUSION + CAPTURE PLAN
    def test_m4_screenshot_powershell_occlusion_and_capture_plan(self):
        from hajjbot import screenshot_guard

        ps_img = self.tmpdir / "ps-occluded.png"
        ps_img.write_bytes(_make_rgb_png(320, 220, rgb=(1, 36, 86)))
        v = screenshot_guard.verify_screenshot(ps_img)
        self.assertFalse(v["ok"])
        self.assertIn("powershell_console_occlusion", v["reasons"])
        self.assertTrue(v["occlusion"]["powershell_blue_occlusion"])

        # desktop-guard.ps1 syntax + Test-WindowMatch (Test-WinMatch bug fix!)
        dg_txt = (PROJ_ROOT / "scripts" / "desktop-guard.ps1").read_text(encoding="utf-8")
        self.assertNotIn("Test-WinMatch ", dg_txt)
        self.assertIn("verified_foreground_after", dg_txt)
        self.assertIn("powershell_occlusion", dg_txt)

    # ------------------------------------------------- MADDE 5: BUS BUSY ALL LAYERS + MIGRATION STATUS
    def test_m5_agent_bus_busy_all_layers_and_migration_status(self):
        from hajjbot import agent_bus, agents, tab_lease

        # bridge tab_lease tutarken KOPRU'ye mesaj deferred_until_turn_end=True olmali!
        tl = tab_lease.try_acquire(self.conn, "bridge", lease_seconds=90, purpose="sending")
        self.assertTrue(tl["acquired"])
        r_bridge = agent_bus.post_message(
            "KOORDINATOR", "ses_k123456", "Durum notu", tag="BILGI", target="KOPRU", conn=self.conn
        )
        self.assertTrue(r_bridge["inbox"]["deferred_until_turn_end"])

        # research-* kilidi aktifken ARASTIRMA'ya mesaj deferred_until_turn_end=True olmali!
        cl = agents.acquire(self.conn, "research-tr-hac-umre", task="test")
        self.assertTrue(cl["claimed"])
        r_res = agent_bus.post_message(
            "KOORDINATOR", "ses_k123456", "429 notu", tag="BILGI", target="ARASTIRMA", conn=self.conn
        )
        self.assertTrue(r_res["inbox"]["deferred_until_turn_end"])

        # migration_status bus.jsonl tek-kaynak denetimini raporlamali
        ms = agent_bus.migration_status()
        self.assertTrue(ms["ok"])
        self.assertGreaterEqual(ms["bus_records"], 2)
        self.assertEqual(ms["direct_untracked_lines"], 0)
        self.assertGreaterEqual(len(ms["retirement_plan"]), 3)

    # ------------------------------------------------- MADDE 6: DENETCI EARLY SLA + JOIN STALL
    def test_m6_early_outbox_critical_sla_and_join_attempt_stall(self):
        from hajjbot import comptia, db, watchdog

        self._add_group("JoinStallCode000000001", status="pending_check", name="Hac 2027")
        old_att = (datetime.now(timezone(timedelta(hours=3))) - timedelta(minutes=75)).isoformat(timespec="seconds")
        db.set_state(self.conn, "last_attempt_at", old_att)
        self.conn.commit()

        # 65 dk eski celebrations mesaji -> critical_breach=True -> Watchdog P0!
        old_msg = (datetime.now(timezone(timedelta(hours=3))) - timedelta(minutes=65)).isoformat(timespec="seconds")
        (self.tmpdir / "logs" / "comptia_outbox.json").write_text(
            json.dumps([{"id": "m1", "channel": "celebrations", "kind": "celebration", "text": "x", "created_at": old_msg}]),
            encoding="utf-8",
        )
        sla = comptia.outbox_sla_stats()
        self.assertTrue(sla["critical_breach"])
        self.assertTrue(sla["celebrations_sla_breach"])

        with mock.patch.dict(os.environ, {"HAJJBOT_DISABLE_LIVE_BROWSE_HEAL": "1"}):
            wd = watchdog.check_health(self.conn)
        by_code = {i["code"]: i for i in wd["issues"]}
        self.assertIn("join_attempt_stall", by_code)
        self.assertEqual(by_code["join_attempt_stall"]["severity"], "P0")
        self.assertIn("outbox_command_sla_breach", by_code)
        self.assertEqual(by_code["outbox_command_sla_breach"]["severity"], "P0")

    # ------------------------------------------------- MADDE 7 & 8: JOIN UNHEALTHY SKIP + PROMPT INJECTION + BACKPRESSURE
    def test_m7_m8_join_unhealthy_skip_prompt_injection_and_backpressure(self):
        from hajjbot import agents, efficiency, research, tab_lease

        # 1) wa-join sekmesi eval_error -> should_skip_join_turn skip=True!
        tab_lease.observe_tab(self.conn, tab_id=1587444046, url="https://web.whatsapp.com/", state_hint="eval_error", observer="bridge", notify=False)
        jg = efficiency.should_skip_join_turn(self.conn, check_browse=False)
        self.assertTrue(jg["skip"])
        self.assertEqual(jg["reason"], "wa_tab_unhealthy:eval_error")

        # 2) Multi-source finish_agent: websearch 429 + brave 429 + google captcha ayri ayri kaydedilmeli!
        for _ in range(3):
            agents.finish_agent(self.conn, "research-tr-hac-umre", status="done", summary="0 kod, websearch 429, brave 429, google captcha", force=True)
        sh = efficiency.get_source_health(self.conn)
        self.assertIn("websearch", sh["blocked_sources"])
        self.assertIn("brave", sh["blocked_sources"])
        self.assertIn("google", sh["blocked_sources"])
        # Temiz kaynaklar (ecosia/startpage/duckduckgo vb.) onerilmeli!
        self.assertTrue(any(s in sh["recommended"] for s in ("ecosia", "startpage", "duckduckgo")))

        # 3) render_agent_prompt canli soguma + temiz kaynaklari prompt'a ENJEKTE etmeli!
        prompt = research.render_agent_prompt("tr-hac-umre", conn=self.conn)
        self.assertIn("CANLI KAYNAK SAGLIGI & ROTASYON", prompt)
        self.assertIn("websearch", prompt)
        self.assertIn("KUYRUK/429 GERI-BASINCI AKTIF", prompt)

        # 4) Backpressure & source diversity
        bp = efficiency.research_backpressure_status(self.conn)
        self.assertTrue(bp["throttled"])
        self.assertEqual(bp["recommended_concurrency"], 1)

        self._add_group("SrcDivCode000000000001", status="joined", source="google")
        self._add_group("SrcDivCode000000000002", status="pending_check", source="facebook")
        div = efficiency.source_diversity_report(self.conn)
        self.assertEqual(div["grand_total"], 2)
        self.assertEqual(div["search_engines_pct"], 50.0)
        self.assertEqual(div["social_platforms_pct"], 50.0)
        q = efficiency.live_source_quality_stats(self.conn)
        self.assertTrue(q["ok"])

    # ------------------------------------------------- EK MADDE & MADDE 9: /api/status VERSION + BACKUP VERIFY + CHILD GROWTH
    def test_m9_and_ek_madde_api_status_version_and_backup_verify(self):
        from hajjbot import maintenance, web

        bk = maintenance.backup_db(self.conn, tag="r3test")
        self.assertTrue(bk["ok"])
        hyg = maintenance.db_hygiene_report(self.conn)
        self.assertTrue(hyg["latest_backup"]["ok"])
        self.assertEqual(hyg["latest_backup"]["quick_check"], "ok")

        tok = web.ensure_web_token()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            for ep in ("/api/status", "/api/stats", "/api/agents", "/api/fleet"):
                req = urllib.request.Request(f"http://127.0.0.1:{port}{ep}", headers={"X-HajjBot-Token": tok})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                    from hajjbot import __version__ as _hb_ver
                    self.assertEqual(body.get("version"), _hb_ver, msg=f"{ep} missing/wrong version")
            req2 = urllib.request.Request(f"http://127.0.0.1:{port}/api/mcp-health", headers={"X-HajjBot-Token": tok})
            with urllib.request.urlopen(req2, timeout=5) as resp2:
                self.assertEqual(resp2.status, 200)
                b2 = json.loads(resp2.read().decode("utf-8"))
                self.assertIn("boot_epoch", b2)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
