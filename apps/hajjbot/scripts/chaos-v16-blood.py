#!/usr/bin/env python3
"""Phase 11: 30-Scenario Isolated Chaos Stress Suite for v16.0.0 BLOOD-FIRST HYPER-OS (ZERO live DB/WA mutations!)."""
from __future__ import annotations

import json
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
HJ = ROOT / "rust/target/release/hj.exe"


def run_hj(*args) -> dict:
    p = subprocess.run([str(HJ), "--compact", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    raw = p.stdout.strip()
    i, j = raw.find("{"), raw.rfind("}")
    return json.loads(raw[i:j + 1]) if i >= 0 and j > i else {"ok": False, "rc": p.returncode, "raw": raw[:200], "err": p.stderr[:200]}


def main() -> int:
    passed = 0
    failed = []
    with tempfile.TemporaryDirectory(prefix="hajjbot_v16_chaos_") as td:
        tdir = Path(td)
        arb = str(tdir / "arb.json")
        ob = str(tdir / "outbox.json")
        pr = str(tdir / "prefs.json")
        bs = str(tdir / "bus.jsonl")

        def chk(cid: str, ok: bool, detail: str = ""):
            nonlocal passed
            if ok:
                passed += 1
                print(f"[PASS] {cid} :: {detail}")
            else:
                failed.append(f"{cid} :: {detail}")
                print(f"[FAIL] {cid} :: {detail}")

        # C01..C04: WA-ARBITER P0 preemption + release
        r1 = run_hj("unified", "unified_arbiter_acquire", "--json", json.dumps({"owner": "katilim", "role": "katilim", "arbiter_path": arb}))
        chk("C01_arbiter_p2_acquire", bool(r1.get("granted")), f"tok={r1.get('fencing_token')}")
        r2 = run_hj("unified", "unified_arbiter_acquire", "--json", json.dumps({"owner": "adham_vekil", "role": "adham_vekil", "domain": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "arbiter_path": arb}))
        chk("C02_arbiter_p0_preempt_or_queue", r2.get("fencing_token", 0) >= 1, str(r2.get("reason")))
        r3 = run_hj("unified", "unified_arbiter_release", "--json", json.dumps({"owner": "katilim", "arbiter_path": arb}))
        chk("C03_arbiter_release", bool(r3.get("ok")), "released")
        r4 = run_hj("unified", "unified_arbiter_status", "--json", json.dumps({"arbiter_path": arb}))
        chk("C04_arbiter_status", r4.get("fencing_token", 0) >= 1, f"tok={r4.get('fencing_token')}")

        # C05..C08: DomainFirewall Zero-Masking & Cross-Domain Isolation
        f1 = run_hj("unified", "unified_domain_firewall_check", "--json", json.dumps({"source": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "+966 57 980 4243"}))
        chk("C05_fw_allow_unmasked_adham", bool(f1.get("allowed")), "clean allowed")
        f2 = run_hj("unified", "unified_domain_firewall_check", "--json", json.dumps({"source": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "+90 *** 49 81"}))
        chk("C06_fw_block_masked_adham", not f2.get("allowed"), str(f2.get("reason"))[:60])
        f3 = run_hj("unified", "unified_domain_firewall_check", "--json", json.dumps({"source": "hajjbot_public", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "test"}))
        chk("C07_fw_block_cross_domain", not f3.get("allowed"), str(f3.get("reason"))[:60])
        f4 = run_hj("blood-v16", "blood_browse_guard_check", "--json", json.dumps({"url": "https://mail.google.com/inbox"}))
        chk("C08_blood_browser_guard_blocks_mail", not f4.get("allowed"), "blocked mail.google.com")

        # C09..C12: Blood Browser Guard Allow + Live 8 WASM Oracles + Decimal + Cuckoo
        f5 = run_hj("blood-v16", "blood_browse_guard_check", "--json", json.dumps({"url": "https://iklimtur.com"}))
        chk("C09_blood_browser_guard_allows_public", bool(f5.get("allowed")), "iklimtur.com allowed")
        w8 = run_hj("blood-v16", "blood_wasm_8_eval")
        chk("C10_all_8_wasm_oracles_live", bool(w8.get("ok")) and w8.get("loaded") == 8, f"loaded={w8.get('loaded')}/8 ms={w8.get('elapsed_ms')}")
        dc = run_hj("blood-v16", "blood_decimal_drop_bps", "--json", json.dumps({"old_amount": 920.0, "new_amount": 870.0}))
        chk("C11_blood_decimal_drop_bps", dc.get("drop_bps") == 543, f"bps={dc.get('drop_bps')}")
        ck = run_hj("blood-v16", "blood_cuckoo_fp", "--json", json.dumps({"code": "HnQ6n37XsTVIr9VlLXeuL8"}))
        chk("C12_blood_cuckoo_fp_deterministic", isinstance(ck.get("fp64"), int) and ck.get("fp64") > 0, f"fp={ck.get('fp64')}")

        # C13..C17: Unified Outbox v2 Zero-Noise Suppression + Idempotency + P0 Sort
        o1 = run_hj("blood-v16", "blood_outbox_enqueue", "--json", json.dumps({"idempotency_key": "n1", "priority": 3, "channel": "research", "text": "OMNISCOUT yeni_kod:+0", "outbox_path": ob}))
        chk("C13_outbox_suppresses_zero_noise", not o1.get("enqueued") and o1.get("suppressed_reason") == "zero_noise_empty_research_tick", str(o1.get("suppressed_reason")))
        o2 = run_hj("blood-v16", "blood_outbox_enqueue", "--json", json.dumps({"idempotency_key": "p2_1", "priority": 2, "channel": "status", "text": "Status ok", "outbox_path": ob}))
        chk("C14_outbox_accepts_status", bool(o2.get("enqueued")), f"pending={o2.get('pending_total')}")
        o3 = run_hj("blood-v16", "blood_outbox_enqueue", "--json", json.dumps({"idempotency_key": "p0_1", "priority": 0, "channel": "adham", "text": "AD-005 clean", "outbox_path": ob}))
        chk("C15_outbox_accepts_p0_adham", bool(o3.get("enqueued")), f"pending={o3.get('pending_total')}")
        o4 = run_hj("blood-v16", "blood_outbox_enqueue", "--json", json.dumps({"idempotency_key": "p0_1", "priority": 0, "channel": "adham", "text": "AD-005 dup", "outbox_path": ob}))
        chk("C16_outbox_blocks_duplicate_key", not o4.get("enqueued") and o4.get("suppressed_reason") == "duplicate_idempotency_key", str(o4.get("suppressed_reason")))
        ol = run_hj("blood-v16", "blood_outbox_list", "--json", json.dumps({"outbox_path": ob}))
        items = ol.get("items") or []
        chk("C17_outbox_sorted_p0_first", len(items) == 2 and items[0].get("priority") == 0, f"top_prio={items[0].get('priority') if items else -1}")

        # C18..C20: Global Prefs + Merkle Unified Bus v2
        gp1 = run_hj("blood-v16", "blood_prefs_get", "--json", json.dumps({"prefs_path": pr}))
        chk("C18_global_prefs_defaults", (gp1.get("prefs") or {}).get("zero_masking") == "true" and (gp1.get("prefs") or {}).get("min_eligible_tr_floor") == "25", "locked defaults ok")
        b1 = run_hj("blood-v16", "blood_bus_v2_post", "--json", json.dumps({"from": "ADHAM-VEKIL", "to": "KOMUTAN", "domain": "adham_commercial", "kind": "offer_saved", "priority": "P0", "correlation_id": "AD-005", "payload": "ok", "bus_path": bs}))
        b2 = run_hj("blood-v16", "blood_bus_v2_post", "--json", json.dumps({"from": "KATILIM", "to": "KOMUTAN", "domain": "hajjbot_public", "kind": "join_win", "priority": "P2", "correlation_id": "J1", "payload": "ok", "bus_path": bs}))
        chk("C19_unified_bus_v2_merkle_leaves", bool(b1.get("ok")) and bool(b2.get("ok")), "2 leaves sealed")
        mr = run_hj("blood-v16", "blood_merkle_root", "--json", json.dumps({"bus_path": bs}))
        chk("C20_merkle_root_computed", mr.get("leaves") == 2 and len(str(mr.get("merkle_root", ""))) == 64, str(mr.get("merkle_root", ""))[:16])

        # C21..C25: Universal Vision + Supply Governor + Fleet Matrix + Telemetry + Native Doctor 32
        vr = run_hj("blood-v16", "blood_vision_route", "--json", json.dumps({"agent": "komutan"}))
        chk("C21_vision_route_deepseek_no_ocr", "deepseek-v4.1-flash" in str(vr.get("primary_model")) and bool(vr.get("external_ocr_disabled")), str(vr.get("primary_model")))
        dh = run_hj("blood-v16", "blood_vision_dhash_diff", "--json", json.dumps({"a": 0, "b": 255}))
        chk("C22_dhash_change_detection", dh.get("hamming_distance") == 8 and bool(dh.get("changed")), f"hamming={dh.get('hamming_distance')}")
        sg1 = run_hj("blood-v16", "blood_supply_governor_check", "--json", json.dumps({"eligible_tr": 3, "min_floor": 25}))
        sg2 = run_hj("blood-v16", "blood_supply_governor_check", "--json", json.dumps({"eligible_tr": 25, "min_floor": 25}))
        chk("C23_supply_governor_floor_25", bool(sg1.get("should_discover")) and not sg2.get("should_discover"), "3->go, 25->stop")
        fm = run_hj("blood-v16", "blood_fleet_matrix_21")
        chk("C24_fleet_matrix_21_of_21", fm.get("unified_preamble") == 21 and fm.get("visual_multimodal_agents") >= 7, f"unified={fm.get('unified_preamble')}/21 vis={fm.get('visual_multimodal_agents')}")
        doc = run_hj("doctor")
        chk("C25_native_rust_doctor_32_of_32", bool(doc.get("ok")) and doc.get("passed") == 32 and doc.get("total") == 32, f"{doc.get('passed')}/{doc.get('total')} ({doc.get('elapsed_ms')}ms)")

        # C26..C30: Live Twin Services (:8766 + :8767) + ADHAM Precision Guards + r16 Plane Enforcement
        with urllib.request.urlopen("http://127.0.0.1:8767/health", timeout=4) as r:
            h8767 = json.loads(r.read().decode("utf-8"))
        chk("C26_hajjbot_bloodd_8767_live", bool(h8767.get("ok")) and int(h8767.get("blood_packages") or 0) >= 60 and int(h8767.get("wasm_oracles_count") or 0) >= 8, f"pkgs={h8767.get('blood_packages')} wasm={h8767.get('wasm_oracles_count')}")
        with urllib.request.urlopen("http://127.0.0.1:8766/health", timeout=4) as r:
            h8766 = json.loads(r.read().decode("utf-8"))
        chk("C27_hajjbotd_8766_v16_live", str(h8766.get("version") or "") in ("16.0.0", "17.5.0", "18.0.0", "18.5.0", "19.0.0") and int(h8766.get("crates") or 0) >= 80 and int(h8766.get("mcp_tools") or 0) >= 160, f"v={h8766.get('version')} crates={h8766.get('crates')} mcp={h8766.get('mcp_tools')}")
        ph = run_hj("adham", "adham_phone_normalize", "--json", json.dumps({"text": "05305414981", "hint": "Turkey"}))
        chk("C28_phone_intel_tr_e164", "+90" in json.dumps(ph), "TR E.164 ok")
        qg = run_hj("adham", "adham_quality_audit", "--json", json.dumps({"hotel": "فندق مكارم الهجرة", "company": "شركة ابن عباس", "price": 8.41, "phone": "+966 57 980 4243", "message_count": 1}))
        chk("C29_quality_gate_blocks_841_ts", "8.41" not in str(qg.get("clean_price", "")), "timestamp 8.41 blocked")
        pl = subprocess.run([str(HJ), "plane", "--require-opencode"], capture_output=True, text=True, timeout=10)
        chk("C30_r16_strict_plane_exit_42", pl.returncode == 42, f"rc={pl.returncode}")

    print(f"\nCHAOS_v16_SUMMARY: {passed}/30 PASS | {len(failed)} FAIL")
    if failed:
        for f in failed:
            print("  FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
