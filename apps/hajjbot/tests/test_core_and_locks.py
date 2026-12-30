# -*- coding: utf-8 -*-
"""Cekirdek is mantigi, tek-ucus kilidi, idempotent apply, cooldown, pause/resume testleri."""

import unittest

from tests._helpers import IsolatedHajjBotTest


class TestCoreAndLocks(IsolatedHajjBotTest):
    def test_counts_single_query_accuracy(self):
        from hajjbot import core

        self.add_group("CodeJoined000000000001", status="joined", name="Hac Sohbet")
        self.add_group("CodeReq000000000000002", status="requested", name="Umre Istek")
        self.add_group("CodePend00000000000003", status="pending_check", name="Umre Aday")
        self.add_group("CodeUnch00000000000004", status="unchecked", name="")
        c = core.counts(self.conn)
        self.assertEqual(c["joinedChat"], 1)
        self.assertEqual(c["requested"], 1)
        self.assertEqual(c["pendingCheck"], 1)
        self.assertEqual(c["unchecked"], 1)
        self.assertEqual(core.total_groups(self.conn), 4)

    def test_claim_single_flight_and_release_defer(self):
        from hajjbot import core

        self.add_group("CodeClaim0000000000001", status="pending_check", name="Hac 2027")
        self.add_group("CodeClaim0000000000002", status="pending_check", name="Umre 2027")

        r1 = core.claim_run(note="test-run")
        self.assertTrue(r1["claimed"])
        self.assertEqual(len(r1["next_codes"]), 2)

        # Ikinci claim busy donmeli
        r2 = core.claim_run(note="second-run")
        self.assertFalse(r2["claimed"])
        self.assertEqual(r2["reason"], "busy")

        # Ilk kodu erteleyip kilidi birak
        first_code = r1["next_codes"][0]["code"]
        rel = core.release_run(
            self.conn, note="retry timeout", defer_code=first_code, defer_seconds=600
        )
        self.assertTrue(rel["released"])
        self.assertTrue(rel["deferred"]["deferred"])

        # Ertelenen kod next_candidates'tan dusmeli
        nxt = core.next_candidates(self.conn, 5)
        self.assertEqual([x["code"] for x in nxt], [r1["next_codes"][1]["code"]])

    def test_apply_idempotent_lock_scope_and_rate_limit(self):
        from hajjbot import core

        self.add_group("CodeApply0000000000001", status="pending_check", name="Umre 1")
        self.add_group("CodeOutside00000000002", status="pending_check", name="Umre 2")

        # Kilidi yalniz 1 kodla al
        from hajjbot import config

        config.PACE["max_codes_per_run"] = 1
        cl = core.claim_run(note="scope-test")
        self.assertTrue(cl["claimed"])
        locked_code = cl["next_codes"][0]["code"]
        other_code = (
            "CodeOutside00000000002"
            if locked_code == "CodeApply0000000000001"
            else "CodeApply0000000000001"
        )

        # Kilit disi kod reddedilmeli
        with self.assertRaises(ValueError):
            core.apply_result(
                self.conn,
                {"kind": "auto", "updates": [{"code": other_code, "status": "joined"}]},
            )

        # Kilit icindeki kod basariyla uygulanmali
        payload = {
            "kind": "auto",
            "updates": [
                {
                    "code": locked_code,
                    "status": "joined",
                    "name": "Umre 1",
                    "attempt": True,
                    "duration_ms": 21000,
                }
            ],
        }
        res = core.apply_result(self.conn, payload)
        self.assertTrue(res["ok"])
        self.assertTrue(res["lock_released"])
        self.assertEqual(res["counts"]["joinedChat"], 1)
        self.assertEqual(res["guard"]["used"], 1)

        # Ayni sonuc ikinci kez uygulanamamali (idempotent hash)
        with self.assertRaises(ValueError):
            core.apply_result(self.conn, payload)

        # rate_limited otomatik stop_until yazmali
        res_rl = core.apply_result(
            self.conn,
            {
                "kind": "auto",
                "updates": [
                    {"code": other_code, "status": "rate_limited", "attempt": True}
                ],
            },
        )
        self.assertEqual(res_rl["guard"]["reason"], "stop_until")
        self.assertTrue(core.guard(self.conn)["stop_active"])

    def test_pause_resume_reaps_expired_locks(self):
        from hajjbot import agents, core, db

        self.add_group("CodePause0000000000001", status="pending_check", name="Hac TR")
        g_p = core.pause(self.conn, "bakim")
        self.assertTrue(g_p["paused"])
        self.assertFalse(g_p["can_attempt"])

        # Suresi gecmis bir ajan kilidi + sahipsiz running run simule et
        self.conn.execute(
            "INSERT INTO agent_runs(agent, started_at, status, summary) VALUES('validate', '2020-01-01T00:00:00+03:00', 'running', 'eski')"
        )
        self.conn.execute(
            "UPDATE agents SET status='running' WHERE name='validate'"
        )
        db.set_state(
            self.conn,
            "agent_lock:validate",
            {
                "token": "oldtok",
                "run_id": 1,
                "expires_at": "2020-01-01T00:05:00+03:00",
            },
        )
        self.conn.commit()

        g_r = core.resume(self.conn, "devam")
        self.assertFalse(g_r["paused"])
        self.assertGreaterEqual(g_r["reaped"]["runs_closed"], 1)
        self.assertIn("agent_lock:validate", g_r["reaped"]["locks_cleared"])
        self.assertIn("validate", g_r["reaped"]["agents_reset"])

        st = self.conn.execute(
            "SELECT status FROM agents WHERE name='validate'"
        ).fetchone()["status"]
        self.assertEqual(st, "idle")


if __name__ == "__main__":
    unittest.main()
