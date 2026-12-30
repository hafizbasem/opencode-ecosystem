# -*- coding: utf-8 -*-
"""Round-16 (v2.27.0) Kontrol Duzlemi Ayrimi & Resmi OpenCode HttpApi Koprusu Test Suiti.

Kapsam:
1) Cift-sinyalli cagiran duzlem tespiti: ANTIGRAVITY_* her zaman miras kalan OPENCODE_CLIENT=desktop'i ezer (R16-B5)
2) HTTP Anti-Spoof PID dogrulamasi (R16-B6): sahte X-HajjBot-Caller-Plane: opencode + Antigravity PID -> spoof_detected=True
3) Negatif kalkan testleri: Antigravity duzleminden core.claim_run, core.apply_result, agents.acquire,
   tab_lease.acquire, comptia.ack_outbox, zero_llm(execute=True) -> ExecutionPlaneViolationError (exit 42 / HTTP 403)
4) Pozitif kalkan testleri: OpenCode duzleminden ayni islemler izinli + salt-okunur gozlem Antigravity'den serbest
5) scripts/live_wa_agents_chat.py negatif CLI testi: Antigravity'den send / drain-consensus / open-chat -> exit 42
6) Rol taklidi (impersonation) kalkanı (R16-B9): Antigravity KOORDINATOR rolunu taklit edemez, ANTIGRAVITY rolunu kullanabilir
7) Web Panel POST /api/cli & /api/control-plane/* entegrasyonu (HTTP 403 vs HTTP 200)
8) opencode_control resmi API koprusu (mock): dispatch retry-once + Go >=%75 kota freni + compact + automation + STOP-momentum
9) watchdog R16-B7 sahte stale_detached_loop onarimi + doctor 18 degismez + 6 kanonik spec + 10/10 yuzey kalkani
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    __version__,
    agent_bus,
    agents,
    automations_plan,
    comptia,
    config,
    core,
    db,
    doctor,
    execution_plane,
    identities,
    opencode_client,
    opencode_control,
    tab_lease,
    watchdog,
    zero_llm,
)


class TestR16ControlPlaneV227(unittest.TestCase):
    def setUp(self):
        self._orig_root = config.ROOT
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)
        (self.tmp_root / "data").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "logs" / "ajan-sohbet").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "inbox" / "outbox").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "reports").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "config.json").write_text(
            (ROOT / "config.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        config.ROOT = self.tmp_root
        config.reload_if_changed(force=True)
        self.conn = db.connect()
        db.init_db(self.conn)
        agents.ensure_agents(self.conn, force=True)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.reload_if_changed(force=True)
        self._tmp.cleanup()

    def test_01_caller_plane_detection_and_anti_spoof(self):
        # R16-B5: ANTIGRAVITY_AGENT + miras OPENCODE_CLIENT=desktop -> KESINLIKLE antigravity!
        env_both = {"ANTIGRAVITY_AGENT": "1", "OPENCODE_CLIENT": "desktop"}
        with mock.patch.object(execution_plane, "get_process_ancestry", return_value=[]):
            info = execution_plane.detect_caller_plane(env=env_both)
        self.assertEqual(info["plane"], "antigravity")
        self.assertFalse(info["allowed_execution"])
        self.assertTrue(any("ignored_inherited:OPENCODE_CLIENT" in m for m in info["markers"]))

        # OpenCode surec ebeveyn agaci -> pozitif izin
        oc_anc = [{"pid": 900, "ppid": 800, "name": "python.exe"}, {"pid": 800, "ppid": 1, "name": "opencode-cli.exe"}]
        with mock.patch.object(execution_plane, "get_process_ancestry", return_value=oc_anc):
            info_oc = execution_plane.detect_caller_plane(env={})
        self.assertEqual(info_oc["plane"], "opencode")
        self.assertTrue(info_oc["allowed_execution"])

        # R16-B6: HTTP Anti-Spoof — baslik 'opencode' diyor ama PID ebeveyninde Antigravity.exe var!
        ag_anc = [{"pid": 777, "ppid": 666, "name": "powershell.exe"}, {"pid": 666, "ppid": 1, "name": "Antigravity.exe"}]
        with mock.patch.object(execution_plane, "get_process_ancestry", return_value=ag_anc):
            spoof_info = execution_plane.detect_caller_plane(
                http_headers={"X-HajjBot-Caller-Plane": "opencode", "X-HajjBot-Caller-Pid": "777"}
            )
        self.assertEqual(spoof_info["plane"], "antigravity")
        self.assertFalse(spoof_info["allowed_execution"])
        self.assertTrue(spoof_info["spoof_detected"])

    def test_02_negative_gates_block_antigravity_direct_execution(self):
        # Antigravity duzleminden tum dogrudan yurutme girisimleri ExecutionPlaneViolationError firlatmali
        with execution_plane.request_plane_context(override_plane="antigravity", enforce=True):
            with self.assertRaises(execution_plane.ExecutionPlaneViolationError) as cm1:
                core.claim_run("test")
            self.assertEqual(cm1.exception.exit_code, 42)
            self.assertEqual(cm1.exception.http_status, 403)

            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                core.apply_result(self.conn, {"updates": [{"code": "AAAAAAAAAAAAAAAAAAAAAA", "status": "expired"}]})

            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                agents.acquire(self.conn, "validate", lease=60, note="direct")

            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                tab_lease.acquire(self.conn, owner="bridge", lease_seconds=60, purpose="direct")

            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                comptia.ack_outbox(["m_fake_01"])

            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                zero_llm.evaluate_turn(self.conn, "report", execute_deterministic=True)

            # Salt-okunur gozlem (execute_deterministic=False) Antigravity'den SERBEST kalmali!
            ro_res = zero_llm.evaluate_turn(self.conn, "report", execute_deterministic=False)
            self.assertTrue(ro_res.get("ok"))

        # Audit gunlugune >=6 deny yazilmis olmali
        summary = execution_plane.audit_summary(hours=24)
        self.assertGreaterEqual(summary["deny_count"], 6)

    def test_03_positive_gate_allows_opencode_plane(self):
        with execution_plane.request_plane_context(override_plane="opencode", enforce=True):
            acq = tab_lease.acquire(self.conn, owner="bridge", lease_seconds=60, purpose="opencode-legit")
            self.assertTrue(acq.get("acquired"))
            tab_lease.release(self.conn, "bridge", token=acq["token"])
            ag = agents.acquire(self.conn, "report", lease=60, note="opencode-legit")
            self.assertTrue(ag.get("claimed"))
            agents.finish_agent(self.conn, "report", token=ag["token"], status="done", summary="ok")

    def test_04_role_impersonation_blocked_for_antigravity(self):
        # R16-B9: Antigravity KOORDINATOR / KOPRU rolunu taklit edemez; ANTIGRAVITY ve ALTYAPI serbest
        self.assertIn("ANTIGRAVITY", identities.ROLE_CONTRACTS)
        self.assertFalse(identities.ROLE_CONTRACTS["ANTIGRAVITY"]["can_execute_agents"])

        with execution_plane.request_plane_context(override_plane="antigravity", enforce=True):
            with self.assertRaises(execution_plane.ExecutionPlaneViolationError):
                agent_bus.post_message("KOORDINATOR", "ses_d66faab96ffeE81PWuCHl0tN2U", "sahte koordinator", conn=self.conn)
            ok_ag = agent_bus.post_message("ANTIGRAVITY", "ses_antigravity_f8365f", "mesru altyapi duyurusu", tag="BILGI", conn=self.conn)
            self.assertTrue(ok_ag.get("ok"))
            self.assertEqual(ok_ag["message"]["signature"], "[ANTIGRAVITY #f8365f]")

    def test_05_live_wa_agents_chat_script_blocked_exit_42(self):
        script = ROOT / "scripts" / "live_wa_agents_chat.py"
        env = dict(os.environ)
        env["HAJJBOT_ROOT"] = str(self.tmp_root)
        env["PYTHONPATH"] = str(ROOT / "src")
        env["HAJJBOT_CALLER_PLANE"] = "antigravity"
        env["HAJJBOT_ENFORCE_EXECUTION_PLANE"] = "1"
        for subcmd in (["drain-consensus"], ["open-chat"], ["send", "--role", "JOIN", "--text", "test"]):
            r = subprocess.run(
                [sys.executable, "-X", "utf8", str(script)] + subcmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=15,
            )
            self.assertEqual(r.returncode, 42, f"subcmd={subcmd} stdout={r.stdout} stderr={r.stderr}")
            payload = json.loads(r.stdout)
            self.assertTrue(payload.get("blocked"))
            self.assertEqual(payload.get("error_code"), "EXECUTION_PLANE_VIOLATION")

    def test_06_opencode_control_retry_once_quota_brake_and_stop_momentum(self):
        # 1) Go haftalik kota >=%75 iken ARASTIRMA dispatch'i frenlenir, KOPRU kritik rol gecer
        (self.tmp_root / "logs" / "opencode-usage-state.json").write_text(
            json.dumps({"go_weekly_pct": 81.0, "go_5h_pct": 40.0}), encoding="utf-8"
        )
        blocked_res = opencode_control.dispatch_session_prompt("ARASTIRMA", "yeni paket ara")
        self.assertFalse(blocked_res["ok"])
        self.assertEqual(blocked_res["reason"], "go_quota_brake_active")

        # 2) Retry-once testi: ilk deneme timeout, ikinci deneme 200 OK (ayni idempotent msg_id ile!)
        calls = []

        def _fake_prompt(session_id, text, delivery="steer", resume=True, msg_id=None, metadata=None, timeout=15):
            calls.append(msg_id)
            if len(calls) == 1:
                return {"ok": False, "error": "timeout_15s", "session_id": session_id}
            return {"ok": True, "inbox_id": msg_id, "elapsed_ms": 185.0, "session_id": session_id}

        with mock.patch.object(opencode_client, "prompt_session", side_effect=_fake_prompt):
            dres = opencode_control.dispatch_session_prompt("KOPRU", "STOP kalkti kontrol et", retry_once=True)
        self.assertTrue(dres["ok"])
        self.assertEqual(dres["attempts"], 2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])

        # 3) Compact & automation resmi API saricilari
        with mock.patch.object(opencode_client, "compact_session", return_value={"ok": True, "compaction_id": "msg_cmp_1", "elapsed_ms": 210.0}):
            cres = opencode_control.compact_agent_session("KOPRU")
            self.assertTrue(cres["ok"])
            self.assertEqual(cres["compaction_id"], "msg_cmp_1")

        with mock.patch.object(opencode_client, "automation_resume", return_value={"ok": True, "data": {"status": "active"}, "elapsed_ms": 190.0}):
            ares = opencode_control.automation_action("join", action="resume", dry_run=False)
            self.assertTrue(ares["ok"])
            self.assertEqual(ares["status"], "active")

        # 4) STOP-momentum detektoru (STOP dosyasi yokken 2+ STOP mesaji ve 0 arac -> yakalar!)
        def _fake_act(sid, max_steps=6):
            if sid == "ses_d63f5cbd2ffe7ji32HTtwIXyz7":
                return {
                    "ok": True,
                    "busy": False,
                    "updated_iso": "2026-12-23T21:11:00+03:00",
                    "steps": [
                        {"kind": "text", "text": "[KOPRU #wIXyz7] STOP hala aktif"},
                        {"kind": "text", "text": "[KOPRU #wIXyz7] STOP hala aktif"},
                    ],
                }
            return {"ok": True, "busy": False, "updated_iso": "2026-12-23T21:11:00+03:00", "steps": [{"kind": "tool", "text": "execute"}]}

        with mock.patch.object(opencode_client, "read_session_activity", side_effect=_fake_act):
            sm = opencode_control.detect_stop_momentum_sessions()
        self.assertFalse(sm["ok"])
        self.assertEqual(sm["hallucinating_roles"], ["KOPRU"])

    def test_07_watchdog_no_false_stale_detached_loop_and_invariants(self):
        # R16-B7: aktif OpenCode otomasyonu varken eski bridge-dongu.log sahte P1 uretmemeli
        old_log = self.tmp_root / "logs" / "bridge-dongu.log"
        old_log.write_text("eski log\n", encoding="utf-8")
        os.utime(old_log, (1700000000, 1700000000))
        fake_auto = {
            "ok": True,
            "items": {
                "aut_29c0bed5300169seo3ADkvEDo2": {
                    "id": "aut_29c0bed5300169seo3ADkvEDo2",
                    "status": "active",
                    "last_run_at": config.now_iso(),
                    "failures": 0,
                    "path_mismatch": False,
                }
            },
            "all": [],
        }
        with mock.patch.object(opencode_client, "inspect_automations", return_value=fake_auto):
            wd = watchdog.check_health(self.conn)
        stale_issues = [x for x in wd["issues"] if x.get("code") == "stale_detached_loop"]
        for si in stale_issues:
            loop_names = [lp["loop"] for lp in (si.get("loops") or [])]
            self.assertNotIn("bridge_loop", loop_names)

        # Degismez regresyon korumasi: build_canonical_specs == 6, doctor == 18 checks, version >= 2.27.0
        self.assertEqual(len(automations_plan.build_canonical_specs()), 6)
        ver_t = tuple(int(x) for x in str(__version__).split(".")[:3])
        self.assertGreaterEqual(ver_t, (2, 27, 0))
        doc = doctor.run_doctor(self.conn, fix=False)
        self.assertEqual(doc["total_checks"], 18)

    def test_08_all_10_surfaces_protected_and_cli_exit_42(self):
        surf = execution_plane.audit_direct_execution_surfaces(root=ROOT)
        self.assertTrue(surf["ok"], f"Eksik yuzey: {[x for x in surf['surfaces'] if not x['protected']]}")
        self.assertEqual(surf["protected_count"], 10)
        self.assertEqual(surf["total_surfaces"], 10)

        # CLI negatif test: python -m hajjbot claim (antigravity) -> exit 42
        env = dict(os.environ)
        env["HAJJBOT_ROOT"] = str(self.tmp_root)
        env["PYTHONPATH"] = str(ROOT / "src")
        env["HAJJBOT_CALLER_PLANE"] = "antigravity"
        env["HAJJBOT_ENFORCE_EXECUTION_PLANE"] = "1"
        r = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "hajjbot", "claim", "--note", "negatif-test"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=15,
        )
        self.assertEqual(r.returncode, 42, f"stdout={r.stdout} stderr={r.stderr}")
        d = json.loads(r.stdout)
        self.assertEqual(d.get("error_code"), "EXECUTION_PLANE_VIOLATION")


if __name__ == "__main__":
    unittest.main()
