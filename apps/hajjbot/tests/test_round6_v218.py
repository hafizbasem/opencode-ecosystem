# -*- coding: utf-8 -*-
"""Round 6 Mega Paket (HajjBot v2.18.0) kapsamli test paketi — K1..K6, O1..O5, Ku1..Ku6 + A1..A36.

Kapsam:
- A1 + K5: TR-only research_policy (sahte circuit breaker firtinasi sifir) + query_intel 4-yonlu kok neden + 493 recete rotasyonu
- A4: siki motor 429 ayristirma (Brave429 websearch'i zehirlemez) + source_health cap<=8 & 3sa oto-iyilesme
- K2: browse_health tarihce kaydi + verify_and_heal_post_reload()
- K3: browser/tab_wake.js 12sn timeout + navigasyonsuz wake darbesi (0 browse.navigate) Node.js testi
- K4: gercek cok-islemcikli (multi-thread) try_acquire_atomic yaris testi + join(100) pre-emption yield sinyali + idle_skip
- O1: loops.py retire_legacy_loop & audit_loop_vs_automation_conflicts()
- O2: browser/wa_lists_flow.js kalici checkpoint devam + dilimler arasi join yield Node.js testi
- O3: browser/create_groups_flow.js 6-hata-modu (QR, parseJsonLoose, viewport, wrapper, isim alani, Submit image) Node.js regresyon testi
- O5 + A3: comptia_bridge_code.js kanal oncelik siralamasi (alerts > agents_chat) + list_shifted 2-tekrar + missing_chat failOutboxSingle
- Ku4 + A20: CHANNEL_CONTRACT kodda zorlama (research_digest otomatik research kanalina yonlenir)
- Ku5 + A21: ROLE_CONTEXT_BUDGETS + context_budget_compliance_report()
- Ku6 + A22: wa_auth_assist (kamerasiz telefon-kodu rehberi + TTL<=120sn ephemeral QR oto-silme)
- A23 + A26 + A8 + A9: 18-degismezli doctor.run_doctor(fix=True), tail_jsonl_fast, prune_archives_and_reports, dedupe_pending_names_audit
"""

import concurrent.futures
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from hajjbot import (  # noqa: E402
    agents,
    browse_health,
    cli,
    comptia,
    config,
    db,
    doctor,
    efficiency,
    loops,
    maintenance,
    priority,
    query_intel,
    research,
    tab_lease,
    token_economy,
    wa_auth_assist,
)


