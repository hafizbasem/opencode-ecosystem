# -*- coding: utf-8 -*-
"""Komple Sorun Paketi (22 Ara 2026) v2.14.0 uctan uca testleri (8 baslik + Node.js canli akis harness)."""

import json
import sqlite3
import struct
import subprocess
import time
import unittest
import zlib
from datetime import timedelta
from pathlib import Path

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


def _make_png_bytes(width=320, height=220, gradient=True):
    """Test icin gecerli (veya tek-renk bos) PNG baytlari uretir."""
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        for x in range(width):
            if gradient:
                raw_rows.extend(((x * 7 + y * 3) % 256, (y * 5) % 256, (x * 11) % 256))
            else:
                raw_rows.extend((12, 12, 12))

    def chunk(ctype, data):
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=1)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


class TestKomplePaketV214(IsolatedHajjBotTest):
    # ------------------------------------------------------------ 1) ILETISIM
    def test_1_chat_integrity_auto_recovery_and_multipath_p0_alarm(self):
        from hajjbot import agent_bus, comptia, watchdog

        # 2 mesaj yaz -> integrity ok
        agent_bus.post_message("DENETCI", "ses_d63a02f6effeU79vfp0SCCxItY", "Ilk gozlem satiri", tag="GOZLEM", conn=self.conn)
        agent_bus.post_message("JOIN", "ses_d63f60c9affeyvvQLgrXgWwLQp", "Ikinci gozlem satiri", tag="GOZLEM", conn=self.conn)
        i0 = agent_bus.verify_chat_integrity()
        self.assertTrue(i0["ok"])
        self.assertFalse(i0["truncated"])

        # Dis arac sohbet dosyasini yanlislikla uzerine yazip bosaltsin!
        chat_p = self.tmpdir / "logs" / "ajan-sohbet" / "opencode-ici-sohbet.md"
        chat_p.write_text("# Yanlislikla sifirlandi\n", encoding="utf-8")

        i1 = agent_bus.verify_chat_integrity()
        self.assertFalse(i1["ok"])
        self.assertTrue(i1["truncated"])
        self.assertGreaterEqual(i1["missing_bus_lines"], 2)

        # Watchdog bunu P0 chat_log_integrity_violation olarak yakalamali!
        wd = watchdog.check_health(self.conn)
        codes = [x["code"] for x in wd["issues"]]
        self.assertIn("chat_log_integrity_violation", codes)

        # watchdog.heal() silinen satirlari otomatik kurtarmali!
        hl = watchdog.heal(self.conn, rearm=False)
        self.assertGreaterEqual(hl["self_recovery"]["chat_lines_restored"], 2)
        md_after = chat_p.read_text(encoding="utf-8")
        self.assertIn("Ilk gozlem satiri", md_after)
        self.assertIn("Ikinci gozlem satiri", md_after)
        self.assertTrue(agent_bus.verify_chat_integrity()["ok"])

        # Cok-yollu P0 alarm: sohbet + KOORDINATOR + SUPERVIZOR + alarms-active.json + WA alerts
        al = agent_bus.route_alarm(
            self.conn,
            "DENETCI",
            "ses_d63a02f6effeU79vfp0SCCxItY",
            "Cok yollu P0 testi",
            evidence="relay down",
            severity="P0",
        )
        self.assertTrue(al["routed"])
        self.assertIn("inbox:KOORDINATOR", al["paths_delivered"])
        self.assertIn("inbox:SUPERVIZOR", al["paths_delivered"])
        self.assertIn("alarms_active_json", al["paths_delivered"])
        self.assertIn("wa_alerts_outbox", al["paths_delivered"])
        self.assertGreaterEqual(len(agent_bus.read_active_alarms()), 1)
        self.assertGreaterEqual(agent_bus.read_inbox("SUPERVIZOR")["unread_count"], 1)

        # Outbox & Komut SLA testi
        sla = comptia.outbox_sla_stats()
        self.assertGreaterEqual(sla["outbox_total"], 1)

    # ------------------------------------------------------------ 2) YASAM DONGUSU
    def test_2_role_contracts_pin_tool_child_session_audit_and_stale_loop_detection(self):
        from hajjbot import identities, watchdog

        # Denetci vs Supervizor net rol sinirlari
        self.assertTrue(identities.ROLE_CONTRACTS["DENETCI"]["can_heal"])
        self.assertFalse(identities.ROLE_CONTRACTS["SUPERVIZOR"]["can_heal"])
        self.assertFalse(identities.ROLE_CONTRACTS["DENETCI"]["can_touch_wa_tab"])
        self.assertFalse(identities.ROLE_CONTRACTS["SUPERVIZOR"]["can_touch_wa_tab"])

        # Pin / Unpin araci
        u1 = identities.set_session_pin("TEMIZLIK", protected=False)
        self.assertTrue(u1["ok"])
        self.assertFalse(u1["protected"])
        p1 = identities.set_session_pin("TEMIZLIK", protected=True)
        self.assertTrue(p1["ok"])
        self.assertTrue(p1["protected"])

        # 5 adet eski + 1 adet mesgul cocuk oturum denetimi
        mock_db = self.tmpdir / "mock_child_opencode.db"
        now_ms = int(time.time() * 1000)
        old_ms = now_ms - 24 * 3600 * 1000
        c = sqlite3.connect(str(mock_db))
        c.execute(
            "CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT, title TEXT, directory TEXT, "
            "time_created INTEGER, time_updated INTEGER, time_busy INTEGER, time_idle INTEGER, time_archived INTEGER)"
        )
        c.execute(
            "INSERT INTO session_v2 VALUES ('ses_d66faab96ffeE81PWuCHl0tN2U', NULL, 'Koordinator #l0tN2U', 'C:/COMPUTERUSEAGENT', ?, ?, 0, ?, NULL)",
            (old_ms, now_ms, now_ms),
        )
        for i in range(5):
            c.execute(
                "INSERT INTO session_v2 VALUES (?, 'ses_d66faab96ffeE81PWuCHl0tN2U', ?, 'C:/COMPUTERUSEAGENT', ?, ?, 0, ?, NULL)",
                (f"ses_oldchild00000000000000000{i}", f"Alt gorev {i}", old_ms, old_ms, old_ms),
            )
        # Mesgul cocuk oturum -> ASLA temizlik adayi olmamali
        c.execute(
            "INSERT INTO session_v2 VALUES ('ses_busychild00000000000000009', 'ses_d66faab96ffeE81PWuCHl0tN2U', 'Aktif alt', 'C:/COMPUTERUSEAGENT', ?, ?, ?, ?, NULL)",
            (old_ms, old_ms, now_ms, old_ms),
        )
        c.commit()
        c.close()

        audit = identities.session_lifecycle_audit(db_path=mock_db, stale_hours=48.0, child_stale_hours=12.0)
        self.assertEqual(audit["child_count"], 6)
        self.assertEqual(audit["child_archive_candidates_count"], 5)
        cl = identities.cleanup_stale_sessions(db_path=mock_db, include_children=True, child_stale_hours=12.0, apply=False)
        self.assertEqual(cl["candidates"], 5)
        self.assertTrue(cl["dry_run"])

        # Watchdog: bayat supervisor_loop (25 dk) + 3 ardisik eval_error flap serisi tespiti
        sup_log = self.tmpdir / "logs" / "coordinator-supervisor.log"
        sup_log.write_text("2026-12-22 old supervisor tick\n", encoding="utf-8")
        old_t = time.time() - 1500
        import os
        os.utime(sup_log, (old_t, old_t))
        br_log = self.tmpdir / "logs" / "bridge-dongu.log"
        br_log.write_text(
            "2026-12-22T07:01Z sent=0 skip=eval_error_no_reload\n"
            "2026-12-22T07:02Z sent=0 skip=eval_error_no_reload\n"
            "2026-12-22T07:03Z sent=0 skip=browser_disconnected\n",
            encoding="utf-8",
        )
        wd = watchdog.check_health(self.conn)
        codes = [x["code"] for x in wd["issues"]]
        self.assertIn("stale_detached_loop", codes)
        self.assertIn("browse_relay_flap_streak", codes)
        self.assertEqual(wd["browse_flap_streak"], 3)

    # ------------------------------------------------------------ 4) KALITE & 429 ROTASYON
    def test_4_off_topic_webinar_blocked_in_claim_and_429_rotates_research_engine(self):
        from hajjbot import agents, core, efficiency, research

        # Webinar / crypto adaylari join kalite kapisinda VE priority.select_candidates'ta elenmeli!
        self.add_group("WebinarSpam00000000001", status="pending_check", name="Hajj Free Webinar Zoom Class", lang="tr")
        self.add_group("ForexSpam0000000000002", status="pending_check", name="Forex Trading Signals VIP", lang="tr")
        self.add_group("ValidUmre0000000000003", status="pending_check", name="2027 Umre Kafile Istanbul", lang="tr")

        g_web = efficiency.check_join_quality_gate({"code": "WebinarSpam00000000001", "name": "Hajj Free Webinar Zoom Class"})
        self.assertFalse(g_web["passed"])
        self.assertIn("off_topic_blocked", g_web["reason"])

        cands = core.next_candidates(self.conn, limit=5)
        cand_codes = [c["code"] for c in cands]
        self.assertEqual(cand_codes, ["ValidUmre0000000000003"])

        # 3 ardisik Google 429 -> research.take_batch google'i arka plana atip websearch recetelerini secmeli!
        for _ in range(3):
            c = agents.acquire(self.conn, "research-tr-hac-umre", task="test")
            self.assertTrue(c["claimed"])
            agents.finish_agent(self.conn, "research-tr-hac-umre", token=c["token"], status="done", summary="google HTTP 429 rate limit")

        batch = research.take_batch(self.conn, count=3, pack="tr-hac-umre")
        self.assertIn("google", batch["blocked_engines_avoided"])
        self.assertTrue(all(it["engine"] != "google" for it in batch["items"]))

    # ------------------------------------------------------------ 5) KONUSMA / IMZA KILIDI / DURTME / STANDUP
    def test_5_agents_chat_signature_lock_nudge_standup_and_turn_end_inbox(self):
        from hajjbot import agent_bus, agents, comptia

        # Imzasiz agents_chat mesaji teknik olarak reddedilmeli!
        with self.assertRaises(ValueError):
            comptia.queue_message("imzasiz serbest mesaj", kind="agents_chat", channel="agents_chat")

        # sender_role + session_id verilirse otomatik [ROL #kisaID] damgalanmali
        ok_msg = comptia.queue_message(
            "merhaba filo",
            kind="agents_chat",
            channel="agents_chat",
            sender_role="JOIN",
            session_id="ses_d63f60c9affeyvvQLgrXgWwLQp",
        )
        self.assertTrue(ok_msg["text"].startswith("[JOIN #gWwLQp] "))

        # Aktif validate ajani varken [DURTME] turu bolmemeli (deferred_until_turn_end=True) ve finish_agent donusunde gorunmeli!
        cl = agents.acquire(self.conn, "validate", task="dogrulama")
        self.assertTrue(cl["claimed"])
        nd1 = agent_bus.nudge_agent(
            self.conn, "DENETCI", "ses_d63a02f6effeU79vfp0SCCxItY", "VALIDATE", "kuyruk kontrolu", cooldown_minutes=15
        )
        self.assertTrue(nd1["nudged"])
        self.assertTrue(nd1["deferred_until_turn_end"])
        # Cooldown icinde tekrar durtme baskilanmali
        nd2 = agent_bus.nudge_agent(
            self.conn, "DENETCI", "ses_d63a02f6effeU79vfp0SCCxItY", "VALIDATE", "tekrar", cooldown_minutes=15
        )
        self.assertFalse(nd2["nudged"])
        self.assertTrue(nd2["suppressed"])

        fin = agents.finish_agent(self.conn, "validate", token=cl["token"], status="done", summary="bitti")
        self.assertEqual(fin["pending_inbox_count"], 1)

        # Gunluk standup: ilk cagri yazar, ayni gun ikinci cagri dedupe eder
        st1 = agent_bus.daily_standup(self.conn)
        self.assertTrue(st1["posted"])
        st2 = agent_bus.daily_standup(self.conn)
        self.assertFalse(st2["posted"])
        self.assertEqual(st2["reason"], "already_posted_today")

    # ------------------------------------------------------------ 6) SCREENSHOT GUARD & 8) DB HYGIENE
    def test_6_and_8_screenshot_guard_and_db_hygiene_prune(self):
        from hajjbot import maintenance, screenshot_guard

        sdir = self.tmpdir / "shots"
        sdir.mkdir(parents=True, exist_ok=True)
        good_p = sdir / "01-l0tN2U.png"
        dup_p = sdir / "02-gWwLQp.png"
        blank_p = sdir / "03-blank.png"
        good_bytes = _make_png_bytes(320, 220, gradient=True)
        good_p.write_bytes(good_bytes)
        dup_p.write_bytes(good_bytes)  # kopya hash yakalanmali!
        blank_p.write_bytes(_make_png_bytes(320, 220, gradient=False))  # tek-renk bos kare yakalanmali!

        v_good = screenshot_guard.verify_screenshot(good_p)
        self.assertTrue(v_good["ok"], msg=v_good)
        v_blank = screenshot_guard.verify_screenshot(blank_p)
        self.assertFalse(v_blank["ok"])
        self.assertIn("blank_or_uniform_frame", v_blank["reasons"])

        aud = screenshot_guard.audit_directory(sdir, expected_prefixes=["01-", "02-", "04-"])
        self.assertFalse(aud["ok"])
        self.assertEqual(aud["failed_count"], 1)
        self.assertEqual(len(aud["duplicate_groups"]), 1)
        self.assertEqual(aud["missing_slots"], ["04-"])

        # DB hygiene & telemetri budama (groups tablosuna ASLA dokunmaz!)
        self.add_group("KeepGroupCode000000001", status="joined", name="Hac Korunan")
        for i in range(15):
            self.conn.execute("INSERT INTO events(ts,type,message,data) VALUES('2026-12-22','t','m','{}')")
        self.conn.commit()
        hyg = maintenance.db_hygiene_report(self.conn)
        self.assertTrue(hyg["ok"])
        self.assertEqual(hyg["tables"]["groups"], 1)
        pr = maintenance.prune_old_telemetry(self.conn, keep_events=5, keep_runs=5, dry_run=False)
        self.assertGreaterEqual(pr["events_deleted"], 10)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0], 1)

    # ------------------------------------------------------------ 7) WA FLOWS LIVE NODE.JS HARNESS
    def test_7_wa_flows_live_node_harness_tab_lease_observe_and_turkish_fold(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe bulunamadi")

        script = f"""
        const fs = require('fs');
        const h = require({json.dumps(str(PROJ_ROOT / "browser" / "wa_helpers.js"))});

        // 1) Turkce/ortanokta (celebrations row_not_found 199 tekrar) eslesme + substring korumasi
        if (!h.matchChatTitle('HajjBot · Katılımlar', ['HajjBot · Katılımlar'])) process.exit(2);
        if (!h.matchChatTitle('HajjBot - Katilimlar', ['HajjBot · Katılımlar'])) process.exit(3);
        if (!h.matchChatTitle('HajjBot · KATILIMLAR', ['HajjBot Katilimlar'])) process.exit(4);
        if (h.matchChatTitle('LinkedIn Group', ['LINK'])) process.exit(5);

        const bridgeSrc = fs.readFileSync({json.dumps(str(PROJ_ROOT / "scripts" / "comptia_bridge_code.js"))}, 'utf8');
        const joinSrc = fs.readFileSync({json.dumps(str(PROJ_ROOT / "browser" / "join_flow.js"))}, 'utf8');
        const createSrc = fs.readFileSync({json.dumps(str(PROJ_ROOT / "browser" / "create_groups_flow.js"))}, 'utf8');

        const runBridge = new Function('tools', 'input', 'return (async () => {{\\n' + bridgeSrc + '\\n}})();');
        const runJoin = new Function('tools', 'return (async () => {{\\n' + joinSrc.replace('"__CODE_1__"', '"TestInviteCode00000001"') + '\\n}})();');

        (async () => {{
          // Senaryo A: WA sekmesi YOK ama tarayici bagli -> bridge ASLA navigate cagirmaz, tab_lease observe(missing) cagirir!
          let navCalls = 0;
          const observed = [];
          const mockToolsA = {{
            shell: async () => ({{ output: '{{"ok":true,"lock_active":false}}' }}),
            read: async () => ({{ content: '{{}}' }}),
            write: async () => true,
            hajjbot: {{
              hajjbot_tab_lease: async (a) => {{ observed.push(a); return {{ ok: true, acquired: true, token: 't1', locked: false }}; }}
            }},
            browse: {{
              status: async () => ({{ connected: true }}),
              tabs: async () => ({{ tabs: [] }}),
              navigate: async () => {{ navCalls++; throw new Error('FORBIDDEN_NAV'); }},
              eval: async () => ({{ value: '{{}}' }}),
              wait_for: async () => {{}},
              click: async () => {{}},
              press: async () => {{}}
            }}
          }};
          const resA = await runBridge(mockToolsA, {{ now: '2026-12-22T10:50:00Z' }});
          if (navCalls !== 0) process.exit(10);
          if (!resA || !resA.state || resA.state.skip !== 'no_wa_tab_notify_coordinator') process.exit(11);
          if (!observed.some(x => x.action === 'observe' && x.state === 'missing')) process.exit(12);

          // Senaryo B: WA sekmesi var ama tab_lease baska ajanda (join) -> bridge guvenli cikar, eval bile calistirmaz!
          let evalCallsB = 0;
          const mockToolsB = Object.assign({{}}, mockToolsA, {{
            hajjbot: {{
              hajjbot_tab_lease: async (a) => ({{ ok: true, locked: true, owner: 'join' }})
            }},
            browse: Object.assign({{}}, mockToolsA.browse, {{
              tabs: async () => ({{ tabs: [{{ tab: 1587443267, group: 'wa-join', url: 'https://web.whatsapp.com/' }}] }}),
              eval: async () => {{ evalCallsB++; return {{ value: '{{}}' }}; }}
            }})
          }});
          const resB = await runBridge(mockToolsB, {{ now: '2026-12-22T10:51:00Z' }});
          if (evalCallsB !== 0) process.exit(13);
          if (resB.state.tab_lease_busy !== 'join') process.exit(14);

          // Senaryo C: join_flow.js WA sekmesi yokken navigate YAPMAZ, NO_WA_TAB_NO_RECREATE doner!
          const shellCallsC = [];
          const mockToolsC = {{
            shell: async (o) => {{ shellCallsC.push(o.command || ''); return {{ output: 'OK' }}; }},
            browse: {{
              status: async () => ({{ connected: true }}),
              tabs: async () => ({{ tabs: [] }}),
              navigate: async () => {{ navCalls++; throw new Error('FORBIDDEN_NAV'); }},
              eval: async () => ({{ value: '{{}}' }}),
              wait_for: async () => {{}}
            }}
          }};
          const resC = await runJoin(mockToolsC);
          if (navCalls !== 0) process.exit(15);
          if (!Array.isArray(resC) || !resC[0] || resC[0].res !== 'NO_WA_TAB_NO_RECREATE') process.exit(16);
          if (!shellCallsC.some(c => c.indexOf('tab-lease') >= 0 && c.indexOf('missing') >= 0)) process.exit(17);

          // Senaryo D: create_groups_flow.js lease acquire + release + 0 navigate icermeli
          if (createSrc.indexOf('hajjbot_tab_lease') < 0 || createSrc.indexOf('releaseCreateLease') < 0) process.exit(18);

          console.log('KOMPLE_V214_JS_HARNESS_OK');
        }})().catch(e => {{ console.error(e); process.exit(99); }});
        """
        proc = subprocess.run([str(node), "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("KOMPLE_V214_JS_HARNESS_OK", proc.stdout)

    # ------------------------------------------------------------ 9) EK MADDE: BROWSE ZOMBI WS + CHROME POLICY
    def test_9_browse_zombie_half_open_detection_heal_and_chrome_policy(self):
        import os
        from datetime import datetime, timezone
        from unittest import mock

        from hajjbot import browse_health, watchdog

        # 1) Canli 2026-12-22 07:39Z zombi-WS relay.log imzasini simule et:
        #    extension.connected sonrasi >=3 ms=0 "browse extension is not connected" -> zombie_half_open=True!
        rlog = self.tmpdir / "relay.log"
        now_utc = datetime(2026, 12, 22, 8, 0, 0, tzinfo=timezone.utc)
        rlog.write_text(
            "2026-12-22T07:37:35.501Z extension.connected browser=chrome-this-computer version=0.5.1 generation=37\n"
            "2026-12-22T07:57:11.473Z tool.error tool=navigate ms=0 error=\"browse extension is not connected\"\n"
            "2026-12-22T07:58:18.706Z tool.error tool=tabs ms=0 error=\"browse extension is not connected\"\n"
            "2026-12-22T07:59:14.959Z tool.error tool=navigate ms=0 error=\"browse extension is not connected\"\n",
            encoding="utf-8",
        )
        an = browse_health.analyze_relay_log(log_path=rlog, window_seconds=300, now=now_utc)
        self.assertTrue(an["zombie_half_open"])
        self.assertEqual(an["ms0_not_connected_since_connect"], 3)
        self.assertEqual(an["last_generation"], 37)

        # Watchdog bunu P0 browse_extension_zombie_half_open olarak yakalamali!
        with mock.patch.object(browse_health, "find_relay_log", return_value=rlog), \
             mock.patch.object(browse_health, "_port_open", return_value=True), \
             mock.patch.object(watchdog, "_port_open", return_value=True):
            # now=now_utc yerine anlik zaman kullanmak icin guncel timestamp ile log yenile
            cur_ts = datetime.now(timezone.utc)
            t0 = (cur_ts - timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            t1 = (cur_ts - timedelta(seconds=20)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            t2 = (cur_ts - timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            t3 = (cur_ts - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            rlog.write_text(
                f"{t0} extension.connected browser=chrome-this-computer version=0.5.1 generation=37\n"
                f"{t1} tool.error tool=navigate ms=0 error=\"browse extension is not connected\"\n"
                f"{t2} tool.error tool=tabs ms=0 error=\"browse extension is not connected\"\n"
                f"{t3} tool.error tool=navigate ms=0 error=\"browse extension is not connected\"\n",
                encoding="utf-8",
            )
            wd = watchdog.check_health(self.conn)
            codes = [x["code"] for x in wd["issues"]]
            self.assertIn("browse_extension_zombie_half_open", codes)
            self.assertEqual(wd["overall"], "critical")

        # 2) Yeni extension.connected geldikten sonra eski hatalar artik zombi sayilmamali!
        t4 = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        with open(rlog, "a", encoding="utf-8") as f:
            f.write(f"{t4} relay.ready url=http://127.0.0.1:19988 version=0.5.1 pid=24148\n")
            f.write(f"{t4} extension.connected browser=chrome-this-computer version=0.5.1 generation=1\n")
        an2 = browse_health.analyze_relay_log(log_path=rlog, window_seconds=300)
        self.assertFalse(an2["zombie_half_open"])
        self.assertEqual(an2["last_generation"], 1)
        self.assertEqual(an2["last_relay_pid"], 24148)

        # 2b) Uzun sureli extension.close (>=45sn baglanamama) -> extension_disconnected_long + HAJJBOT_DISABLE_LIVE_BROWSE_HEAL korumasi!
        rlog2 = self.tmpdir / "relay-long-close.log"
        c_t0 = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        c_t1 = (datetime.now(timezone.utc) - timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        rlog2.write_text(
            f"{c_t0} extension.connected browser=chrome-this-computer version=0.5.1 generation=1\n"
            f"{c_t1} extension.close browser=chrome-this-computer reason=\"closed by the relay\"\n",
            encoding="utf-8",
        )
        an_close = browse_health.analyze_relay_log(log_path=rlog2, window_seconds=300)
        self.assertFalse(an_close["zombie_half_open"])
        self.assertTrue(an_close["extension_disconnected_long"])
        self.assertGreaterEqual(an_close["closed_seconds_ago"], 45.0)
        with mock.patch.dict(os.environ, {"HAJJBOT_DISABLE_LIVE_BROWSE_HEAL": "1"}):
            h_skip = browse_health.heal_relay(conn=self.conn, relay_log_path=rlog2, force=False)
            self.assertFalse(h_skip["restarted"])
            self.assertEqual(h_skip["reason"], "disabled_by_env")

        # 3) chrome-wa-policy.ps1 Chrome 159 account_values.performance_tuning yolunu dogru okumali
        fake_prof = self.tmpdir / "ChromeUserData" / "Default"
        fake_prof.mkdir(parents=True, exist_ok=True)
        (fake_prof / "Preferences").write_text(
            json.dumps({
                "account_values": {
                    "performance_tuning": {
                        "tab_discarding": {
                            "exceptions_with_time": {"web.whatsapp.com": "13373936635399000"}
                        }
                    }
                }
            }),
            encoding="utf-8",
        )
        (fake_prof.parent / "Local State").write_text(
            json.dumps({
                "performance_tuning": {"high_efficiency_mode": {"state": 2}},
                "tab_stats": {"discards_urgent": 18, "discards_proactive": 0},
            }),
            encoding="utf-8",
        )
        p = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(PROJ_ROOT / "scripts" / "chrome-wa-policy.ps1"),
                "-ProfileDir",
                str(fake_prof),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p.returncode, 0, msg=p.stderr + p.stdout)
        pol = json.loads(p.stdout)
        self.assertTrue(pol["wa_exempt_from_discard"])
        self.assertEqual(pol["tab_discards_urgent"], 18)


if __name__ == "__main__":
    unittest.main()
