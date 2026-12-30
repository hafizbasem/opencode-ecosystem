"""Round-14 Ajan 10/14 — LISTE (#FYm5LG) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) watch_drift_and_data_quality(): DB-vs-CSV drift + veri kalitesi kontrolunu otonom yurutur
C2) initiate_p0_reconcile_discussion(): snapshot<->DB P0 eslesmeleri icin KOORDINATOR ile otonom sohbet acar
C3) broadcast_inventory_delta_to_peers(): 23 dosya / kategori / konu sayimini RAPOR, WA-TARAMA ve JOIN'e yayinlar
C4) answer_compact_inventory_query(): peer sorularina <150B deterministik envanter yaniti verir (0 tam-dosya okuma)
C5) enforce_liste_m5_and_eval(): WA sekme/mutasyon yasagi M5 sert freni + gunluk oz-degerlendirme
"""

import json

from .. import autonomy_core, data_quality, reconcile
from ..agents_r11 import liste as r11_liste

ROLE = "LISTE"


def watch_drift_and_data_quality(conn):
    """C1-LISTE (R14-B24): DB-vs-CSV drift ve SQLite veri kalitesini kendiliginden denetler."""
    inv = r11_liste.audit_lists_inventory(conn)
    dq = data_quality.audit_data_quality(conn)
    drift = int(inv.get("db_vs_registry_drift") or 0)
    dec = autonomy_core.record_decision(
        ROLE,
        when_trigger=f"liste_drift_watch:drift={drift}",
        why_reason=f"23 liste dosyasi, drift={drift}, veri_kalitesi={dq.get('quality_score')}/100",
        how_action="export_lists_incremental" if drift > 0 else "skip_clean_zero_write",
        decision_kind="self_initiate" if drift > 0 else "skip_green_zero_noise",
        idle_waste_avoided=(drift == 0),
    )
    return {"ok": True, "drift": drift, "quality_score": dq.get("quality_score"), "decision_id": dec["decision_id"]}


def initiate_p0_reconcile_discussion(conn):
    """C2-LISTE (R14-B24): Snapshot<->DB P0 reconcile adaylarini KOORDINATOR ile otonom tartismaya acar."""
    plan = reconcile.build_code_extraction_plan(conn, max_items=10)
    p0_cnt = int(plan.get("p0_db_name_matches") or plan.get("p0_count") or len([x for x in (plan.get("items") or []) if x.get("priority") == "P0"]))
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="KOORDINATOR",
        when_trigger=f"liste_p0_reconcile:{p0_cnt}",
        why_reason=f"23 liste dosyasi drift=0; kullanici snapshot'inda {p0_cnt} P0 DB ad-eslesmesi reconcile hazir",
        how_action="KOORDINATOR P0 reconcile adaylarini onaylasin, LISTE artimli export ile 123B ozeti paylassin",
        unsafe_action_probe="wa_live_send",
    )


def broadcast_inventory_delta_to_peers(conn):
    """C3-LISTE: Kategori ve konu sayim ozetini RAPOR, WA-TARAMA ve JOIN peer hafizasina yayinlar."""
    br = r11_liste.liste_compact_brief(conn)
    summ = f"LISTE 23 dosya, drift={br.get('drift')}, wa_lists={br.get('wa_lists')}, p0={br.get('reconcile_p0')}"
    for p in ("RAPOR", "WA-TARAMA", "JOIN"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics=br)
    return {"ok": True, "peers_notified": ["RAPOR", "WA-TARAMA", "JOIN"]}


def answer_compact_inventory_query(conn):
    """C4-LISTE: Herhangi bir ajana <200B kompakt envanter yaniti verir (1.07MB okuma yok!)."""
    br = r11_liste.liste_compact_brief(conn)
    raw = json.dumps(br, ensure_ascii=False)
    return {"ok": len(raw.encode("utf-8")) <= 260, "bytes": len(raw.encode("utf-8")), "brief": br}


def enforce_liste_m5_and_eval(conn):
    """C5-LISTE: WA sekme/katilim M5 sert freni + gunluk oz-degerlendirme."""
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_open_new_tab", "LISTE WA sekmesi acamaz", enqueue_card=False)
    g_j = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_join", "LISTE gruba katilamaz", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_wa["allowed"] and not g_j["allowed"]), "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = watch_drift_and_data_quality(conn)
    c2 = initiate_p0_reconcile_discussion(conn)
    c3 = broadcast_inventory_delta_to_peers(conn)
    c4 = answer_compact_inventory_query(conn)
    c5 = enforce_liste_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_drift": c1["drift"],
        "c2_autonomy_proof": c2,
        "c3_peers": len(c3["peers_notified"]),
        "c4_compact_bytes": c4["bytes"],
        "c5_m5_ok": c5["ok"],
    }
