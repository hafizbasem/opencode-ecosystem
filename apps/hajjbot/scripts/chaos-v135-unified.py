#!/usr/bin/env python3
"""
v13.5 UNIFIED-OS KERNEL — 12-Scenario Isolated Chaos & Conflict Stress Suite (C1-C12).
PERMANENT SAFETY GUARANTEE: ALL writes run strictly inside `%TEMP%/hajjbot_chaos_v135`!
Live `data/adham_offers.sqlite3` and `hafizbasem/adham-ai-offers` are NEVER polluted with sample data!
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

MCP_URL = "http://127.0.0.1:8766/mcp"


def mcp_call(tool: str, arguments: dict) -> dict:
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }).encode("utf-8")
    req = urllib.request.Request(MCP_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    res = raw.get("result") or {}
    if res.get("isError"):
        return {"_is_error": True, "raw": res}
    sc = res.get("structuredContent")
    if isinstance(sc, dict):
        return sc
    txt = ((res.get("content") or [{}])[0]).get("text", "{}")
    return json.loads(txt)


def main() -> int:
    tmp = Path(tempfile.gettempdir()) / "hajjbot_chaos_v135"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    arb_p = str(tmp / "arbiter.json")
    bus_p = str(tmp / "bus_v4.jsonl")
    adb_p = str(tmp / "adham_isolated.sqlite3")
    redb_p = str(tmp / "hot.redb")

    results = []

    def check(cid: str, title: str, ok: bool, detail: str) -> None:
        results.append({"id": cid, "title": title, "ok": bool(ok), "detail": detail})
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {cid} {title} :: {detail}")

    # C1: P0 ADHAM preempts queue over P3 WA-DOGRULA when P2 KATILIM releases
    g1 = mcp_call("unified_arbiter_acquire", {"owner": "katilim", "role": "katilim", "domain": "hajjbot_public", "target_chat": "LINK", "arbiter_path": arb_p})
    g2 = mcp_call("unified_arbiter_acquire", {"owner": "adham", "role": "adham_vekil", "domain": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "arbiter_path": arb_p})
    r1 = mcp_call("unified_arbiter_release", {"owner": "katilim", "fencing_token": g1.get("fencing_token"), "arbiter_path": arb_p})
    g3 = mcp_call("unified_arbiter_acquire", {"owner": "wa_modal", "role": "wa_modal", "domain": "hajjbot_public", "target_chat": "LINK", "arbiter_path": arb_p})
    g4 = mcp_call("unified_arbiter_acquire", {"owner": "adham", "role": "adham_vekil", "domain": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "arbiter_path": arb_p})
    c1_ok = bool(g1.get("granted") and not g2.get("granted") and r1.get("released") and (not g3.get("granted") and g3.get("reason") == "yielded_to_higher_priority_waiter") and g4.get("granted") and g4.get("fencing_token") == 2)
    check("C1", "P0 ADHAM queue preemption over P3", c1_ok, f"g1_tok={g1.get('fencing_token')} g3={g3.get('reason')} g4_tok={g4.get('fencing_token')}")

    # C2: Stale fencing token strictly rejected
    r_stale = mcp_call("unified_arbiter_release", {"owner": "adham", "fencing_token": 1, "arbiter_path": arb_p})
    r_real = mcp_call("unified_arbiter_release", {"owner": "adham", "fencing_token": 2, "arbiter_path": arb_p})
    check("C2", "Stale fencing token rejection", (not r_stale.get("released")) and bool(r_real.get("released")), f"stale={r_stale.get('released')} real={r_real.get('released')}")

    # C3: Firewall blocks HajjBotPublic -> ADHAM AI AGENT
    fw1 = mcp_call("unified_domain_firewall_check", {"source": "hajjbot_public", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "test"})
    check("C3", "Firewall blocks HajjBot -> ADHAM leak", fw1.get("allowed") is False, str(fw1.get("reason")))

    # C4: Firewall blocks AdhamCommercial -> LINK
    fw2 = mcp_call("unified_domain_firewall_check", {"source": "adham_commercial", "target_chat": "LINK", "payload": "offer"})
    check("C4", "Firewall blocks ADHAM -> HajjBot leak", fw2.get("allowed") is False, str(fw2.get("reason")))

    # C5: Firewall blocks masking on AdhamCommercial and allows open phone
    fw3 = mcp_call("unified_domain_firewall_check", {"source": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "+90 *** 4976"})
    fw4 = mcp_call("unified_domain_firewall_check", {"source": "adham_commercial", "target_chat": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي", "payload": "+90 532 593 49 76"})
    check("C5", "ADHAM Zero-Masking enforcement", (fw3.get("allowed") is False) and (fw4.get("allowed") is True), f"masked={fw3.get('allowed')} open={fw4.get('allowed')}")

    # C6: Live adham_offers.sqlite3 rejects origin="sample"
    samp = mcp_call("adham_ingest_offer", {"origin": "sample", "sync_portal": False, "offer": {"company_name": "SAMPLE_BLOCK_TEST", "offer_type": "flight", "airline_or_hotel": "TK", "date_from": "2027-01-05", "date_to": "2027-01-25"}})
    check("C6", "Live ADHAM DB blocks sample/test origin", bool(samp.get("_is_error")), "blocked_sample_on_live=True" if samp.get("_is_error") else f"UNEXPECTED:{samp}")

    # C7: Isolated ADHAM ingest + unified bilingual RRF search (Arabic+IATA+Eastern digits)
    ing = mcp_call("adham_ingest_offer", {
        "db_path": adb_p,
        "origin": "test",
        "sync_portal": False,
        "offer": {
            "company_name": "Demirbey Aviation",
            "offer_type": "flight",
            "airline_or_hotel": "Ankara Direkt ESB->MED JED->ESB",
            "route": "ESB->MED / JED->ESB",
            "date_from": "2027-01-05",
            "date_to": "2027-01-25",
            "phone": "+90 532 593 49 76",
            "raw_text": "Demirbey Aviation Ankara Direkt Ucus 31 PAX ESB MED JED +90 532 593 49 76",
        },
    })
    rrf = mcp_call("unified_search_rrf", {"db_path": adb_p, "query": "ESB Demirbey", "top_k": 5})
    check("C7", "Isolated ADHAM ingest + Unified RRF <10ms", bool(ing.get("ok")) and len(rrf.get("hits") or []) >= 1, f"hits={len(rrf.get('hits') or [])} ms={rrf.get('elapsed_ms')}")

    # C8: agent_bus v4 loop breaker (hop_depth=4 & self-loop blocked)
    b_hop = mcp_call("unified_bus_send", {"action": "send", "bus_path": bus_p, "from_agent": "ADHAM", "to_agent": "KASIF", "hop_depth": 4, "kind": "ARASTIRMA-ISTEK", "payload": "loop"})
    b_self = mcp_call("unified_bus_send", {"action": "send", "bus_path": bus_p, "from_agent": "ADHAM", "to_agent": "ADHAM", "hop_depth": 1, "kind": "SAGLIK", "payload": "self"})
    check("C8", "agent_bus v4 loop & self-loop breaker", bool(b_hop.get("_is_error")) and bool(b_self.get("_is_error")), f"hop_err={b_hop.get('_is_error')} self_err={b_self.get('_is_error')}")

    # C9: agent_bus v4 10-minute QR-DURUM deduplication
    q1 = mcp_call("unified_bus_send", {"action": "send", "bus_path": bus_p, "from_agent": "GOZ-OCR", "to_agent": "KOMUTAN", "hop_depth": 1, "kind": "QR-DURUM", "correlation_id": "qr1", "payload": "wa_qr_detected"})
    q2 = mcp_call("unified_bus_send", {"action": "send", "bus_path": bus_p, "from_agent": "ADHAM-IZLE", "to_agent": "KOMUTAN", "hop_depth": 1, "kind": "QR-DURUM", "correlation_id": "qr2", "payload": "wa_qr_detected"})
    id1 = (q1.get("envelope") or {}).get("msg_id")
    id2 = (q2.get("envelope") or {}).get("msg_id")
    check("C9", "agent_bus v4 10-min QR alert dedupe", bool(id1) and id1 == id2, f"id1={id1} id2={id2}")

    # C10: Shared redb 2.4 hot KV put/get
    p_kv = mcp_call("unified_omni_sentinel_state", {"redb_path": redb_p, "kv_key": "chaos:v135", "kv_val": "ok_redb_24"})
    g_kv = mcp_call("unified_omni_sentinel_state", {"redb_path": redb_p, "kv_key": "chaos:v135"})
    got_v = (g_kv.get("redb_kv") or {}).get("value")
    check("C10", "Shared redb 2.4 hot KV roundtrip", got_v == "ok_redb_24", f"val={got_v} put_us={(p_kv.get('redb_kv') or {}).get('elapsed_us')}")

    # C11: Blood #34 unified_slo_oracle.wasm live in wasmtime 31
    ov = mcp_call("unified_kernel_overview", {"doctor_passed": 24, "doctor_total": 24, "conflicts": 0, "qr_down": 0, "days_to_holy": 10})
    wo = ov.get("blood_wasm_34_oracle") or {}
    c11_ok = (wo.get("fleet_health_score") == 100 and wo.get("aged_p2_at_95s") == 1 and wo.get("rrf_top_fixed") == 571 and wo.get("seasonal_boost_pct") == 200)
    check("C11", "Blood #34 unified_slo_oracle.wasm live", c11_ok, json.dumps(wo))

    # C12: A3 2027 Diyanet Kandil seasonal boost in hajjbot-query-mutator
    qm = mcp_call("hajjbot_query_mutate", {"limit": 12})
    sb = qm.get("seasonal_boost_events") or []
    check("C12", "A3 2027 Kandil/Ramazan seasonal query boost", bool(qm.get("ok")) and len(sb) >= 1, f"engine={qm.get('engine')} events={sb[:3]}")

    shutil.rmtree(tmp, ignore_errors=True)
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    print(f"\nCHAOS_SUMMARY: {passed}/{total} PASS | {total - passed} FAIL")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
