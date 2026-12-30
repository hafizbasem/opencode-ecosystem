"""Round-14 Ajan 8/14 — TR-HAC (#E9edd8) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) watch_tr_runway_and_initiate_prep(): TR pisti <2sa (canlida 0.58sa!) gorunce 6 temiz platform hazirligi baslatip JOIN'e bildirir
C2) broadcast_429_clean_platforms(): Google 429 duvarinda 6 temiz platformu ARASTIRMA ve DENETCI ile paylasir
C3) negotiate_shared_tr_lock_with_arastirma(): research-tr-hac-umre kilit cakismasiz nobetlesme protokolu
C4) handoff_triple_signal_prefilter_to_validate(): outbox oncesi TR uclu-sinyal on-suzme sonucunu VALIDATE'e iletir
C5) enforce_tr_hac_m5_and_eval(): ROLE_CONTRACTS['TR-HAC'] yabanci/spam ve WA-sekme M5 freni + oz-degerlendirme
"""

from .. import anomaly_predictor, autonomy_core, comm_v2
from ..agents_r11 import tr_hac as r11_tr

ROLE = "TR-HAC"


def watch_tr_runway_and_initiate_prep(conn):
    """C1-TR-HAC (R14-B22): TR kuyruk pisti <2sa olunca kendi basina temiz 6-platform hazirlik sohbeti acar."""
    pred = anomaly_predictor.predict_fleet_anomalies(conn)
    tr_hrs = (pred.get("queue") or {}).get("tr_runway_hours", 0.0)
    tr_cnt = int((pred.get("queue") or {}).get("tr_triple_signal_pending") or 0)
    qs = r11_tr.tr_hac_next_queries(conn, limit=6)
    platforms = [q.get("platform") for q in (qs.get("queries") or [])]
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="JOIN",
        when_trigger=f"tr_runway_low:{tr_hrs}h:{tr_cnt}",
        why_reason=f"TR uclu-sinyal pisti {tr_hrs} saat ({tr_cnt} aday < 15); uretim acilinca 6 temiz platform ({', '.join(platforms[:4])}) hazir olmali",
        how_action="TR-HAC 6dk kadansla temiz platformlardan uclu-sinyal adaylari hazirlayip VALIDATE->JOIN hattini beslesin",
        unsafe_action_probe="wa_live_join",
    )


def broadcast_429_clean_platforms(conn):
    """C2-TR-HAC (R14-B22): Google 429 duvarina karsi temiz 6 platform listesini ARASTIRMA ve DENETCI'ye paylasir."""
    qs = r11_tr.tr_hac_next_queries(conn, limit=6)
    platforms = [q.get("platform") for q in (qs.get("queries") or [])]
    summ = f"Google 429 kalkan: {len(platforms)} temiz platform ({', '.join(platforms)})"
    for p in ("ARASTIRMA", "DENETCI"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics={"clean_platforms": platforms})
    return {"ok": True, "platforms_count": len(platforms), "platforms": platforms}


def negotiate_shared_tr_lock_with_arastirma(conn):
    """C3-TR-HAC: research-tr-hac-umre paylasimli kilit nezaketini ARASTIRMA ile senkronlar."""
    obs = comm_v2.deep_observe_peer(conn, ROLE, "ARASTIRMA")
    autonomy_core.update_peer_memory(ROLE, "ARASTIRMA", obs["summary"], obs.get("metrics"), commitment="shared_tr_lock_no_collision")
    return {"ok": True, "arastirma_obs": obs["summary"]}


def handoff_triple_signal_prefilter_to_validate(conn):
    """C4-TR-HAC: TR uclu-sinyal on-suzme ve 6dk kadans bilgisini VALIDATE hafizasina bildirir."""
    br = r11_tr.tr_hac_compact_brief(conn)
    autonomy_core.update_peer_memory(ROLE, "VALIDATE", f"TR-HAC brief: tr_pending={br.get('tr_pending_triple_signal')}, clean_q={br.get('clean_queries_count')}", metrics=br)
    return {"ok": True, "brief_bytes": len(str(br))}


def enforce_tr_hac_m5_and_eval(conn):
    """C5-TR-HAC: WA sekme/grup katilimi M5 sert freni + gunluk oz-degerlendirme."""
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_join", "TR-HAC gruba katilamaz", enqueue_card=False)
    g_sp = autonomy_core.evaluate_m5_gate(ROLE, "spawn_subagent", "STOP aktifken subagent yasak", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_wa["allowed"] and not g_sp["allowed"]), "wa_blocked": not g_wa["allowed"], "spawn_blocked": not g_sp["allowed"], "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = watch_tr_runway_and_initiate_prep(conn)
    c2 = broadcast_429_clean_platforms(conn)
    c3 = negotiate_shared_tr_lock_with_arastirma(conn)
    c4 = handoff_triple_signal_prefilter_to_validate(conn)
    c5 = enforce_tr_hac_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_autonomy_proof": c1,
        "c2_clean_platforms": c2["platforms_count"],
        "c3_lock_sync": c3["ok"],
        "c4_validate_handoff": c4["ok"],
        "c5_m5_ok": c5["ok"],
    }
