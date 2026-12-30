"""Round-14 Ajan 7/14 — ARASTIRMA (#yDdyTc) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) negotiate_child_cap_with_temizlik(): kids>=450 duvarinda subagent dogurmak yerine TEMIZLIK ile otonom budama sohbeti acar
C2) announce_pack_roi_quarantine(): 5 karantina/pivot paketini VALIDATE ve RAPOR hafizasina bildirir
C3) coordinate_cross_pack_queries_with_tr_hac(): 24sa SHA-1 sorgu cakisma korumasini TR-HAC ile paylasir
C4) propose_next_topic_autonomously(): topics takvimi + JOIN kuyruk derinligine gore siradaki konuyu KOORDINATOR'e onerir
C5) enforce_research_m5_and_eval(): STOP altinda spawn_subagent / wa_live_join M5 freni + oz-degerlendirme
"""

from .. import autonomy_core, comm_v2, topics
from ..agents_r11 import arastirma as r11_ara

ROLE = "ARASTIRMA"


def negotiate_child_cap_with_temizlik(conn):
    """C1-ARASTIRMA (R14-B21): Cocuk oturum tavaninda kendi basina TEMIZLIK ile budama sohbeti baslatir."""
    bud = r11_ara.smart_spawn_budget(conn)
    kids = int(bud.get("child_sessions") or bud.get("kids") or 0)
    slots = int(bud.get("allowed_slots") or bud.get("slots") or 0)
    why = f"smart_spawn_budget: cocuk={kids}, izinli_slot={slots}; yeni subagent oncesi 14-PIN korumali budama sart"
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="TEMIZLIK",
        when_trigger=f"child_session_budget:kids={kids}:slots={slots}",
        why_reason=why,
        how_action="TEMIZLIK 14-PIN dislamali budama manifestini KOORDINATOR onayina sunsun, ARASTIRMA spawn=0 korusun",
        unsafe_action_probe="spawn_subagent",
    )


def announce_pack_roi_quarantine(conn):
    """C2-ARASTIRMA: 17 paket ROI karnesindeki karantina/pivot paketlerini VALIDATE ve RAPOR'a bildirir."""
    sc = r11_ara.pack_roi_scorecard(conn)
    flagged = [p.get("pack") for p in (sc.get("packs") or []) if p.get("action") in ("quarantine", "pivot")]
    summ = f"17 paket ROI: {len(flagged)} karantina/pivot ({', '.join(flagged[:5])})"
    for peer in ("VALIDATE", "RAPOR"):
        autonomy_core.update_peer_memory(ROLE, peer, summ, metrics={"flagged_count": len(flagged), "flagged": flagged[:5]})
    return {"ok": True, "flagged_count": len(flagged), "flagged": flagged}


def coordinate_cross_pack_queries_with_tr_hac(conn):
    """C3-ARASTIRMA: TR-HAC ile 24sa SHA-1 sorgu cakisma kilidi ve paylasimli paket nezaketi kurar."""
    obs = comm_v2.deep_observe_peer(conn, ROLE, "TR-HAC")
    autonomy_core.update_peer_memory(ROLE, "TR-HAC", obs["summary"], obs.get("metrics"), commitment="sha1_24h_query_dedupe_shared")
    return {"ok": True, "tr_hac_obs": obs["summary"]}


def propose_next_topic_autonomously(conn):
    """C4-ARASTIRMA: topics takvimini okuyup siradaki kesif konusunu KOORDINATOR'e onerir."""
    cal = topics.topic_discovery_calendar(conn)
    act = (topics.get_active_topic(conn) or {}).get("slug", "hac-umre")
    nxt = cal.get("next_topic") or "butce"
    autonomy_core.upsert_goal(ROLE, "g_ara_topic_prop", f"Siradaki konu onerisi: {act} -> {nxt}", priority=86, status="ready")
    autonomy_core.update_peer_memory(ROLE, "KOORDINATOR", f"Aktif konu={act}, takvim siradaki={nxt}", metrics={"active": act, "next": nxt})
    return {"ok": True, "active_topic": act, "recommended_next": nxt}


def enforce_research_m5_and_eval(conn):
    """C5-ARASTIRMA: STOP altinda spawn_subagent ve wa_live_join M5 sert freni + oz-degerlendirme."""
    g_sp = autonomy_core.evaluate_m5_gate(ROLE, "spawn_subagent", "STOP aktifken subagent dogurma yasak", enqueue_card=False)
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_join", "ARASTIRMA gruba katilamaz", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_sp["allowed"] and not g_wa["allowed"]), "spawn_blocked": not g_sp["allowed"], "wa_blocked": not g_wa["allowed"], "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = negotiate_child_cap_with_temizlik(conn)
    c2 = announce_pack_roi_quarantine(conn)
    c3 = coordinate_cross_pack_queries_with_tr_hac(conn)
    c4 = propose_next_topic_autonomously(conn)
    c5 = enforce_research_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_autonomy_proof": c1,
        "c2_flagged_packs": c2["flagged_count"],
        "c3_tr_sync_ok": c3["ok"],
        "c4_next_topic": c4["recommended_next"],
        "c5_m5_ok": c5["ok"],
    }
