# -*- coding: utf-8 -*-
"""Devir sonrasi v2.12 kokten guclendirme testleri (ANTIGRAVITY-DEVIR.md 12 madde)."""

import json
import os
import shutil
import sqlite3
import subprocess
import time
import unittest
from pathlib import Path

from tests._helpers import IsolatedHajjBotTest, PROJ_ROOT


class TestDevirR2Hardening(IsolatedHajjBotTest):
    def test_config_hot_reload_picks_up_disk_changes(self):
        from hajjbot import config

        self.assertEqual(config.PACE["min_interval_seconds"], 300)
        cfg = json.loads((self.tmpdir / "config.json").read_text(encoding="utf-8"))
        cfg["pace"]["min_interval_seconds"] = 300
        # Dosya sisteminde mtime farki kesinlesmesi icin +2sn ileri al
        p = self.tmpdir / "config.json"
        p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        st = p.stat()
        os.utime(p, (st.st_atime, st.st_mtime + 2.0))

        self.assertTrue(config.reload_if_changed())
        self.assertEqual(config.PACE["min_interval_seconds"], 300)
        # Degisiklik yoksa tekrar yukleme yapmaz
        self.assertFalse(config.reload_if_changed())

    def test_pacing_wait_blocks_guard_and_claim(self):
        from hajjbot import config, core, db

        self.add_group(
            "PaceWaitCode0000000001", status="pending_check", name="Hac Wait"
        )
        db.set_state(self.conn, "last_attempt_at", config.now_iso())
        self.conn.commit()

        g = core.guard(self.conn)
        self.assertGreater(g["wait_seconds"], 0)
        self.assertFalse(g["can_attempt"])
        self.assertEqual(g["reason"], "wait")

        cl = core.claim_run(note="during-wait")
        self.assertFalse(cl["claimed"])
        self.assertEqual(cl["reason"], "wait")

    def test_centralized_stop_until_blocks_join_agent_acquire(self):
        from hajjbot import agents, core

        core.stop_for(self.conn, hours=2, note="rate limit test")
        r_join = agents.acquire(self.conn, "join", task="test")
        self.assertFalse(r_join["claimed"])
        self.assertEqual(r_join["reason"], "stop_until")

        # Validate ajani stop_until'dan etkilenmemeli
        r_val = agents.acquire(self.conn, "validate", task="test")
        self.assertTrue(r_val["claimed"])

    def test_token_fencing_on_heartbeat_finish_and_apply(self):
        from hajjbot import agents, core

        self.add_group(
            "FenceTestCode000000001", status="pending_check", name="Hac Fence"
        )
        cl = core.claim_run(note="fence-run")
        self.assertTrue(cl["claimed"])
        tok = cl["token"]

        # Heartbeat: token zorunluysa eksik veya yanlis token reddedilmeli
        hb_missing = agents.heartbeat(self.conn, "join", token=None, require_token=True)
        self.assertFalse(hb_missing["ok"])
        self.assertEqual(hb_missing["reason"], "token_required")

        hb_wrong = agents.heartbeat(
            self.conn, "join", token="wrongtok", require_token=True
        )
        self.assertFalse(hb_wrong["ok"])
        self.assertEqual(hb_wrong["reason"], "token_mismatch")

        hb_ok = agents.heartbeat(self.conn, "join", token=tok, require_token=True)
        self.assertTrue(hb_ok["ok"])

        # finish_agent: yanlis token reddedilmeli
        fin_wrong = agents.finish_agent(
            self.conn, "join", status="done", token="wrongtok"
        )
        self.assertFalse(fin_wrong["ok"])
        self.assertEqual(fin_wrong["reason"], "token_mismatch")

        # apply_result: yanlis token ValueError firlatmali
        payload = {
            "kind": "auto",
            "updates": [
                {"code": "FenceTestCode000000001", "status": "joined", "attempt": True}
            ],
        }
        with self.assertRaises(ValueError):
            core.apply_result(self.conn, payload, token="wrongtok")

        # strict_token=True iken tokensiz apply reddedilmeli
        with self.assertRaises(ValueError):
            core.apply_result(self.conn, payload, token=None, strict_token=True)

        # Dogru token ile apply basarili olmali
        ok = core.apply_result(self.conn, payload, token=tok, strict_token=True)
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["lock_released"])

    def test_circuit_breaker_opens_on_three_errors_and_resets(self):
        from hajjbot import agents, comptia

        for i in range(3):
            c = agents.acquire(self.conn, "validate", task=f"err-{i}")
            self.assertTrue(c["claimed"])
            f = agents.finish_agent(
                self.conn,
                "validate",
                status="error",
                summary=f"boom {i}",
                token=c["token"],
            )
            self.assertTrue(f["ok"])

        cs = agents.circuit_status(self.conn, "validate")
        self.assertTrue(cs["open"])
        self.assertEqual(cs["consecutive_errors"], 3)
        self.assertGreater(cs["retry_after_seconds"], 0)

        # Devre acikken acquire reddedilmeli
        blocked = agents.acquire(self.conn, "validate", task="should-block")
        self.assertFalse(blocked["claimed"])
        self.assertEqual(blocked["reason"], "circuit_open")

        # Alerts kanalina bildirim dusmus olmali
        outbox = json.loads(
            (self.tmpdir / "logs" / "comptia_outbox.json").read_text(encoding="utf-8")
        )
        self.assertTrue(
            any(
                m.get("channel") == "alerts"
                and (
                    "devre kesici" in m.get("text", "").lower()
                    or "circuit" in m.get("text", "").lower()
                )
                for m in outbox
            )
        )

        # force_reset devreyi kapatmali
        agents.force_reset(self.conn, "validate")
        self.assertFalse(agents.circuit_status(self.conn, "validate")["open"])
        reclaimed = agents.acquire(self.conn, "validate", task="recovered")
        self.assertTrue(reclaimed["claimed"])

    def test_work_gate_if_work_blocks_idle_validate_then_allows_when_work_exists(self):
        from hajjbot import agents

        # Hic unchecked veya outbox yokken --if-work no_work donmeli
        r0 = agents.acquire(self.conn, "validate", task="check", if_work=True)
        self.assertFalse(r0["claimed"])
        self.assertEqual(r0["reason"], "no_work")

        # Bir unchecked grup ekleyince acquire izin vermeli
        self.add_group("WorkGateCode0000000001", status="unchecked", name="")
        r1 = agents.acquire(self.conn, "validate", task="check", if_work=True)
        self.assertTrue(r1["claimed"])

    def test_singleton_loop_registry_blocks_duplicate_alive_and_takes_over_dead(self):
        from hajjbot import loops

        my_pid = os.getpid()
        r1 = loops.register_loop("bridge-dongu", pid=my_pid, reason="start")
        self.assertTrue(r1["ok"])

        # Baska (sahte ama canli gibi degil, mevcut PID ayniysa yenilemeye izin var, farkli canli PID testi icin dead PID yazalim)
        # Canli mevcut PID varken farkli bir PID kayit olamamali:
        r_dup = loops.register_loop("bridge-dongu", pid=my_pid + 999999, reason="dup")
        self.assertFalse(r_dup["ok"])
        self.assertEqual(r_dup["reason"], "already_running")

        # Olu PID kaydini devralabilmeli
        rec_path = self.tmpdir / "data" / "loops" / "join-loop.json"
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(
            json.dumps(
                {
                    "name": "join-loop",
                    "pid": 99999999,
                    "started_at": "2020-01-01T00:00:00+03:00",
                }
            ),
            encoding="utf-8",
        )
        r_take = loops.register_loop("join-loop", pid=my_pid, reason="takeover")
        self.assertTrue(r_take["ok"])
        self.assertGreaterEqual(len(r_take["loop"]["restarts"]), 1)
        self.assertEqual(r_take["loop"]["restarts"][-1]["old_pid"], 99999999)

        lst = loops.list_loops()
        self.assertGreaterEqual(lst["alive_count"], 2)

        st = loops.stop_loop("bridge-dongu", pid=my_pid)
        self.assertTrue(st["ok"])

    def test_composite_indexes_used_by_sqlite_query_planner(self):
        # 6 yeni bilesik indeksin varligini ve EXPLAIN QUERY PLAN'da kullanildigini dogrula
        idxs = {
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        for expected in (
            "idx_groups_status_validated",
            "idx_groups_status_checked",
            "idx_groups_source_status",
            "idx_attempts_code_id",
            "idx_attempts_outcome_ts",
            "idx_events_type_id",
        ):
            self.assertIn(expected, idxs)

        queries = [
            "SELECT code FROM groups WHERE status='unchecked' AND (validated_at IS NULL OR validated_at='')",
            "SELECT code FROM groups WHERE status='joined' ORDER BY checked_at DESC LIMIT 10",
            "SELECT * FROM attempts WHERE code='ABC' ORDER BY id DESC LIMIT 5",
            "SELECT * FROM events WHERE type='join' ORDER BY id DESC LIMIT 10",
        ]
        for q in queries:
            plan = " ".join(
                str(r[3])
                for r in self.conn.execute("EXPLAIN QUERY PLAN " + q).fetchall()
            )
            self.assertIn(
                "USING INDEX", plan, msg=f"Indeks kullanilmadi: {q} -> {plan}"
            )

    def test_backup_and_restore_drill(self):
        from hajjbot import maintenance

        self.add_group("RestoreDrillCode000001", status="joined", name="Hac Restore")
        self.add_group(
            "RestoreDrillCode000002", status="pending_check", name="Umre Restore"
        )
        bk = maintenance.backup_db(self.conn, tag="drill")
        self.assertTrue(bk["ok"])

        restored = self.tmpdir / "restored.sqlite3"
        shutil.copy2(bk["path"], restored)
        c2 = sqlite3.connect(str(restored))
        try:
            self.assertEqual(c2.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            cnt = c2.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
            self.assertEqual(cnt, 2)
        finally:
            c2.close()

    def test_historical_log_sanitizer_masks_and_backs_up_raw(self):
        from hajjbot import maintenance

        raw_code = "DNfJAV6CnqbGJtxQKFXsba"
        log_file = self.tmpdir / "logs" / "log.txt"
        log_file.write_text(
            f"[2026-12-21] Joined https://chat.whatsapp.com/{raw_code} ok\n",
            encoding="utf-8",
        )
        dry = maintenance.sanitize_existing_logs(dry_run=True)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["total_changed_lines"], 1)
        # dry_run dosyayi degistirmemeli
        self.assertIn(raw_code, log_file.read_text(encoding="utf-8"))

        applied = maintenance.sanitize_existing_logs(dry_run=False)
        self.assertTrue(applied["ok"])
        self.assertTrue(Path(applied["backup_dir"]).exists())
        after = log_file.read_text(encoding="utf-8")
        self.assertNotIn(raw_code, after)
        self.assertIn("KFXsba", after)

    def test_usage_monitor_monotonic_anchor_and_v6_template_rules(self):
        from hajjbot import usage_monitor

        mock_db = self.tmpdir / "mock_opencode.db"
        c = sqlite3.connect(str(mock_db))
        c.execute(
            "CREATE TABLE session_message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT)"
        )
        now_ms = int(time.time() * 1000)
        msg_data = json.dumps(
            {
                "role": "assistant",
                "providerID": "opencode-go",
                "modelID": "muse-ember-1.1",
                "tokens": {
                    "input": 250000,
                    "output": 50000,
                    "reasoning": 20000,
                    "cache": {"read": 1200000, "write": 100000},
                },
            }
        )
        c.execute(
            "INSERT INTO session_message VALUES ('m1', 'ses_test', ?, ?)",
            (now_ms - 10 * 60 * 1000, msg_data),
        )
        c.commit()
        c.close()

        state_in = {
            "weekly_reset_iso": "2026-12-01T00:00:00Z",  # gecmis tarih -> ileri sarilmali
            "monthly_reset_iso": "2026-11-01T00:00:00Z",
            "go_5h_pct": 12,
            "go_weekly_pct": 24,
            "go_monthly_pct": 36,
        }
        rep = usage_monitor.build_usage_report(
            db_path=mock_db, state_override=state_in, update_state=True
        )
        self.assertTrue(rep["ok"])
        txt = rep["text"]
        # v6 kurallari: bos satir YOK, '---' YOK, '•' YOK, '[ref=' YOK
        self.assertNotIn("\n\n", txt)
        self.assertNotIn("---", txt)
        self.assertNotIn("•", txt)
        self.assertNotIn("[ref=", txt)
        self.assertIn("OpenCode Kullanım Özeti", txt)
        self.assertIn("5 saatlik: %12", txt)
        self.assertEqual(rep["sums"]["total"], 1620000)
        # Anchor drift duzelmis olmali (kaydedilen state'te haftalik/aylik ISO gelecege tasinmis olmali)
        saved = json.loads(
            (self.tmpdir / "logs" / "opencode-usage-state.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertNotEqual(saved["weekly_reset_iso"], state_in["weekly_reset_iso"])
        self.assertNotEqual(saved["monthly_reset_iso"], state_in["monthly_reset_iso"])

    def test_js_virtual_list_and_shift_enter_preserved(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe bulunamadi")

        bridge_src = (PROJ_ROOT / "scripts" / "comptia_bridge_code.js").read_text(
            encoding="utf-8"
        )
        # Operatorun canli dogruladigi Shift+Enter satir-satir gonderimi korunmus olmali!
        self.assertIn('key: "Shift+Enter"', bridge_src)
        self.assertIn('txt.split("\\n")', bridge_src)
        # 3 asamali virtual-list + Bypass + token + sync hata gorunurlugu
        self.assertIn("-ExecutionPolicy Bypass", bridge_src)
        self.assertIn("X-HajjBot-Token", bridge_src)
        self.assertIn("sync_fail:", bridge_src)
        self.assertIn("clearSideSearch", bridge_src)

        script = f"""
        const fs = require('fs');
        const h = require({json.dumps(str(PROJ_ROOT / "browser" / "wa_helpers.js"))});
        for (const p of [
          {json.dumps(str(PROJ_ROOT / "browser" / "join_flow.js"))},
          {json.dumps(str(PROJ_ROOT / "browser" / "create_groups_flow.js"))},
          {json.dumps(str(PROJ_ROOT / "scripts" / "comptia_bridge_code.js"))}
        ]) {{
          const src = fs.readFileSync(p, 'utf8');
          new Function('return (async function(tools, input) {{\\n' + src + '\\n}})');
        }}
        if (!h.matchChatTitle('LINK', ['LINK'])) process.exit(2);
        if (h.matchChatTitle('LinkedIn Group', ['LINK'])) process.exit(3);
        if (!h.matchChatTitle('HajjBot · Komut', ['HajjBot · Komut'])) process.exit(4);
        if (!h.matchChatTitle('OpenCode · Kullanım', ['OpenCode · Kullanım'])) process.exit(5);
        console.log('R2_JS_OK');
        """
        proc = subprocess.run(
            [str(node), "-e", script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("R2_JS_OK", proc.stdout)

    def test_automations_verify_and_watchdog_honesty_fields(self):
        from hajjbot import automations_plan, watchdog

        ver = automations_plan.verify_bindings()
        self.assertIn("ok", ver)
        self.assertIn("safe_to_retire_old", ver)
        self.assertIn("items", ver)
        self.assertEqual(len(ver["items"]), 6)

        wd = watchdog.check_health(self.conn)
        self.assertIn("honesty_note", wd)
        self.assertIn("detached_loops_active", wd)
        self.assertIn("open_circuits", wd)
        self.assertIn("opencode_automations_resumed", wd)

    def test_wa_ps1_double_execution_protection_exits_3_on_post_send_drop(self):
        import socket
        import threading

        # Istek alip yanitsiz kapatan sahte TCP sunucu -> mutating 'pause' komutu kor fallback YAPMAMALI!
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.listen(2)
        received = []

        def _drop_once():
            try:
                srv.settimeout(5.0)
                conn, _ = srv.accept()
                data = conn.recv(4096)
                received.append(data)
                # Yanit yazmadan soketi kapat -> post-send kopma simule et
                conn.close()
            except Exception:
                pass

        t = threading.Thread(target=_drop_once, daemon=True)
        t.start()
        try:
            env = dict(os.environ)
            env["HAJJBOT_WEB_URL"] = f"http://127.0.0.1:{port}"
            env["HAJJBOT_FAST_API"] = "1"
            proc = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(PROJ_ROOT / "scripts" / "wa.ps1"),
                    "pause",
                    "--note",
                    "drop-test",
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
            )
            self.assertEqual(proc.returncode, 3, msg=proc.stdout + proc.stderr)
            out = json.loads(proc.stdout.strip())
            self.assertFalse(out["ok"])
            self.assertTrue(out["uncertain"])
            self.assertEqual(out["reason"], "panel_rpc_uncertain_after_send")
            self.assertTrue(out.get("idempotency_key"))
            self.assertEqual(len(received), 1)
            self.assertIn(b"Idempotency-Key:", received[0])
        finally:
            srv.close()

    def test_g5_g6_g9_wa_helpers_and_flow_guards(self):
        node = Path(r"C:\Program Files\nodejs\node.exe")
        if not node.exists():
            self.skipTest("node.exe bulunamadi")

        bridge_src = (PROJ_ROOT / "scripts" / "comptia_bridge_code.js").read_text(
            encoding="utf-8"
        )
        join_src = (PROJ_ROOT / "browser" / "join_flow.js").read_text(encoding="utf-8")
        grp_src = (PROJ_ROOT / "browser" / "create_groups_flow.js").read_text(
            encoding="utf-8"
        )

        # G5: elementFromPoint + gonderim oncesi header kilidi + Shift+Enter korunmus
        self.assertIn("buildVerifyPointExpr", bridge_src)
        self.assertIn("header_drift_before_send", bridge_src)
        self.assertIn("list_shifted_before_click", bridge_src)
        self.assertIn("wrong_chat_opened", bridge_src)
        self.assertIn('key: "Shift+Enter"', bridge_src)
        self.assertIn("header_drift_before_send", join_src)
        self.assertIn("elementFromPoint", join_src)
        self.assertIn("wrong_chat_opened_for_icon", grp_src)

        # G6 + KALICI KULLANICI KURALI: Hicbir WA akisi tools.browse.navigate ile yeni WA sekmesi ACMAZ veya YENILEMEZ!
        self.assertNotIn("tools.browse.navigate", bridge_src)
        self.assertNotIn("tools.browse.navigate", join_src)
        self.assertNotIn("tools.browse.navigate", grp_src)
        self.assertIn("no_wa_tab_notify_coordinator", bridge_src)
        self.assertIn("dismissBenignDialog", bridge_src)
        self.assertIn("const FALLBACK_DIRECT = false", join_src)
        self.assertIn("DIRECT_NAV_FORBIDDEN_BY_USER_RULE", join_src)
        self.assertIn("wa_tab_missing_or_unhealthy_no_recreate", grp_src)
        self.assertIn("wa_pane_side_missing_after_wait", grp_src)

        cfg = json.loads((PROJ_ROOT / "config.json").read_text(encoding="utf-8"))
        self.assertFalse(cfg["staging"]["fallback_direct"])

        # G9: textbox/searchbox ref haric tutma
        self.assertIn("nonBtnRe", join_src)

        script = f"""
        const h = require({json.dumps(str(PROJ_ROOT / "browser" / "wa_helpers.js"))});
        // G6 + Kalici Kural: bos/newtab ve eksik pane-side siniflandirmasi ASLA navigate/reload onermemeli
        const hBlank = h.classifyWaTabHealth('chrome://newtab/', {{}});
        if (hBlank.healthy || hBlank.action !== 'notify_coordinator_no_open') process.exit(10);
        const hNoPane = h.classifyWaTabHealth('https://web.whatsapp.com/', {{ pane: false, load: false, login: false }});
        if (hNoPane.healthy || hNoPane.action !== 'notify_coordinator_no_reload' || hNoPane.reason !== 'pane_side_missing') process.exit(11);
        const hOk = h.classifyWaTabHealth('https://web.whatsapp.com/', {{ pane: true }});
        if (!hOk.healthy) process.exit(12);

        // Benign WA dialog (What's new) kapatilabilir, ancak kritik (Join/Logout/Delete) dialoglar ASLA kapatilmamali!
        if (!h.isBenignWaDialog("What's new in WhatsApp Web", ['Continue'])) process.exit(15);
        if (!h.isBenignWaDialog("WhatsApp yenilikleri", ['Kapat'])) process.exit(16);
        if (h.isBenignWaDialog("Hac Grubu 2027", ['Cancel', 'Join group'])) process.exit(17);
        if (h.isBenignWaDialog("Log out of WhatsApp?", ['Cancel', 'Log out'])) process.exit(18);
        if (h.isBenignWaDialog("Delete chat?", ['Cancel', 'Delete'])) process.exit(19);
        if (h.isBenignWaDialog("Bilinmeyen uyari", ['UnknownBtn'])) process.exit(20);

        // G9: textbox/searchbox 'New chat' butonu sanilmamali
        const snap = 'textbox "New chat" [ref=e1]\\nsearchbox "Search" [ref=e2]\\nbutton "New chat" [ref=e9]';
        const st = h.parseSnapshotState(snap);
        const ref = h.findExactButtonRef(st, ['New chat']);
        if (!ref || ref.ref !== 'e9') process.exit(13);

        // G5: elementFromPoint dogrulamasi DOM ifadesinde mevcut
        const expr = h.buildVisibleChatFindExpr(['LINK']);
        if (expr.indexOf('elementFromPoint') < 0 || expr.indexOf('point_verified') < 0) process.exit(14);
        console.log('G5_G6_G9_OK');
        """
        proc = subprocess.run(
            [str(node), "-e", script], capture_output=True, text=True, timeout=10
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
        self.assertIn("G5_G6_G9_OK", proc.stdout)

    def test_g1_g3_g7_g8_g10_desktop_guard_ps1(self):
        dg = str(PROJ_ROOT / "scripts" / "desktop-guard.ps1")

        # G1/G3/G10: Canli Win32 EnumWindows listesi + on plan penceresi
        p_list = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                dg,
                "list",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p_list.returncode, 0, msg=p_list.stderr + p_list.stdout)
        d_list = json.loads(p_list.stdout)
        self.assertTrue(d_list["ok"])
        self.assertGreaterEqual(d_list["count"], 1)

        # G4/G8: Iki katmanli kilit ve ControlStatus(release=True) protokolu
        p_lock = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                dg,
                "lock-status",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p_lock.returncode, 0, msg=p_lock.stderr + p_lock.stdout)
        d_lock = json.loads(p_lock.stdout)
        self.assertTrue(d_lock["ok"])
        self.assertEqual(
            d_lock["layer2_windows_mcp_protocol"]["reset_stale_ai"],
            "windows_ControlStatus(release=True)",
        )
        self.assertEqual(
            d_lock["layer2_windows_mcp_protocol"]["idle_timeout_seconds"], 10
        )

        # G7: Uzun metin dosya-referansli devir
        p_short = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                dg,
                "handoff",
                "-Name",
                "unit-short",
                "-Content",
                "Kisa mesaj",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p_short.returncode, 0, msg=p_short.stderr + p_short.stdout)
        self.assertEqual(json.loads(p_short.stdout)["mode"], "inline")

        long_payload = "DEVIR-TEST-" + ("X" * 2000)
        p_long = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                dg,
                "handoff",
                "-Name",
                "unit-long",
                "-Content",
                long_payload,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(p_long.returncode, 0, msg=p_long.stderr + p_long.stdout)
        d_long = json.loads(p_long.stdout)
        self.assertEqual(d_long["mode"], "file_reference")
        out_p = Path(d_long["path"])
        try:
            self.assertTrue(out_p.exists())
            self.assertEqual(out_p.read_text(encoding="utf-8"), long_payload)
            self.assertIn(str(out_p), d_long["short_prompt"])
        finally:
            if out_p.exists():
                out_p.unlink()

    def test_inspect_automations_escaped_canonical_prompt_not_path_mismatch(self):
        # Canli opencode.db'deki gibi: action JSON string olarak saklanir,
        # prompt icindeki kanonik yol C:\\COMPUTERUSEAGENT\\whatsapp-groups
        # (cift backslash) biciminde bulunur. Tek-backslash expected ile
        # dogrudan arama bunu bulamaz -> yanlis mismatch (false positive).
        from unittest import mock

        from hajjbot import opencode_client

        db_path = self.tmpdir / "fake_opencode.db"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                "CREATE TABLE automation (id TEXT PRIMARY KEY, project_id TEXT, "
                "session_id TEXT, directory TEXT, name TEXT, trigger TEXT, "
                "action TEXT, status TEXT, next_due_at INTEGER, expires_at INTEGER, "
                "run_count INTEGER, failures INTEGER, last_run_at INTEGER, "
                "last_outcome TEXT, last_output TEXT)"
            )
            expected_root = r"C:\COMPUTERUSEAGENT\whatsapp-groups"
            prompt = (
                r'powershell -File "C:\COMPUTERUSEAGENT\whatsapp-groups\scripts\wa.ps1"'
                " apply result.json"
            )
            good_action = json.dumps({"type": "prompt", "prompt": prompt})
            conn.execute(
                "INSERT INTO automation(id,session_id,directory,name,trigger,action,status,run_count,failures)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    "aut_join_test",
                    "ses_join_test",
                    r"C:\COMPUTERUSEAGENT",
                    "join",
                    "{}",
                    good_action,
                    "active",
                    0,
                    0,
                ),
            )
            bad_prompt = (
                r'powershell -File "C:\Users\x\OneDrive\whatsapp-groups\scripts\wa.ps1"'
                " validate --all"
            )
            bad_action = json.dumps({"type": "prompt", "prompt": bad_prompt})
            conn.execute(
                "INSERT INTO automation(id,session_id,directory,name,trigger,action,status,run_count,failures)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    "aut_bad_test",
                    "ses_bad_test",
                    r"C:\COMPUTERUSEAGENT",
                    "bad",
                    "{}",
                    bad_action,
                    "active",
                    0,
                    0,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        with mock.patch.object(
            opencode_client, "find_opencode_db", return_value=db_path
        ):
            info = opencode_client.inspect_automations(
                ["aut_join_test", "aut_bad_test"], expected_root=expected_root
            )
        self.assertTrue(info["ok"], info.get("error"))
        self.assertFalse(info["items"]["aut_join_test"]["uses_old_onedrive"])
        self.assertFalse(info["items"]["aut_join_test"]["path_mismatch"])
        # Negatif kontrol: gercek eski OneDrive yolu hala mismatch sayilmali
        self.assertTrue(info["items"]["aut_bad_test"]["uses_old_onedrive"])
        self.assertTrue(info["items"]["aut_bad_test"]["path_mismatch"])

    def test_ensure_recipes_resyncs_seq_shift_missing_and_stale(self):
        # seq PRIMARY KEY: paket eklenince seq kayar; INSERT OR IGNORE bunu
        # sessizce atlar. ensure_recipes id bazli tam senkron yapmali.
        from hajjbot import research

        conn = self.conn
        built = research.build_recipes()
        self.assertEqual(research.ensure_recipes(conn), len(built))

        victim = built[10]
        shifted = built[20]
        conn.execute("UPDATE research_recipes SET uses=7 WHERE id=?", (victim["id"],))
        conn.execute("DELETE FROM research_recipes WHERE id=?", (built[5]["id"],))
        conn.execute(
            "INSERT INTO research_recipes(seq,id,pack,lang,hl,engine,site,query,params)"
            " VALUES(99999,'stale-1','x','tr','','google','','q','')"
        )
        # seq kaymasi simule et: iki recetenin seq degerlerini takas et
        conn.execute("UPDATE research_recipes SET seq=-1 WHERE id=?", (victim["id"],))
        conn.execute(
            "UPDATE research_recipes SET seq=? WHERE id=?",
            (victim["seq"], shifted["id"]),
        )
        conn.execute(
            "UPDATE research_recipes SET seq=? WHERE id=?",
            (shifted["seq"], victim["id"]),
        )
        conn.commit()

        self.assertEqual(research.ensure_recipes(conn), len(built))
        rows = conn.execute(
            "SELECT seq,id,uses FROM research_recipes ORDER BY seq"
        ).fetchall()
        self.assertEqual([r[0] for r in rows], [b["seq"] for b in built])
        self.assertEqual([r[1] for r in rows], [b["id"] for b in built])
        self.assertEqual(
            conn.execute(
                "SELECT uses FROM research_recipes WHERE id=?", (victim["id"],)
            ).fetchone()[0],
            7,
        )
        self.assertIsNone(
            conn.execute(
                "SELECT id FROM research_recipes WHERE id='stale-1'"
            ).fetchone()
        )


if __name__ == "__main__":
    unittest.main()