class Round6MegaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)
        for sub in ("data", "logs/ajan-sohbet", "inbox/outbox", "inbox/archive", "reports", "research", "lists"):
            (self.tmp_root / sub).mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "config.json", self.tmp_root / "config.json")
        shutil.copy(ROOT / "research" / "AGENT_TEMPLATE.md", self.tmp_root / "research" / "AGENT_TEMPLATE.md")
        self._orig_root = config.ROOT
        self._orig_cfg = dict(config.CONFIG)
        self._orig_pace = dict(config.PACE)
        config.ROOT = self.tmp_root
        config.CONFIG = json.loads((self.tmp_root / "config.json").read_text(encoding="utf-8"))
        config.PACE = config.CONFIG["pace"]
        self.conn = db.connect()
        db.init_db(self.conn, force=True)
        agents.ensure_agents(self.conn)
        research.ensure_recipes(self.conn)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass
        config.ROOT = self._orig_root
        config.CONFIG = self._orig_cfg
        config.PACE = self._orig_pace
        self._tmp.cleanup()

    def _add_group(self, code, name, status="pending_check", lang="tr"):
        now_s = config.now_iso()
        self.conn.execute(
            "INSERT INTO groups(code,url,name,lang,region,source,status,found_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (code, f"https://chat.whatsapp.com/{code}", name, lang, "TR", "websearch", status, now_s, now_s, now_s),
        )

    def test_r6_a1_k5_tr_only_policy_zero_circuit_storm_and_query_intel(self):
        # 1) TR-only politika yabanci paketleri ASLA kilitlemez ve eski politika devre kesicilerini temizler
        db.set_state(
            self.conn,
            "circuit_breaker",
            {"research-bn-southasia": {"consecutive_errors": 3, "open_until": (config.now() + timedelta(minutes=5)).isoformat(), "last_error": "TR-only kural: dil paketi spawn edilmedi"}},
        )
        self.conn.commit()
        pol = agents.set_research_policy(self.conn, mode="tr_only", note="test-tr-only")
        self.assertTrue(pol["ok"])
        self.assertIn("research-bn-southasia", pol["cleared_policy_circuits"])

        for _ in range(5):
            cl = agents.next_research_agent(self.conn, enforce_backpressure=False)
            self.assertTrue(cl["claimed"])
            self.assertIn(cl["pack"], agents.TR_ONLY_PACKS)
            self.assertNotIn(cl["pack"], ("bn-southasia", "eu-diaspora", "ar-gulf"))

        # Politika reddi gelirse devre kesici ASLA acilmamali!
        cl2 = agents.acquire(self.conn, "research-eu-diaspora", 120)
        for _ in range(4):
            agents.finish_agent(self.conn, "research-eu-diaspora", token=cl2.get("token"), status="error", summary="TR-only kural: dil paketi spawn edilmedi", force=True)
        cb = db.get_state(self.conn, "circuit_breaker", {}) or {}
        self.assertNotIn("research-eu-diaspora", cb)

        # 2) K5: 4-yonlu kok neden ayirimi + A6: 493 recetenin gercekten tuketilmesi
        r1 = query_intel.record_query_outcome(self.conn, "tr-hac-umre", "brave", found=0, added=0, outcome="429")
        r2 = query_intel.record_query_outcome(self.conn, "tr-hac-umre", "websearch", found=10, added=0, dupes=9, outcome="ok")
        r3 = query_intel.record_query_outcome(self.conn, "tr-hac-umre", "ecosia", found=0, added=0, dupes=0, outcome="ok")
        r4 = query_intel.record_query_outcome(self.conn, "tr-hac-umre", "facebook", found=4, added=3, dupes=1, outcome="ok")
        self.assertEqual(r1["classification"], "engine_429_blocked")
        self.assertEqual(r2["classification"], "candidate_exhaustion")
        self.assertEqual(r3["classification"], "source_blindness")
        self.assertEqual(r4["classification"], "productive")

        # Kompakt prompt artik research_recipes'ten doner ve uses>0 yapar!
        _ = research.render_agent_prompt("tr-hac-umre", conn=self.conn, compact=True)
        diag = query_intel.diagnose_pack_yield(self.conn, pack="tr-hac-umre")
        self.assertTrue(diag["ok"])
        self.assertGreater(diag["recipes_used"], 0)

    def test_r6_a4_strict_engine_429_attribution_and_decay(self):
        # Brave429 gecen ozet websearch'i ZEHIRLEMEMELI!
        cl = agents.acquire(self.conn, "research-tiktok-hajj", 120)
        agents.finish_agent(
            self.conn,
            "research-tiktok-hajj",
            token=cl["token"],
            status="done",
            summary="0 kod - websearch normal, Brave429 Ecosia 403",
        )
        sh = db.get_state(self.conn, "source_health", {}) or {}
        self.assertIn("brave", sh)
        self.assertEqual(sh["brave"]["rate_429"], 1)
        self.assertEqual((sh.get("websearch") or {}).get("rate_429", 0), 0)

        # consecutive_blocks tavani <= 8 (asla 207 olmaz!) + 3sa oto-iyilesme
        for _ in range(15):
            efficiency.record_source_outcome(self.conn, "duckduckgo", outcome="429")
        sh2 = db.get_state(self.conn, "source_health", {}) or {}
        self.assertLessEqual(sh2["duckduckgo"]["consecutive_blocks"], 8)
        old_ts = (config.now() - timedelta(hours=4)).isoformat(timespec="seconds")
        sh2["duckduckgo"]["last_at"] = old_ts
        sh2["duckduckgo"]["cooldown_until"] = old_ts
        db.set_state(self.conn, "source_health", sh2)
        self.conn.commit()
        rep = efficiency.get_source_health(self.conn)
        ddg = next(x for x in rep["sources"] if x["source"] == "duckduckgo")
        self.assertEqual(ddg["consecutive_blocks"], 0)

    def test_r6_k4_concurrent_try_acquire_race_yield_and_idle_skip(self):
        # 1) Cok-islemcikli gercek SQLite BEGIN IMMEDIATE yaris testi: 8 paralel istekten YALNIZ 1'i kazanmali!
        def _race(i):
            return tab_lease.try_acquire_atomic(f"worker{i}", lease_seconds=60, purpose="race")

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(_race, range(8)))
        winners = [r for r in results if r.get("acquired")]
        self.assertEqual(len(winners), 1, f"Cift sekme kirasi olustu! {results}")
        tab_lease.release(self.conn, winners[0]["owner"], token=winners[0]["token"], force=True)

        # 2) Pre-emption yield sinyali: bridge (80) tutarken join (100) gelince bridge heartbeat should_yield=True alir!
        b = tab_lease.try_acquire(self.conn, "bridge", lease_seconds=90)
        self.assertTrue(b["acquired"])
        j = tab_lease.acquire(self.conn, "join", lease_seconds=120)
        self.assertFalse(j["acquired"])
        self.assertTrue(j["yield_signaled"])
        hb = tab_lease.heartbeat(self.conn, "bridge", b["token"])
        self.assertTrue(hb["ok"])
        self.assertTrue(hb["should_yield"])
        self.assertEqual(hb["yield_to"], "join")

        # 3) Genellestirilmis idle_skip: liste/wa_scan join kuyruktayken sekme almaz!
        sk = tab_lease.should_skip_wa_turn(self.conn, "liste")
        self.assertTrue(sk["skip"])
        self.assertEqual(sk["reason"], "join_waiting_in_queue")

    def test_r6_k3_o2_o3_o5_nodejs_flows_wake_checkpoint_create_and_bridge(self):
        # 1) K3: browser/tab_wake.js timeout + wake pulse (0 browse.navigate)
        tw_p = str(ROOT / "browser" / "tab_wake.js").replace("\\", "\\\\")
        tw_src = (ROOT / "browser" / "tab_wake.js").read_text(encoding="utf-8")
        self.assertNotIn("tools.browse.navigate", tw_src)
        node_k3 = (
            f"const tw=require('{tw_p}');"
            "(async()=>{"
            "  let calls=0;"
            "  const r=await tw.ensureWaTabAwake({"
            "    evalExpr:async(e)=>{"
            "      calls++;"
            "      if(calls===1) return JSON.stringify({ok:true,pane:false,qr:false});"
            "      if(calls===2) return JSON.stringify({woke:true,pane:true,nudged:true});"
            "      return JSON.stringify({ok:true,pane:true,qr:false});"
            "    }"
            "  });"
            "  const to=await tw.evalWithTimeout(()=>new Promise(()=>{}),'x',500);"
            "  console.log(JSON.stringify({r,to,calls}));"
            "})();"
        )
        p1 = subprocess.run(["node", "-e", node_k3], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(p1.returncode, 0, p1.stderr)
        d1 = json.loads(p1.stdout.strip().splitlines()[-1])
        self.assertTrue(d1["r"]["ok"])
        self.assertEqual(d1["r"]["woke_via"], "focus_microscroll_pulse")
        self.assertTrue(d1["to"]["timeout"])

        # 2) O2: wa_lists_flow.js kalici checkpoint + join yield testi
        wl_p = str(ROOT / "browser" / "wa_lists_flow.js").replace("\\", "\\\\")
        node_o2 = (
            f"const wl=require('{wl_p}');"
            "(async()=>{"
            "  const saved={};"
            "  let hbCalls=0;"
            "  const ctx={"
            "    acquireLease:async()=>({acquired:true,token:'t1'}),"
            "    releaseLease:async()=>({ok:true}),"
            "    heartbeatLease:async()=>{hbCalls++; return {ok:true,should_yield:true,yield_to:'join'};},"
            "    loadProgress:async()=>({done:['Uye 1']}),"
            "    saveProgress:async(k,v)=>{saved[k]=v;},"
            "    openListEditor:async()=>{},"
            "    typePickerSearch:async()=>{},"
            "    clickAt:async()=>{},"
            "    evalExpr:async()=>JSON.stringify({found:true,x:10,y:10,already_checked:false})"
            "  };"
            "  const res=await wl.syncListMembersChunked(ctx,'Arapca',['Uye 1','Uye 2','Uye 3','Uye 4'],{chunkSize:2});"
            "  console.log(JSON.stringify({res,saved,hbCalls}));"
            "})();"
        )
        p2 = subprocess.run(["node", "-e", node_o2], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        d2 = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertEqual(d2["res"]["summary"]["resumed_skipped"], 1)
        self.assertEqual(len(d2["res"]["summary"]["added"]), 2)
        self.assertTrue(d2["res"]["summary"]["yielded_for_higher_priority"])
        self.assertEqual(d2["res"]["summary"]["yield_to"], "join")
        self.assertIn("Arapca", d2["saved"])

        # 3) O3: create_groups_flow.js 6-hata-modu sozlesme & syntax dogrulamasi (QR erken tespit, parseJsonLoose, viewport, wrapper, isim alani, Submit image)
        cg_src = (ROOT / "browser" / "create_groups_flow.js").read_text(encoding="utf-8")
        self.assertNotIn("tools.browse.navigate", cg_src)
        for marker in ("wa_qr_required_no_recreate", "parseJsonLoose", "outside_viewport", "__createGroupResult", "group-subject-input", "Submit image"):
            self.assertIn(marker, cg_src)
        p3 = subprocess.run(
            ["node", "-e", "const fs=require('fs'); const s=fs.readFileSync(process.argv[1],'utf8'); new Function('return async function(tools){\\n'+s+'\\n}'); console.log('CG_OK');", str(ROOT / "browser" / "create_groups_flow.js")],
            capture_output=True, text=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(p3.returncode, 0, p3.stderr)

        # 4) O5 + A3: comptia_bridge_code.js kanal onceligi + list_shifted retry + yield + failOutboxSingle
        br_src = (ROOT / "scripts" / "comptia_bridge_code.js").read_text(encoding="utf-8")
        self.assertIn("CH_PRIORITY", br_src)
        self.assertIn("shTry < 2", br_src)
        self.assertIn("hb.should_yield", br_src)
        self.assertIn('failOutboxSingle(msg.id, "open:"', br_src)

    def test_r6_k2_o1_ku4_ku5_ku6_doctor_and_hygiene(self):
        # 1) K2: browse_health tarihce + verify_and_heal_post_reload mock
        with mock.patch.object(browse_health, "check_relay_health", return_value={"ok": True, "state": "healthy", "active_targets": 1, "probe": {"ok": True, "reason": "ok"}, "recovery_plan": {"tier": 0}}):
            vh = browse_health.verify_and_heal_post_reload(conn=self.conn, max_attempts=2)
            self.assertTrue(vh["ok"])
            self.assertFalse(vh["healed"])
        self.assertGreaterEqual(len(browse_health.recent_health_history()), 1)

        # 2) O1: legacy loop emeklilik & cakisma tespiti
        r_ret = loops.retire_legacy_loop("supervisor_legacy", reason="migrated_to_aut")
        self.assertTrue(r_ret["ok"] and r_ret["retired"])
        conf = loops.audit_loop_vs_automation_conflicts(db_path=self.tmp_root / "no_db.sqlite")
        self.assertTrue(conf["ok"])
        self.assertIn("supervisor_legacy", conf["retired_loops"])

        # 3) Ku4 + A20: CHANNEL_CONTRACT kodda zorlama (status'a gonderilen arastirma raporu otomatik research'e doner!)
        item = comptia.queue_message("[ARAŞTIRMA #yDdyTc] Paket verimi: +12 yeni kod", kind="status", channel="status")
        self.assertEqual(item["channel"], "research")
        self.assertEqual((item.get("meta") or {}).get("contract_rerouted_from"), "status")

        # 4) Ku5: rol baglam butcesi uyumu
        mdb = self.tmp_root / "mock_oc_r6.db"
        mc = sqlite3.connect(str(mdb))
        mc.execute("CREATE TABLE automation (id TEXT, name TEXT, status TEXT, session_id TEXT, trigger TEXT)")
        mc.execute("CREATE TABLE session_v2 (id TEXT, parent_id TEXT, title TEXT, directory TEXT, tokens_input INT, tokens_output INT, tokens_cache_read INT, time_created INT, time_updated INT, time_busy INT, time_idle INT, time_archived INT)")
        mc.execute("CREATE TABLE session_message (id TEXT, session_id TEXT, time_created INT, data TEXT)")
        now_ms = int(time.time() * 1000)
        mc.execute("INSERT INTO automation VALUES ('aut_sup','Süpervizör','active','ses_sup_123456','{\"every\":\"3m\"}')")
        mc.execute("INSERT INTO session_v2 VALUES ('ses_sup_123456',NULL,'HajjBot · Süpervizör #123456','C:/COMPUTERUSEAGENT',1000,500,250000,?,?,?,?,NULL)", (now_ms, now_ms, 0, now_ms))
        mc.execute("INSERT INTO session_message VALUES ('m1','ses_sup_123456',?,?)", (now_ms - 10000, json.dumps({"tokens": {"input": 500, "output": 200, "cache": {"read": 250000, "write": 100}}})))
        mc.commit()
        mc.close()
        bud = token_economy.context_budget_compliance_report(db_path=mdb, hours=24)
        self.assertTrue(bud["ok"])
        self.assertEqual(bud["over_budget_count"], 1)
        self.assertEqual(bud["over_budget"][0]["role"], "supervisor")

        # 5) Ku6: wa_auth_assist ephemeral QR + auto-purge
        dummy_png = self.tmp_root / "dummy.png"
        dummy_png.write_bytes(b"\x89PNG\r\n\x1a\n1234")
        st_qr = wa_auth_assist.store_ephemeral_qr(dummy_png, ttl_seconds=60)
        self.assertTrue(st_qr["ok"])
        aa = wa_auth_assist.auth_assist_status(self.conn)
        self.assertEqual(aa["primary_remote_method"], "phone_number_8char_code")
        self.assertTrue(aa["fallback_qr_policy"]["ephemeral_qr"]["available"])
        pg = wa_auth_assist.purge_expired_qr(force=True)
        self.assertTrue(pg["removed"])

        # 6) A26 + A8 + A9 + A23: tail_jsonl_fast, prune_archives, dedupe_pending_names, 18-degismezli doctor
        ev_f = self.tmp_root / "logs" / "events.jsonl"
        ev_f.write_text("\n".join(json.dumps({"i": i}) for i in range(50)) + "\n", encoding="utf-8")
        tail = maintenance.tail_jsonl_fast(ev_f, max_lines=5)
        self.assertEqual(len(tail), 5)
        self.assertEqual(tail[-1]["i"], 49)

        self._add_group("DUPCODE111111111111111", "Umre Kafilesi 2027")
        self._add_group("DUPCODE222222222222222", "Umre Kafilesi 2027")
        self.conn.commit()
        dup_rep = priority.dedupe_pending_names_audit(self.conn)
        self.assertEqual(dup_rep["duplicate_clusters_count"], 1)
        picked = priority.select_candidates(self.conn, limit=5)
        picked_names = [x["name"] for x in picked if x["name"] == "Umre Kafilesi 2027"]
        self.assertEqual(len(picked_names), 1)

        doc = doctor.run_doctor(self.conn, fix=True, opencode_db=mdb)
        self.assertEqual(doc["total_checks"], 18)
        self.assertIsInstance(doc["score"], int)

        # Fast CLI & Python 3.14 argparse strict check
        parser = cli.build_parser()
        self.assertIn("doctor", parser.format_help())
        h_doc, p_doc, _ = cli.execute_fast(["doctor"])
        self.assertTrue(h_doc and p_doc["total_checks"] == 18)
        h_qi, p_qi, _ = cli.execute_fast(["query-intel", "diagnose"])
        self.assertTrue(h_qi and p_qi["ok"])
        h_aa, p_aa, _ = cli.execute_fast(["auth-assist"])
        self.assertTrue(h_aa and p_aa["ok"])


if __name__ == "__main__":
    unittest.main()
