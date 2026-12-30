"""Round-14 Ajan 5/14 — JOIN (#gWwLQp) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) detect_tr_starvation_and_request_feed(): canli TR uclu-sinyal kuyrugu <15 olunca TR-HAC ile otonom besleme sohbeti acar
C2) negotiate_tab_lease_etiquette(): KOPRU ve WA-TARAMA ile cakismasiz sekme sira/devir protokolu
C3) send_quality_gate_feedback(): kalite kapisindan elenen kaynaklari ARASTIRMA/TR-HAC'a geri bildirir
C4) broadcast_join_funnel_to_peers(): katilim/donusum ozetini KOPRU, LISTE ve RAPOR hafizasina isler
C5) enforce_join_m5_guard_and_eval(): paused+STOP/300s/cap100/0-navigate M5 freni + oz-degerlendirme
"""

from .. import anomaly_predictor, autonomy_core, comm_v2, tab_lease
from ..agents_r11 import join_agent as r11_join

ROLE = "JOIN"


def detect_tr_starvation_and_request_feed(conn, min_tr_threshold=15):
    """C1-JOIN (R14-B19): Canli TR uclu-sinyal kuyrugu <15 (canlida 7!) dustugunde kendi basina TR-HAC'i uyarir."""
    pred = anomaly_predictor.predict_fleet_anomalies(conn)
    tr_cnt = int((pred.get("queue") or {}).get("tr_triple_signal_pending") or 0)
    tr_hrs = (pred.get("queue") or {}).get("tr_runway_hours", 0.0)
    why = (
        f"TR uclu-sinyal kuyrugu kritik dusuk ({tr_cnt} < {min_tr_threshold}, pist={tr_hrs} sa); uretim acilinca kuyruk biter"
        if tr_cnt < min_tr_threshold
        else f"TR uclu-sinyal kuyrugu yeterli ({tr_cnt} >= {min_tr_threshold}); besleme hizi senkronu"
    )
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="TR-HAC",
        when_trigger=f"tr_starvation_check:{tr_cnt}",
        why_reason=why,
        how_action="TR-HAC temiz 6 platformdan taze TR uclu-sinyal adaylari hazirlayip VALIDATE uzerinden beslesin",
        unsafe_action_probe="wa_live_join",
    )


def negotiate_tab_lease_etiquette(conn):
    """C2-JOIN: KOPRU ve WA-TARAMA ile tab_lease durumunu okuyup 0-navigate nezaketini kaydeder."""
    st = tab_lease.status(conn)
    for peer in ("KOPRU", "WA-TARAMA"):
        obs = comm_v2.deep_observe_peer(conn, ROLE, peer)
        autonomy_core.update_peer_memory(ROLE, peer, obs["summary"], obs.get("metrics"), commitment="staging_only_0_navigate")
    return {"ok": True, "lease_locked": bool(st.get("locked")), "peers_negotiated": ["KOPRU", "WA-TARAMA"]}


def send_quality_gate_feedback(conn):
    """C3-JOIN: Top-10 TR kuyruk kalite kapisi sonucunu ARASTIRMA ve VALIDATE hafizasina bildirir."""
    tq = r11_join.verify_top_tr_queue(conn, limit=10)
    msg = f"Top-10 TR kalite gecis orani=%{tq.get('pass_rate_pct')} (passed={tq.get('passed')}, failed={tq.get('failed')})"
    for peer in ("ARASTIRMA", "VALIDATE"):
        autonomy_core.update_peer_memory(ROLE, peer, msg, metrics={"tr_top10_pass_pct": tq.get("pass_rate_pct")})
    return {"ok": bool(tq.get("ok")), "pass_rate_pct": tq.get("pass_rate_pct"), "notified": ["ARASTIRMA", "VALIDATE"]}


def broadcast_join_funnel_to_peers(conn):
    """C4-JOIN: Guncel katilim hunisi ozetini KOPRU, LISTE ve RAPOR peer hafizasina yayinlar."""
    fn = r11_join.join_funnel_analytics(conn)
    summ = f"Join donusum=%{fn.get('conversion_rate_pct')}, skip=%{fn.get('skip_rate_pct')}"
    for peer in ("KOPRU", "LISTE", "RAPOR"):
        autonomy_core.update_peer_memory(ROLE, peer, summ, metrics={"conv_pct": fn.get("conversion_rate_pct")})
    return {"ok": True, "conversion_pct": fn.get("conversion_rate_pct"), "peers_updated": 3}


def enforce_join_m5_guard_and_eval(conn):
    """C5-JOIN: STOP altinda wa_live_join ve wa_open_new_tab M5 sert freni + oz-degerlendirme."""
    g_join = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_join", "STOP aktifken canli katilim yasak", enqueue_card=False)
    g_tab = autonomy_core.evaluate_m5_gate(ROLE, "wa_open_new_tab", "yeni WA sekme acma yasak", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_join["allowed"] and not g_tab["allowed"]), "join_blocked": not g_join["allowed"], "new_tab_blocked": not g_tab["allowed"], "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = detect_tr_starvation_and_request_feed(conn, min_tr_threshold=15)
    c2 = negotiate_tab_lease_etiquette(conn)
    c3 = send_quality_gate_feedback(conn)
    c4 = broadcast_join_funnel_to_peers(conn)
    c5 = enforce_join_m5_guard_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_autonomy_proof": c1,
        "c2_lease_etiquette": c2["ok"],
        "c3_tr_top10_pass_pct": c3["pass_rate_pct"],
        "c4_funnel_conv_pct": c4["conversion_pct"],
        "c5_m5_ok": c5["ok"],
    }
