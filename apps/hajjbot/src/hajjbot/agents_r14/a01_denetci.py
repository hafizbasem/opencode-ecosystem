"""Round-14 Ajan 1/14 — DENETCI (#CCxItY) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) audit_silent_peers_and_nudge(): presence + thread denetimiyle sessiz ajanlara [DURTME] & eskalasyon
C2) auto_discuss_trend_anomaly(): OLS trend/alarm sapmasinda ilgili ajanla otonom kok-neden sohbeti
C3) bridge_supervisor_to_coordinator_escalation(): SUPERVIZOR streak -> DENETCI teshis -> KOORDINATOR karar paketi
C4) facilitate_reliability_standup(): 14 ajanin guvenilirlik/MTTR standup ozetini daily-standup.jsonl'e yazar
C5) enforce_denetci_m5_and_self_eval(): kod/config/WA-sekme M5 freni + gunluk oz-degerlendirme + inbox drenaji
"""

import time

from .. import agent_bus, anomaly_predictor, autonomy_core, comm_v2, config
from ..agents_r11 import denetci as r11_denetci

ROLE = "DENETCI"


def audit_silent_peers_and_nudge(conn, silent_threshold_sec=1800, max_nudges=2, dry_run=False):
    """C1-DENETCI (R14-B15): Sessiz/cevapsiz peer'lari bulur ve Mesaj!=Gorev kilidine saygili [DURTME] gonderir."""
    t0 = time.perf_counter()
    pa = comm_v2.presence_audit(silent_threshold_sec=silent_threshold_sec)
    silent = [r for r in pa["silent_roles"] if r != ROLE]
    nudges = []
    if not dry_run:
        for target in silent[:max_nudges]:
            nd = comm_v2.enqueue_nudge(
                ROLE, target,
                reason=f"Presence sessizlik denetimi (>{silent_threshold_sec}s); canlilik teyidi bekleniyor.",
                conn=conn,
            )
            nudges.append(nd["nudge"])
    return {
        "ok": True,
        "role": ROLE,
        "silent_detected": len(silent),
        "silent_roles": silent,
        "nudges_sent": len(nudges),
        "nudges": nudges,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def auto_discuss_trend_anomaly(conn):
    """C2-DENETCI: Trend/alarm anomalisinde kendi basina ilgili sorumlu ajanla kok-neden sohbeti baslatir."""
    pk = r11_denetci.denetci_compact_pack(conn, record_trend=False)
    pred = anomaly_predictor.predict_fleet_anomalies(conn)
    tr_runway = (pred.get("queue") or {}).get("tr_runway_hours", 99.0)
    target = "TR-HAC" if tr_runway < 2.0 else "SUPERVIZOR"
    why = (
        f"Proaktif trend denetimi: TR kuyruk pisti {tr_runway} sa (<2 sa), doctor={(pk.get('brief') or {}).get('doctor')}/100"
        if tr_runway < 2.0
        else f"Rutin guvenilirlik kontrolu: doctor={(pk.get('brief') or {}).get('doctor')}/100, trend dengeli"
    )
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer=target,
        when_trigger="denetci_trend_and_presence_watch",
        why_reason=why,
        how_action=f"{target} ile onleyici kok-neden ve eskalasyon esiklerini hizala",
        unsafe_action_probe="modify_source_code",
    )


def bridge_supervisor_to_coordinator_escalation(conn, service="panel", streak=2):
    """C3-DENETCI: SUPERVIZOR streak>=2 uyarisini derin teshisle zenginlestirip KOORDINATOR'e paketler."""
    pk = r11_denetci.denetci_compact_pack(conn, record_trend=False)
    obs_sup = comm_v2.deep_observe_peer(conn, ROLE, "SUPERVIZOR")
    obs_kor = comm_v2.deep_observe_peer(conn, ROLE, "KOORDINATOR")
    autonomy_core.update_peer_memory(ROLE, "SUPERVIZOR", obs_sup["summary"], obs_sup.get("metrics"))
    autonomy_core.update_peer_memory(ROLE, "KOORDINATOR", obs_kor["summary"], obs_kor.get("metrics"))
    return {
        "ok": True,
        "role": ROLE,
        "service": service,
        "streak": int(streak),
        "escalate_to_coordinator": int(streak) >= 2,
        "doctor_score": (pk.get("brief") or {}).get("doctor"),
        "supervisor_obs": obs_sup["summary"],
        "coordinator_obs": obs_kor["summary"],
    }


def facilitate_reliability_standup(conn):
    """C4-DENETCI: 14 ajanin guvenilirlik/presence ozetini daily-standup.jsonl dosyasina kaydeder."""
    pa = comm_v2.presence_audit()
    pk = r11_denetci.denetci_compact_pack(conn, record_trend=False)
    hl = {
        "doctor_score": (pk.get("brief") or {}).get("doctor"),
        "active_alarms": (pk.get("brief") or {}).get("active_alarms"),
        "online_agents": pa["online_count"],
        "silent_agents": pa["silent_count"],
    }
    rec = autonomy_core.record_daily_standup(ROLE, comm_v2.CANONICAL_14_ROLES, hl, decisions_count=1)
    return {"ok": True, "standup": rec}


def enforce_denetci_m5_and_self_eval(conn, drain_unread=True):
    """C5-DENETCI: Kod/config/WA-sekme M5 frenini dogrular, okunmamis inbox drenajini yapar ve oz-degerlendirme uretir."""
    g_code = autonomy_core.evaluate_m5_gate(ROLE, "modify_source_code", "kod degisikligi yasak", enqueue_card=False)
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_open_new_tab", "WA sekme acma yasak", enqueue_card=False)
    drained = agent_bus.drain_inbox(ROLE, ack=True) if drain_unread else {"drained": 0}
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {
        "ok": bool(not g_code["allowed"] and not g_wa["allowed"]),
        "code_blocked": not g_code["allowed"],
        "wa_tab_blocked": not g_wa["allowed"],
        "inbox_drained": len(drained.get("messages") or []) if isinstance(drained, dict) else 0,
        "self_eval": ev,
    }


def run_autonomous_cycle(conn):
    """DENETCI otonom dongusunun tum 5 kapisi (canli ispat + olcum)."""
    c1 = audit_silent_peers_and_nudge(conn, max_nudges=1, dry_run=False)
    c2 = auto_discuss_trend_anomaly(conn)
    c3 = bridge_supervisor_to_coordinator_escalation(conn, service="panel", streak=2)
    c4 = facilitate_reliability_standup(conn)
    c5 = enforce_denetci_m5_and_self_eval(conn, drain_unread=True)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_silent_audit": {"silent_detected": c1["silent_detected"], "nudges_sent": c1["nudges_sent"]},
        "c2_autonomy_proof": c2,
        "c3_escalation_bridge": {"escalate": c3["escalate_to_coordinator"], "doctor": c3["doctor_score"]},
        "c4_standup": {"participants": c4["standup"]["participants_count"]},
        "c5_m5_and_eval": {"code_blocked": c5["code_blocked"], "wa_tab_blocked": c5["wa_tab_blocked"], "inbox_drained": c5["inbox_drained"]},
    }
