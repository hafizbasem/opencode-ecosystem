# -*- coding: utf-8 -*-
"""AJANLAR-DOSYASI.md Bolum 5 (a-g) + Koordinator Ek Bulgulari testleri (v2.13)."""

import json
import sqlite3
import subprocess
import threading
import time
import unittest
import urllib.request
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


class TestAjanlarR3Fleet(IsolatedHajjBotTest):
    def _create_mock_opencode_db(self):
        mock_db = self.tmpdir / "mock_opencode.db"
        now_ms = int(time.time() * 1000)
        old_ms = now_ms - 72 * 3600 * 1000
        c = sqlite3.connect(str(mock_db))
        c.execute(
            """CREATE TABLE session_v2 (
                id TEXT PRIMARY KEY,
                parent_id TEXT,
                title TEXT,
                directory TEXT,
                time_created INTEGER,
                time_updated INTEGER,
                time_busy INTEGER,
                time_idle INTEGER,
                time_archived INTEGER
            )"""
        )
        rows = [
            # Korunan kalici oturum (72 sa yasli ama protected -> ASLA silinmemeli)
            ("ses_d66faab96ffeE81PWuCHl0tN2U", None, "Koordinatör · Ana Sohbet #l0tN2U", "C:/COMPUTERUSEAGENT", old_ms, old_ms, 0, old_ms, None),
            # Korunan ama baslik son eki eksik -> rename_needed icinde cikmali
            ("ses_d63f60c9affeyvvQLgrXgWwLQp", None, "HajjBot Join Eski Baslik", "C:/COMPUTERUSEAGENT", now_ms, now_ms, 0, now_ms, None),
            # Korumasiz, bos ve 72 sa yasli -> archive_candidates icinde cikmali
            ("ses_staleunprotected0000123456", None, "Eski Deneme Oturumu", "C:/COMPUTERUSEAGENT", old_ms, old_ms, 0, old_ms, None),
            # Korumasiz ama su an mesgul (busy > idle) -> temizlik adayi OLMAMALI
            ("ses_busyworking000000000654321", None, "Calisan Gorev", "C:/COMPUTERUSEAGENT", old_ms, old_ms, now_ms, old_ms, None),
            # Alt (child) oturum -> top_sessions icinde olmamali
            ("ses_childsubagent0000000999888", "ses_d66faab96ffeE81PWuCHl0tN2U", "Alt Ajan", "C:/COMPUTERUSEAGENT", now_ms, now_ms, 0, now_ms, None),
        ]
        c.executemany("INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?)", rows)
        c.commit()
        c.close()
        return mock_db

    def test_5a_identities_short_id_signature_and_registry_sync(self):
        from hajjbot import identities

        self.assertEqual(identities.short_id("ses_d63a02f6effeU79vfp0SCCxItY"), "CCxItY")
        sig = identities.format_signature("denetci", "ses_d63a02f6effeU79vfp0SCCxItY")
        self.assertEqual(sig, "[DENETCI #CCxItY]")
        self.assertTrue(identities.validate_signature(sig + " [ALARM] test")["valid"])
        self.assertFalse(identities.validate_signature("imzasiz mesaj")["valid"])
        self.assertEqual(
            identities.canonical_session_title("Yeni Ajan #ABC123", "ses_xxxxxxxxxxxxABC123"),
            "Yeni Ajan #ABC123",
        )

        # Yeni ajan kaydet -> ajan-kayit-defteri.md otomatik APPEND, tekrar kayitta ciftleme yok
        r1 = identities.register_agent(
            "TEST_AJAN",
            "ses_testagent00000000000AbC123",
            purpose="Birim test rolu",
            title="Test Ajan",
        )
        self.assertTrue(r1["ok"])
        self.assertTrue(r1["markdown_appended"])
        r2 = identities.register_agent("TEST_AJAN", "ses_testagent00000000000AbC123")
        self.assertFalse(r2["markdown_appended"])

        mock_db = self._create_mock_opencode_db()
        synced = identities.sync_registry_and_map(db_path=mock_db)
        self.assertTrue(synced["ok"])
        self.assertTrue(synced["audit_summary"]["short_id_unique"])
        map_txt = (self.tmpdir / "reports" / "oturum-id-haritasi.md").read_text(encoding="utf-8")
        self.assertIn("l0tN2U", map_txt)
        self.assertIn("AbC123", map_txt)

    def test_5b_agent_bus_append_only_message_not_task_and_wa_invite_gate(self):
        from hajjbot import agent_bus, comptia, core

        self.add_group("BusLockCode00000000001", status="pending_check", name="Hac Bus")
        # Canli config.json'da agents_chat sonradan created=true yapilsa bile bu test
        # once davet oncesi kapiyi izole bicimde dogrulamalidir
        comptia.configure_channel("agents_chat", created=False)
        # Once mevcut gunluk satiri olustur (asla silinmemeli - APPEND-ONLY)
        chat_p = self.tmpdir / "logs" / "ajan-sohbet" / "opencode-ici-sohbet.md"
        chat_p.parent.mkdir(parents=True, exist_ok=True)
        chat_p.write_text("# Mevcut Baslik\nEski satir korunmali\n", encoding="utf-8")

        # Join kilidi aktifken JOIN'e mesaj -> deferred_until_turn_end=True (Mesaj != Gorev kilidi)
        cl = core.claim_run(note="active-join-turn")
        self.assertTrue(cl["claimed"])

        res = agent_bus.post_message(
            "LISTE",
            "ses_d63bf4cf2ffeYNp8gB1TFYm5LG",
            "Envanter taramasi siraya alindi",
            tag="KARAR",
            target="JOIN",
            decision="Tur bitiminde guncellenecek",
            reason="wa-join turlari oncelikli",
            sync_wa=True,
            conn=self.conn,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["inbox"]["deferred_until_turn_end"])
        self.assertIn("[LISTE #FYm5LG] [KARAR] Karar:", res["line"])
        self.assertIn("çünkü wa-join turlari oncelikli", res["line"])
        # agents_chat created=false oldugu icin davet gelmeden WA kuyruguna ASLA girmemeli!
        self.assertIsNone(res["wa_queued"])

        # APPEND-ONLY kaniti: eski satir hala dosyada
        md = chat_p.read_text(encoding="utf-8")
        self.assertIn("Eski satir korunmali", md)
        self.assertIn("[LISTE #FYm5LG]", md)

        # Tur bitiminde JOIN kutusunu bosaltip okur
        dr = agent_bus.drain_inbox("JOIN", ack=True)
        self.assertEqual(dr["drained"], 1)
        self.assertEqual(agent_bus.read_inbox("JOIN")["unread_count"], 0)

        # Davet gelip agents_chat created=true isaretlenince cift kanal WA kuyrugu aktiflesir
        comptia.configure_channel("agents_chat", created=True)
        res2 = agent_bus.post_message(
            "JOIN",
            "ses_d63f60c9affeyvvQLgrXgWwLQp",
            "Yeni gruba katildim: Hac 2027",
            tag="BILGI",
            sync_wa=True,
            conn=self.conn,
        )
        self.assertIsNotNone(res2["wa_queued"])
        self.assertEqual(res2["wa_queued"]["channel"], "agents_chat")

    def test_5b_5d_alarm_routing_and_m2_dedupe_cooldown(self):
        from hajjbot import agent_bus

        a1 = agent_bus.route_alarm(
            self.conn,
            "DENETCI",
            "ses_d63a02f6effeU79vfp0SCCxItY",
            "celebrations takilmasi",
            evidence="pending=20",
            recommendation="Kopruyu kontrol et",
            severity="P1",
            cooldown_minutes=60,
        )
        self.assertTrue(a1["routed"])
        self.assertFalse(a1["suppressed"])

        # Ayni icerik 60 dk icinde baskilanmali (M2 kurali)
        a2 = agent_bus.route_alarm(
            self.conn,
            "DENETCI",
            "ses_d63a02f6effeU79vfp0SCCxItY",
            "celebrations takilmasi",
            evidence="pending=20",
            severity="P1",
            cooldown_minutes=60,
        )
        self.assertFalse(a2["routed"])
        self.assertTrue(a2["suppressed"])

        # Icerik degisince yeni alarm iletilmeli
        a3 = agent_bus.route_alarm(
            self.conn,
            "DENETCI",
            "ses_d63a02f6effeU79vfp0SCCxItY",
            "celebrations takilmasi",
            evidence="pending=25",
            severity="P1",
            cooldown_minutes=60,
        )
        self.assertTrue(a3["routed"])
        self.assertGreaterEqual(agent_bus.read_inbox("KOORDINATOR")["unread_count"], 2)

    def test_5c_tab_lease_mutex_priority_queue_fencing_and_drift_alarm(self):
        from hajjbot import agent_bus, core, tab_lease

        self.add_group("TabLeaseCode0000000001", status="pending_check", name="Hac Tab")
        # 1) Join run_lock aktifken kopru ve wa_scan kilit alamaz, oncelik sirasina girer
        cl = core.claim_run(note="join-owns-tab")
        self.assertTrue(cl["claimed"])

        b_try = tab_lease.acquire(self.conn, "bridge", purpose="send celebrations")
        w_try = tab_lease.acquire(self.conn, "wa_scan", purpose="6h scan")
        self.assertFalse(b_try["acquired"])
        self.assertEqual(b_try["reason"], "join_run_lock_active")
        self.assertFalse(w_try["acquired"])

        st = tab_lease.status(self.conn)
        self.assertTrue(st["locked"])
        self.assertEqual(st["owner"], "join")
        self.assertEqual(st["inherited_from"], "run_lock")
        # Kuyrukta bridge (80) wa_scan (40) onunde olmali
        self.assertEqual([x["owner"] for x in st["queue"]], ["bridge", "wa_scan"])

        # 2) Join bitince bridge kirayi alir, token fencing calisir
        core.release_run(self.conn, note="done")
        b_ok = tab_lease.acquire(self.conn, "bridge", lease_seconds=90, tab_id=1587440335)
        self.assertTrue(b_ok["acquired"])
        self.assertFalse(tab_lease.heartbeat(self.conn, "bridge", "wrongtok")["ok"])
        self.assertTrue(tab_lease.heartbeat(self.conn, "bridge", b_ok["token"], lease_seconds=150)["ok"])
        rel = tab_lease.release(self.conn, "bridge", token=b_ok["token"])
        self.assertTrue(rel["released"])
        self.assertEqual(rel["next_waiting"]["owner"], "wa_scan")

        # 3) Izinsiz tab ID degisimi -> tab_ownership_violation + Koordinator alarmi!
        o1 = tab_lease.observe_tab(self.conn, tab_id=1587440335, url="https://web.whatsapp.com/", observer="bridge")
        self.assertIsNone(o1["violation"])
        o2 = tab_lease.observe_tab(self.conn, tab_id=1587441896, url="https://web.whatsapp.com/", observer="wa_scan")
        self.assertIsNotNone(o2["violation"])
        self.assertEqual(o2["violation"]["kind"], "tab_id_changed")
        self.assertTrue(o2["alarm"]["routed"])
        self.assertGreaterEqual(agent_bus.read_inbox("KOORDINATOR")["unread_count"], 1)

        # 4) Kalici WA kurali: sekme sagliksiz (blank_or_wrong_url) veya kayip (missing) -> yenileme/acma yok, Koordinator alarmi!
        o3 = tab_lease.observe_tab(
            self.conn,
            tab_id=1587441896,
            url="chrome://newtab/",
            state_hint="blank_or_wrong_url",
            observer="bridge",
        )
        self.assertIsNotNone(o3["violation"])
        self.assertEqual(o3["violation"]["kind"], "tab_unhealthy")
        self.assertTrue(o3["alarm"]["routed"])
        o4 = tab_lease.observe_tab(self.conn, tab_id=None, state_hint="missing", observer="join")
        self.assertIsNotNone(o4["violation"])
        self.assertIn(o4["violation"]["kind"], ("tab_lost", "tab_missing"))
        self.assertTrue(o4["alarm"]["routed"])

    def test_5e_efficiency_metrics_source_429_cooldown_and_join_quality_gate(self):
        from hajjbot import config, efficiency, tab_lease

        now = config.now()
        t0 = (now - timedelta(seconds=35)).isoformat(timespec="seconds")
        t1 = now.isoformat(timespec="seconds")
        self.conn.executemany(
            "INSERT INTO agent_runs(agent, started_at, ended_at, status, summary) VALUES(?,?,?,?,?)",
            [
                ("join", t0, t1, "done", "joined ok"),
                ("join", t0, t1, "skipped", "wa_not_ready"),
                ("research-tr-hac-umre", t0, t1, "done", "HTTP 429 rate limit; 0 kod"),
                ("research-ar-gulf", t0, t1, "done", "google captcha blocked"),
            ],
        )
        self.conn.commit()

        m = efficiency.compute_agent_metrics(self.conn, recent_limit=10)
        self.assertTrue(m["ok"])
        self.assertEqual(m["research_window"]["runs_429"], 1)
        self.assertEqual(m["research_window"]["runs_captcha"], 1)
        join_m = next(a for a in m["agents"] if a["agent"] == "join")
        self.assertEqual(join_m["success_rate_pct"], 50.0)
        self.assertEqual(join_m["skip_rate_pct"], 50.0)
        self.assertGreaterEqual(join_m["avg_duration_sec"], 30.0)

        # Kaynak 429 soguma ve rotasyon
        for _ in range(3):
            efficiency.record_source_outcome(self.conn, "google", "429")
        efficiency.record_source_outcome(self.conn, "duckduckgo", "ok", added=5)
        sh = efficiency.get_source_health(self.conn, candidates=["google", "duckduckgo"])
        self.assertIn("google", sh["blocked_sources"])
        self.assertEqual(sh["recommended"][0], "duckduckgo")

        # Join kalite kapisi (Hac/Umre anahtar testi + geri bildirim)
        g_ok = efficiency.check_join_quality_gate({"code": "C1", "name": "2027 Umre Kafilesi İstanbul", "hint": "", "note": ""})
        g_ar = efficiency.check_join_quality_gate({"code": "C2", "name": "قروب العمرة ومكة 1448", "hint": "", "note": ""})
        g_bad = efficiency.check_join_quality_gate({"code": "C3", "name": "Kripto Al Sat Sinyalleri", "hint": "", "note": ""})
        self.assertTrue(g_ok["passed"])
        self.assertTrue(g_ar["passed"])
        self.assertFalse(g_bad["passed"])
        self.assertEqual(g_bad["recommended_defer_seconds"], 3600)
        efficiency.record_quality_feedback("C3", g_bad["name"], g_bad["reason"], source="tiktok")
        fb = efficiency.recent_quality_feedback()
        self.assertEqual(fb["count"], 1)

        # QR beklerken gereksiz join turunu 2 ms'de kes
        self.add_group("QrSkipCode000000000001", status="pending_check", name="Hac QR")
        tab_lease.observe_tab(self.conn, tab_id=999, state_hint="qr", observer="join", notify=False)
        jg = efficiency.should_skip_join_turn(self.conn)
        self.assertTrue(jg["skip"])
        self.assertEqual(jg["reason"], "wa_qr_required")

    def test_5f_session_lifecycle_pin_protection_and_safe_cleanup(self):
        from hajjbot import identities

        mock_db = self._create_mock_opencode_db()
        audit = identities.session_lifecycle_audit(db_path=mock_db, stale_hours=48.0)
        self.assertTrue(audit["ok"])
        self.assertTrue(audit["short_id_unique"])
        self.assertEqual(audit["top_count"], 4)
        self.assertEqual(audit["child_count"], 1)

        # Korunan (l0tN2U) ve mesgul (654321) oturumlar ASLA temizlik adayi olmamali!
        cand_ids = [x["session_id"] for x in audit["archive_candidates"]]
        self.assertEqual(cand_ids, ["ses_staleunprotected0000123456"])

        # Eski baslikli gWwLQp rename_needed listesinde olmali
        ren_ids = [x["short_id"] for x in audit["rename_needed"]]
        self.assertIn("gWwLQp", ren_ids)

        cl = identities.cleanup_stale_sessions(db_path=mock_db, stale_hours=48.0, apply=False)
        self.assertTrue(cl["dry_run"])
        self.assertEqual(cl["candidates"], 1)

    def test_5d_bonus_watchdog_heal_top_level_auditor_and_fleet_mcp_web(self):
        import os
        from unittest import mock
        from hajjbot import config, mcp_server, watchdog, web

        # Koordinator ek bulgusu: Denetci (auditor) watchdog izleme hedefinde olmali
        scheds = config.CONFIG.get("agent_schedules") or {}
        self.assertIn("auditor", scheds)
        self.assertEqual(scheds["auditor"]["automation_id"], "aut_29c6011650017OG0BqYTIhul9J")

        # heal() ust duzey overall / orphan_runs_count / paused donmeli (undefined bug fix!)
        # Birim test canli browse.exe surecine dokunmamali (HAJJBOT_DISABLE_LIVE_BROWSE_HEAL=1)
        with mock.patch.dict(os.environ, {"HAJJBOT_DISABLE_LIVE_BROWSE_HEAL": "1"}):
            hl = watchdog.heal(self.conn, rearm=False)
        self.assertIn("overall", hl)
        self.assertIn("orphan_runs_count", hl)
        self.assertIn("paused", hl)
        self.assertIsNotNone(hl["overall"])

        # Yeni MCP araclari (hajjbot_tab_lease, hajjbot_bus, hajjbot_fleet)
        r_list = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = {t["name"] for t in r_list["result"]["tools"]}
        self.assertTrue({"hajjbot_tab_lease", "hajjbot_bus", "hajjbot_fleet"}.issubset(names))

        r_fl = mcp_server.handle_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "hajjbot_fleet", "arguments": {"action": "overview"}}}
        )
        self.assertFalse(r_fl["result"]["isError"])
        fl_data = json.loads(r_fl["result"]["content"][0]["text"])
        self.assertTrue(fl_data["ok"])
        self.assertGreaterEqual(len(fl_data["identities"]), 14)

        # Web /api/fleet + desktop-guard.ps1 wait-lock
        tok = web.ensure_web_token()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/fleet",
                headers={"X-HajjBot-Token": tok},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["ok"])
                self.assertIn("tab_lease", body)
                self.assertIn("efficiency", body)
                self.assertIn("bus", body)
        finally:
            httpd.shutdown()
            httpd.server_close()

        # desktop-guard.ps1 wait-lock & ttl_discipline
        dg = str(PROJ_ROOT / "scripts" / "desktop-guard.ps1")
        p = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", dg, "lock-status"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p.returncode, 0, msg=p.stderr + p.stdout)
        d = json.loads(p.stdout)
        self.assertEqual(d["ttl_discipline"]["long_hold_threshold_sec"], 300)


if __name__ == "__main__":
    unittest.main()
