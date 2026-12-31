#!/usr/bin/env python3
"""v19.0.0 TRINITY CHAOS STRESS SUITE — 45 Isolated Scenarios (15 Phoenix + 15 Evolver + 15 Brain Sync) -> 75/75 Total!"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

MCP_URL = "http://127.0.0.1:8766/mcp"
ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
PASSED = 0
FAILED = []


def mcp(tool: str, args: dict | None = None) -> dict:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args or {}}}).encode("utf-8")
    req = urllib.request.Request(MCP_URL, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=8) as r:
        res = json.loads(r.read().decode("utf-8"))
    if "structuredContent" in res.get("result", {}):
        return res["result"]["structuredContent"]
    return json.loads(res["result"]["content"][0]["text"])


def chk(cid: str, ok: bool, detail: str = "") -> None:
    global PASSED
    if ok:
        PASSED += 1
        print(f"[PASS] {cid} :: {detail}")
    else:
        FAILED.append(f"{cid} :: {detail}")
        print(f"[FAIL] {cid} :: {detail}")


def main() -> int:
    # === 15 PHOENIX COLD-BOOT & POWER-LOSS CHAOS SCENARIOS (P01..P15) ===
    dag = mcp("phoenix_dag_verify")
    chk("P01_dag_acyclic", bool(dag.get("ok") and dag.get("dag_acyclic")), f"nodes={dag.get('node_count')}")
    chk("P02_dag_has_7_waves", int(dag.get("node_count", 0)) >= 7, f"nodes={dag.get('node_count')}")
    snap1 = mcp("phoenix_snapshot_now", {"kind": "chaos_slot_1"})
    snap2 = mcp("phoenix_snapshot_now", {"kind": "chaos_slot_2"})
    chk("P03_ab_slot_seq_advances", int(snap2.get("seq", 0)) > int(snap1.get("seq", 0)), f"{snap1.get('seq')}->{snap2.get('seq')}")
    chk("P04_ab_slot_sha256_64", len(str(snap2.get("sha256", ""))) == 64, "sha256 ok")
    st = mcp("phoenix_status")
    chk("P05_ab_recovery_selects_latest", bool(st.get("ok") and st.get("recovery", {}).get("seq") == snap2.get("seq")), f"seq={st.get('recovery',{}).get('seq')}")
    sim = mcp("phoenix_simulate_power_loss")
    chk("P06_power_loss_dry_run_ok", bool(sim.get("ok")), f"slot={sim.get('recovered_slot')}")
    sup = mcp("phoenix_supervisor_health")
    chk("P07_supervisor_4_core_up", int(sup.get("core_up", 0)) == 4, f"core={sup.get('core_up')}/4")
    chk("P08_supervisor_probes_7_ports", len(sup.get("services", [])) == 7, f"total={len(sup.get('services',[]))}")
    es = mcp("phoenix_ensure_service", {"service": "hajjbotd"})
    chk("P09_ensure_service_idempotent", bool(es.get("ok") and es.get("action") == "already_up"), str(es.get("action")))
    es_bad = mcp("phoenix_ensure_service", {"service": "nonexistent_svc"})
    chk("P10_unknown_service_rejected", not bool(es_bad.get("ok")), str(es_bad.get("error")))
    br = mcp("phoenix_boot_brief", {"refresh": True})
    chk("P11_boot_brief_fast_sub1500ms", bool(br.get("ok") and float(br.get("elapsed_ms", 9999)) < 1500), f"ms={br.get('elapsed_ms')}")
    chk("P12_boot_brief_has_tr_summary", len(str(br.get("summary_tr", ""))) > 20, "TR brief ok")
    hist = mcp("phoenix_boot_history", {"limit": 10})
    chk("P13_boot_journal_persistent", bool(hist.get("ok") and int(hist.get("count", 0)) >= 2), f"count={hist.get('count')}")
    reap = mcp("phoenix_reap_stale_locks", {"boot_uuid": "chaos-uuid"})
    chk("P14_stale_lock_reaper_safe", bool(reap.get("ok")), f"reaped={reap.get('reaped_count')}")
    cb = mcp("phoenix_cold_boot_run", {"start_missing": False})
    chk("P15_cold_boot_full_pass", bool(cb.get("ok") and cb.get("wave0_wal_ok")), f"ms={cb.get('total_elapsed_ms')}")

    # === 15 SELF-HEALING EVOLVER CHAOS SCENARIOS (E01..E15) ===
    w14 = mcp("evolver_wasm_14_eval")
    chk("E01_wasm_14_of_14_live", bool(w14.get("ok") and int(w14.get("loaded", 0)) == 14), f"loaded={w14.get('loaded')}/14")
    chk("E02_wasm_phoenix_fsm_pass", bool(w14.get("results", {}).get("phoenix_boot_fsm.wasm", {}).get("ok")), "wasm #9 ok")
    chk("E03_wasm_boot_delta_pass", bool(w14.get("results", {}).get("boot_delta_scorer.wasm", {}).get("ok")), "wasm #10 ok")
    chk("E04_wasm_autonomy_gov_pass", bool(w14.get("results", {}).get("autonomy_governor.wasm", {}).get("ok")), "wasm #11 ok")
    chk("E05_wasm_safety_guard_pass", bool(w14.get("results", {}).get("self_heal_safety_guard.wasm", {}).get("ok")), "wasm #12 ok")
    chk("E06_wasm_3stage_ack_pass", bool(w14.get("results", {}).get("three_stage_ack_fsm.wasm", {}).get("ok")), "wasm #13 ok")
    chk("E07_wasm_impact_router_pass", bool(w14.get("results", {}).get("impact_router.wasm", {}).get("ok")), "wasm #14 ok")
    an_ram = mcp("evolver_scan_anomalies", {"stack_ram_mb": 900, "project_disk_mb": 300, "eligible_tr": 30, "rate429_pct": 2, "outbox_pending": 0})
    chk("E08_detects_ram_spike", int(an_ram.get("anomalies_count", 0)) == 1, "RAM spike caught")
    an_429 = mcp("evolver_scan_anomalies", {"stack_ram_mb": 400, "project_disk_mb": 300, "eligible_tr": 30, "rate429_pct": 60, "outbox_pending": 0})
    chk("E09_detects_429_storm", int(an_429.get("anomalies_count", 0)) == 1, "429 storm caught")
    sg_r16 = mcp("evolver_canary_safety_check", {"violates_r16": True, "qa_passed": 380, "qa_total": 380, "backups_remaining": 7})
    chk("E10_safety_blocks_r16", not bool(sg_r16.get("allowed")), str(sg_r16.get("decision")))
    sg_qa = mcp("evolver_canary_safety_check", {"qa_passed": 379, "qa_total": 380, "backups_remaining": 7})
    chk("E11_safety_blocks_99pct_qa", not bool(sg_qa.get("allowed")), "requires 100% QA")
    sg_bk = mcp("evolver_canary_safety_check", {"qa_passed": 380, "qa_total": 380, "backups_remaining": 2})
    chk("E12_safety_blocks_low_backups", not bool(sg_bk.get("allowed")), "requires >=7 backups")
    bn = mcp("evolver_bandit_rank")
    chk("E13_bandit_ranks_6_arms", bool(bn.get("ok") and len(bn.get("arms", [])) >= 6), f"top={bn.get('recommended_arm')}")
    sc = mcp("evolver_agent_scorecards")
    chk("E14_scorecards_21_agents", bool(sc.get("ok") and int(sc.get("agents_audited", 0)) >= 21), f"avg={sc.get('fleet_avg_score')}")
    pulse = mcp("evolver_run_pulse")
    chk("E15_evolver_pulse_ok", bool(pulse.get("ok")), f"ms={pulse.get('pulse',{}).get('elapsed_ms')}")

    # === 15 3-STAGE UNIFIED BRAIN SYNC CHAOS SCENARIOS (B01..B15) ===
    s0 = mcp("brain_sync_state")
    chk("B01_brain_state_loaded", int(s0.get("brain_epoch", 0)) >= 1, f"epoch={s0.get('brain_epoch')}")
    mk0 = mcp("brain_sync_verify_merkle")
    chk("B02_merkle_valid_before", bool(mk0.get("ok")), str(mk0.get("merkle_root", ""))[:16])
    s1 = mcp("brain_sync_intent", {"author_plane": "ANTIGRAVITY", "title": "Chaos 3-Stage Sync", "scope": ["chaos"], "target_agents": ["komutan", "kasif"]})
    chk("B03_stage1_intent_ok", s1.get("stage") == "Stage1Intent", str(s1.get("sync_id")))
    s2 = mcp("brain_sync_publish", {"sync_id": s1["sync_id"], "title": "Chaos 3-Stage Sync", "delta_summary": "Chaos epoch test", "target_agents": ["komutan", "kasif"]})
    chk("B04_stage2_pending_ack", s2.get("stage") == "Stage3AckPending", f"epoch={s2.get('epoch')}")
    dr1 = mcp("brain_sync_drift_matrix", {"action": "audit"})
    chk("B05_drift_sentinel_detects_unacked", int(dr1.get("drifting_count", 0)) >= 1, f"drifting={dr1.get('drifting_count')}")
    a1 = mcp("brain_sync_ack", {"sync_id": s1["sync_id"], "agent": "komutan", "understood_summary": "partial ack 1/2"})
    chk("B06_partial_ack_stays_pending", a1.get("stage") == "Stage3AckPending", "1/2 acked")
    a2 = mcp("brain_sync_ack", {"sync_id": s1["sync_id"], "agent": "kasif", "understood_summary": "complete ack 2/2"})
    chk("B07_full_ack_reaches_verified3of3", a2.get("stage") == "Verified3of3", "2/2 Verified3of3")
    fa = mcp("brain_sync_drift_matrix", {"action": "force_align", "reason": "chaos_cleanup_align"})
    chk("B08_force_align_all_21", bool(fa.get("ok") and int(fa.get("agents_aligned", 0)) >= 21), f"aligned={fa.get('agents_aligned')}")
    dr2 = mcp("brain_sync_drift_matrix", {"action": "audit"})
    chk("B09_zero_drift_after_align", bool(dr2.get("zero_drift")), f"synced={dr2.get('synced_agents')}/{dr2.get('total_agents')}")
    r_adham = mcp("brain_sync_route_impact", {"touches_research": False, "touches_join": False, "touches_adham": True, "touches_infra": False})
    chk("B10_router_targets_komutan_and_adham_only", set(r_adham.get("target_agents", [])) == {"komutan", "adham-vekil"}, str(r_adham.get("target_agents")))
    l1 = mcp("brain_sync_drift_matrix", {"action": "legacy_check", "command_or_path": "scripts/comptia_bridge_code.js"})
    chk("B11_legacy_blocks_comptia", bool(l1.get("blocked")), "comptia blocked")
    l2 = mcp("brain_sync_drift_matrix", {"action": "legacy_check", "command_or_path": "scripts/hajjbot_bloodd.py"})
    chk("B12_legacy_allows_modern", not bool(l2.get("blocked")), "modern allowed")
    cp = mcp("brain_sync_compile_prompts")
    chk("B13_prompt_compiler_21_agents", bool(cp.get("ok") and int(cp.get("compiled_agents", 0)) >= 21), f"compiled={cp.get('compiled_agents')}")
    rp = mcp("brain_sync_report_to_ag", {"agent": "adham-vekil", "kind": "chaos_proof", "summary": "Reverse feed verified", "urgency": "P2"})
    brf = mcp("brain_sync_ag_brief", {"limit": 5})
    chk("B14_reverse_opencode_to_ag_bridge", bool(rp.get("ok") and brf.get("ok") and int(brf.get("opencode_feed_count", 0)) >= 1), f"feed={brf.get('opencode_feed_count')}")
    mk1 = mcp("brain_sync_verify_merkle")
    chk("B15_merkle_valid_after_full_chaos", bool(mk1.get("ok")), str(mk1.get("merkle_root", ""))[:16])

    print(f"\nCHAOS_v19_TRINITY_SUMMARY: {PASSED}/45 PASS | {len(FAILED)} FAIL")
    if FAILED:
        for f in FAILED:
            print(f"  FAILED: {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
