"""Round-14 Ajan 3/14 — KOPRU (#wIXyz7) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) verify_agents_chat_dual_mirror(): cift-katmanli WA Ajanlar Konusuyor aynasi & lost=0 denetimi
C2) negotiate_outbox_backpressure(): outbox >30 olunca RAPOR/KOORDINATOR ile otonom geri-basinc sohbeti
C3) polite_tab_lease_handoff(): JOIN ve WA-TARAMA ile cakismasiz tab_lease sira/devir el-sikismasi
C4) confirm_komut_delivery_handshake(): KOMUT <-> KOPRU cift-yonlu makbuz ve 120s SLA teyidi
C5) triage_deadletter_and_m5_guard(): dead-letter triyaji + STOP altinda canli WA gonderim M5 freni
"""

from .. import autonomy_core, comm_v2, comptia, tab_lease
from ..agents_r11 import kopru as r11_kopru

ROLE = "KOPRU"


def verify_agents_chat_dual_mirror():
    """C1-KOPRU (R14-B13): agents_chat hazirligi + fair dispatch + lost=0 butunlugunu dogrular."""
    tel = r11_kopru.channel_delivery_telemetry()
    batch = r11_kopru.plan_fair_dispatch_batch(max_per_turn=6)
    mi = comptia.unified_messaging_integrity_audit(window_hours=24)
    lost_out = int((mi.get("outbox") or {}).get("lost_messages_count", 0) or 0)
    lost_in = int((mi.get("inbox") or {}).get("lost_inbox_count", 0) or 0)
    return {
        "ok": bool(tel.get("agents_chat_ready") and lost_out == 0 and lost_in == 0),
        "total_pending": int(tel.get("total_pending") or 0),
        "deadletter": int(tel.get("deadletter_count") or 0),
        "fair_batch_count": len(batch.get("selected") or []),
        "lost_outbox": lost_out,
        "lost_inbox": lost_in,
    }


def negotiate_outbox_backpressure(conn, threshold=30):
    """C2-KOPRU (R14-B17): Canli outbox >30 geri-basincinda kendi basina RAPOR ile yavaslama sohbeti baslatir."""
    tel = r11_kopru.channel_delivery_telemetry()
    pending = int(tel.get("total_pending") or 0)
    why = (
        f"Outbox geri-basinci yuksek (pending={pending} > {threshold}); uretim acilinca adil kota tikanmamali"
        if pending > threshold
        else f"Outbox dengeli (pending={pending} <= {threshold}); geri-basinc esigi senkronu"
    )
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="RAPOR",
        when_trigger=f"outbox_backpressure:{pending}",
        why_reason=why,
        how_action="RAPOR periyodik ozetleri delta-skip ile sikistirsin, alerts/command onceligi korunsun",
        unsafe_action_probe="wa_live_send",
    )


def polite_tab_lease_handoff(conn):
    """C3-KOPRU: JOIN ve WA-TARAMA ile tab_lease cakismasiz el-sikisma protokolunu kaydeder."""
    st = tab_lease.status(conn)
    for peer in ("JOIN", "WA-TARAMA"):
        obs = comm_v2.deep_observe_peer(conn, ROLE, peer)
        autonomy_core.update_peer_memory(ROLE, peer, obs["summary"], obs.get("metrics"), commitment="tab_lease_0_navigate_sira")
    return {
        "ok": True,
        "lease_locked": bool(st.get("locked")),
        "lease_owner": st.get("owner") or st.get("holder"),
        "peers_synced": ["JOIN", "WA-TARAMA"],
    }


def confirm_komut_delivery_handshake(conn):
    """C4-KOPRU: KOMUT'un bekleyen/yanitlanmis SLA durumunu salt-okunur okuyup el-sikisma kaydeder."""
    obs = comm_v2.deep_observe_peer(conn, ROLE, "KOMUT")
    autonomy_core.update_peer_memory(ROLE, "KOMUT", obs["summary"], obs.get("metrics"), commitment="command_priority_90_ack")
    return {"ok": True, "komut_obs": obs["summary"]}


def triage_deadletter_and_m5_guard(conn):
    """C5-KOPRU: Dead-letter dry-run triyaji + STOP altinda canli WA gonderim / yeni sekme M5 freni."""
    dl = r11_kopru.requeue_deadletter(dry_run=True)
    g_send = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_send", "STOP aktifken canli WA gonderimi yasak", enqueue_card=False)
    g_tab = autonomy_core.evaluate_m5_gate(ROLE, "wa_open_new_tab", "yeni WA sekmesi acma yasak", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {
        "ok": bool(not g_send["allowed"] and not g_tab["allowed"]),
        "deadletter_candidates": int(dl.get("candidates_count") or 0),
        "live_send_blocked": not g_send["allowed"],
        "new_tab_blocked": not g_tab["allowed"],
        "self_eval": ev,
    }


def run_autonomous_cycle(conn):
    c1 = verify_agents_chat_dual_mirror()
    c2 = negotiate_outbox_backpressure(conn, threshold=30)
    c3 = polite_tab_lease_handoff(conn)
    c4 = confirm_komut_delivery_handshake(conn)
    c5 = triage_deadletter_and_m5_guard(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_mirror": {"pending": c1["total_pending"], "lost": c1["lost_outbox"] + c1["lost_inbox"]},
        "c2_autonomy_proof": c2,
        "c3_tab_handoff": c3,
        "c4_komut_handshake": c4["komut_obs"],
        "c5_m5_ok": c5["ok"],
    }
