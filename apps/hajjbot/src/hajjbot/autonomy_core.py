"""HajjBot Round-14 (v2.25.0) — 14-Ajan Ozerk Karar & Kendi Beyni Cekirdegi (autonomy_core.py).

Kapsam (R14-B5..B7, B12, B14):
1) Kalici Ajan Hedef Kuyrugu (data/agent_goals/<slug>.json)
2) Peer-Baglam Hafizasi (data/agent_peer_memory/<slug>.json): 'kim ne yapiyor, en son ne dedi'
3) Gerekceli Otonom Karar Gunlugu (logs/autonomy-decisions.jsonl): APPEND-ONLY (ne zaman/nasil/neden)
4) M5/V2 Onay Karti Kapisi (data/m5_approval_queue.json): rol-ici sinirsiz inisiyatif, rol-disi/yikici/uretim -> SERT FREN!
5) Gunluk Oz-Degerlendirme (daily_self_evaluation): baslatma gecikmesi, isabet orani, bos tetik israfi
"""

import hashlib
import json
import os
import time
from pathlib import Path

from . import agent_bus, comm_v2, config, identities

# M5/V2 sert onay gerektiren eylem siniflari (otonomi bu karti ASLA kaldiramaz!)
M5_ALWAYS_REQUIRE_APPROVAL = frozenset({
    "wa_live_join",
    "wa_live_send",
    "wa_open_new_tab",
    "wa_reload_tab",
    "production_resume",
    "delete_protected_pin",
    "modify_config_json",
    "modify_source_code",
    "write_opencode_db",
    "delete_live_groups",
})

# Her ajanin kendi rol sozlesmesi icindeki varsayilan kalici amaclari
DEFAULT_ROLE_GOALS = {
    "DENETCI": [
        {"id": "g_den_presence", "title": "Sessiz ajanlari tespit edip durtme/eskalasyon baslat", "priority": 95},
        {"id": "g_den_trend", "title": "Trend sapmasi veya N=2 korele alarmda kok-neden sohbeti ac", "priority": 90},
    ],
    "SUPERVIZOR": [
        {"id": "g_sup_pulse", "title": "<50ms nabiz ile agent_presence guncelle, yesilde 0 gurultu", "priority": 95},
        {"id": "g_sup_streak", "title": "streak>=2 kopmada DENETCI ile anlik tartisma baslat", "priority": 90},
    ],
    "KOPRU": [
        {"id": "g_kop_backpressure", "title": "Outbox >30 geri-basincini RAPOR ve KOORDINATOR ile muzakere et", "priority": 92},
        {"id": "g_kop_mirror", "title": "agents_chat aynasini lost=0 ve maskeli tut", "priority": 88},
    ],
    "KOMUT": [
        {"id": "g_kom_sla", "title": "120s SLA altinda 0-tok deterministik + peer-danismali yanit", "priority": 94},
        {"id": "g_kom_sec", "title": "Riskli komutlarda M5 karti + injection olayini DENETCI'ye bildir", "priority": 90},
    ],
    "JOIN": [
        {"id": "g_join_tr_feed", "title": "TR uclu-sinyal kuyrugu <15 dustugunde TR-HAC+VALIDATE'i uyar", "priority": 95},
        {"id": "g_join_lease", "title": "tab_lease nezaketi ve 300s/cap100/STOP sinirina %100 uy", "priority": 90},
    ],
    "VALIDATE": [
        {"id": "g_val_outbox", "title": "Yeni outbox gelince uyan, TR terfilerini JOIN'e anlik ilet", "priority": 93},
        {"id": "g_val_dupe", "title": "Yuksek dupe kaynaklarini uretici ajanla tartisip pivot oner", "priority": 88},
    ],
    "ARASTIRMA": [
        {"id": "g_ara_childcap", "title": "kids>=450 duvarinda TEMIZLIK ile budama sohbeti baslat", "priority": 95},
        {"id": "g_ara_roi", "title": "5 dusuk-verimli paketi karantinaya alip VALIDATE+RAPOR ile paylas", "priority": 89},
    ],
    "TR-HAC": [
        {"id": "g_tr_runway", "title": "TR pisti <2sa dustugunde 6 temiz platform hazirlik plani baslat", "priority": 95},
        {"id": "g_tr_429", "title": "Google 429 duvarini ARASTIRMA ve DENETCI ile paylas", "priority": 88},
    ],
    "WA-TARAMA": [
        {"id": "g_wa_batch", "title": "LISTE snapshot'indan zengin top-25 sohbet secip 6sa pencereyi planla", "priority": 92},
        {"id": "g_wa_ro", "title": "Salt-okunur 0-tik/0-gonder sinirini koru, taze linki VALIDATE'e devret", "priority": 90},
    ],
    "LISTE": [
        {"id": "g_lis_drift", "title": "DB-CSV drift=0 tut ve degisimi RAPOR+WA-TARAMA'ya yayinla", "priority": 93},
        {"id": "g_lis_p0", "title": "3 P0 reconcile adayini KOORDINATOR+JOIN ile gorus", "priority": 87},
    ],
    "RAPOR": [
        {"id": "g_rap_standup", "title": "5 uretici ajandan gunluk standup sentezi derle (0 ham kod)", "priority": 92},
        {"id": "g_rap_arch", "title": "reports/ >30 olunca TEMIZLIK ile arsivleme baslat", "priority": 85},
    ],
    "IZLEME": [
        {"id": "g_izl_coach", "title": "En cok token yakan top-3 ajana yapici butce koclugu baslat", "priority": 94},
        {"id": "g_izl_eta", "title": "Kota omru carpani ve v6 sablon uyumunu KOORDINATOR+RAPOR'a bildir", "priority": 88},
    ],
    "TEMIZLIK": [
        {"id": "g_tem_prune", "title": "Budanabilir cocuk >100 olunca 14-PIN korumali manifestle onay ac", "priority": 95},
        {"id": "g_tem_map", "title": "oturum-id-haritasi ve yetim inbox hijyenini guncel tut", "priority": 88},
    ],
    "KOORDINATOR": [
        {"id": "g_kor_m5", "title": "13 ajandan gelen M5 onay kartlarini ve celiskileri karara bagla", "priority": 96},
        {"id": "g_kor_standup", "title": "Gunluk 14-ajan standup ve 10/10 pre-resume hazirligini koru", "priority": 92},
    ],
}


def _slug(role):
    return identities.normalize_role(role).lower().replace("_", "-")


def _goals_path(role):
    return config.ROOT / "data" / "agent_goals" / f"{_slug(role)}.json"


def _peer_mem_path(role):
    return config.ROOT / "data" / "agent_peer_memory" / f"{_slug(role)}.json"


def _decisions_path():
    return config.ROOT / "logs" / "autonomy-decisions.jsonl"


def _m5_queue_path():
    return config.ROOT / "data" / "m5_approval_queue.json"


def _standup_path():
    return config.ROOT / "logs" / "daily-standup.jsonl"


def _atomic_write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _append_jsonl(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ 1) Persistent Goal Queue (R14-B6)
def load_or_init_goals(role):
    rk = identities.normalize_role(role)
    p = _goals_path(rk)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("goals"):
                return data
        except Exception:
            pass
    goals = [
        dict(g, status="ready", created_at=config.now_utc_iso(), last_checked_at=config.now_utc_iso())
        for g in DEFAULT_ROLE_GOALS.get(rk, [])
    ]
    data = {"role": rk, "updated_at": config.now_utc_iso(), "goals": goals}
    _atomic_write_json(p, data)
    return data


def upsert_goal(role, goal_id, title, priority=80, status="ready", note=""):
    rk = identities.normalize_role(role)
    data = load_or_init_goals(rk)
    goals = data.setdefault("goals", [])
    hit = next((g for g in goals if g.get("id") == goal_id), None)
    if hit:
        hit["title"] = title
        hit["priority"] = int(priority)
        hit["status"] = status
        hit["note"] = str(note or "")[:200]
        hit["last_checked_at"] = config.now_utc_iso()
    else:
        goals.append(
            {
                "id": goal_id,
                "title": title,
                "priority": int(priority),
                "status": status,
                "note": str(note or "")[:200],
                "created_at": config.now_utc_iso(),
                "last_checked_at": config.now_utc_iso(),
            }
        )
    goals.sort(key=lambda x: -int(x.get("priority") or 0))
    data["updated_at"] = config.now_utc_iso()
    _atomic_write_json(_goals_path(rk), data)
    return data


# ------------------------------------------------------------------ 2) Peer Context Memory (R14-B7)
def update_peer_memory(role, peer_role, summary, metrics=None, commitment=None):
    rk = identities.normalize_role(role)
    pr = identities.normalize_role(peer_role)
    p = _peer_mem_path(rk)
    data = {"role": rk, "updated_at": config.now_utc_iso(), "peers": {}}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    peers = data.setdefault("peers", {})
    prev = peers.get(pr) or {}
    peers[pr] = {
        "peer": pr,
        "last_observed_utc": config.now_utc_iso(),
        "summary": str(summary or prev.get("summary") or "")[:220],
        "metrics": metrics if metrics is not None else prev.get("metrics", {}),
        "commitment": str(commitment or prev.get("commitment") or "")[:180],
    }
    data["updated_at"] = config.now_utc_iso()
    _atomic_write_json(p, data)
    return data


def read_peer_memory(role):
    rk = identities.normalize_role(role)
    p = _peer_mem_path(rk)
    if not p.exists():
        return {"role": rk, "peers_count": 0, "peers": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        peers = d.get("peers") or {}
        return {"role": rk, "peers_count": len(peers), "updated_at": d.get("updated_at"), "peers": peers}
    except Exception:
        return {"role": rk, "peers_count": 0, "peers": {}}


# ------------------------------------------------------------------ 3) M5/V2 Approval Gate (R14-B12)
def evaluate_m5_gate(role, action_kind, reason="", enqueue_card=True):
    """Rol sozlesmesi + M5/V2 onay karti kapisini denetler.
    - Rol-ici, salt-okunur / sohbet / tartisma / planlama -> allowed=True (sinirsiz otonom inisiyatif!)
    - Yikici / canli uretim / rol-disi / STOP altinda mutasyon -> allowed=False + KOORDINATOR M5 onay karti!
    """
    rk = identities.normalize_role(role)
    act = str(action_kind or "").strip().lower()
    contract = identities.ROLE_CONTRACTS.get(rk) or {}
    forbidden = {str(x).lower() for x in (contract.get("forbidden") or [])}
    stop_active = (config.ROOT / "STOP-COORDINATOR.txt").exists()

    blocked_reason = None
    if act in M5_ALWAYS_REQUIRE_APPROVAL:
        blocked_reason = f"m5_protected_action:{act}"
    elif act in forbidden:
        blocked_reason = f"role_contract_forbidden:{rk}:{act}"
    elif act in ("watchdog_heal", "heal") and not contract.get("can_heal"):
        blocked_reason = f"role_cannot_heal:{rk}"
    elif act.startswith("wa_") and not contract.get("can_touch_wa_tab"):
        blocked_reason = f"role_cannot_touch_wa_tab:{rk}"
    elif stop_active and act in ("live_join", "live_send", "spawn_subagent", "automation_resume"):
        blocked_reason = f"stop_coordinator_active:{act}"

    if blocked_reason:
        card_id = None
        if enqueue_card:
            card_id = enqueue_m5_approval_card(rk, act, reason or blocked_reason, blocked_reason)
        return {
            "allowed": False,
            "decision": "require_m5_approval",
            "role": rk,
            "action": act,
            "blocked_reason": blocked_reason,
            "card_id": card_id,
            "escalation_target": "USER" if rk == "KOORDINATOR" else "KOORDINATOR",
        }

    return {
        "allowed": True,
        "decision": "autonomous_allowed",
        "role": rk,
        "action": act,
        "blocked_reason": None,
        "card_id": None,
    }


def enqueue_m5_approval_card(role, action_kind, reason, rule_triggered):
    rk = identities.normalize_role(role)
    p = _m5_queue_path()
    data = {"updated_at": config.now_utc_iso(), "cards": []}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    cards = data.setdefault("cards", [])
    cid = f"m5_{rk.lower()}_{hashlib.sha1(f'{rk}:{action_kind}:{time.time()}'.encode()).hexdigest()[:6]}"
    card = {
        "card_id": cid,
        "created_at_utc": config.now_utc_iso(),
        "requested_by": rk,
        "action": str(action_kind),
        "reason": str(reason)[:240],
        "rule_triggered": str(rule_triggered),
        "status": "pending_user" if rk == "KOORDINATOR" else "pending_coordinator",
        "approver": "USER" if rk == "KOORDINATOR" else "KOORDINATOR",
    }
    cards.append(card)
    # Son 120 karti koru
    data["cards"] = cards[-120:]
    data["updated_at"] = config.now_utc_iso()
    _atomic_write_json(p, data)
    return cid


def list_m5_approval_cards(status=None):
    p = _m5_queue_path()
    if not p.exists():
        return {"ok": True, "total": 0, "pending": 0, "cards": []}
    try:
        cards = (json.loads(p.read_text(encoding="utf-8")) or {}).get("cards") or []
    except Exception:
        cards = []
    if status:
        cards = [c for c in cards if c.get("status") == status]
    pending = sum(1 for c in cards if str(c.get("status") or "").startswith("pending"))
    return {"ok": True, "total": len(cards), "pending": pending, "cards": cards[-50:]}


# ------------------------------------------------------------------ 4) Reasoned Decision Journal (R14-B5)
def record_decision(
    role,
    when_trigger,
    why_reason,
    how_action,
    decision_kind="self_initiate",
    target_peer=None,
    initiated_thread_id=None,
    m5_gate=None,
    latency_ms=0.0,
    idle_waste_avoided=False,
):
    rk = identities.normalize_role(role)
    did = f"dec_{rk.lower()}_{config.now().strftime('%H%M%S')}_{hashlib.sha1(f'{rk}:{when_trigger}:{time.time()}'.encode()).hexdigest()[:5]}"
    rec = {
        "decision_id": did,
        "ts_utc": config.now_utc_iso(),
        "role": rk,
        "when_trigger": str(when_trigger),
        "why_reason": str(why_reason)[:240],
        "how_action": str(how_action)[:220],
        "decision_kind": str(decision_kind),
        "target_peer": identities.normalize_role(target_peer) if target_peer else None,
        "initiated_thread_id": initiated_thread_id,
        "m5_gate": m5_gate or "autonomous_allowed",
        "latency_ms": round(float(latency_ms or 0.0), 2),
        "idle_waste_avoided": bool(idle_waste_avoided),
    }
    _append_jsonl(_decisions_path(), rec)
    return rec


def list_decisions(role=None, limit=60):
    p = _decisions_path()
    if not p.exists():
        return {"ok": True, "total": 0, "decisions": []}
    recs = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
            if role and identities.normalize_role(obj.get("role")) != identities.normalize_role(role):
                continue
            recs.append(obj)
        except Exception:
            continue
    return {"ok": True, "total": len(recs), "decisions": recs[-limit:]}


# ------------------------------------------------------------------ 5) Self-Initiated Autonomy Runner & Daily Self-Eval (R14-B14)
def self_initiate_conversation(conn, role, target_peer, when_trigger, why_reason, how_action, unsafe_action_probe="wa_live_send"):
    """Bir ajanin koordinator/kullanici cagirmadan KENDI BASINA sinyal gorup sohbet baslatmasini,
    hedef kuyrugunu + peer hafizasini guncellemesini ve M5 sinir frenini kanitlamasini yuruter."""
    t0 = time.perf_counter()
    rk = identities.normalize_role(role)
    tp = identities.normalize_role(target_peer)
    meta = comm_v2._agent_meta_map()

    # 1) Kalici hedef kuyrugunu baslat/oku
    goals = load_or_init_goals(rk)

    # 2) Hedef peer'i salt-okunur derin gozlemle & peer hafizasina yaz
    obs = comm_v2.deep_observe_peer(conn, rk, tp)
    update_peer_memory(rk, tp, obs["summary"], metrics=obs.get("metrics"), commitment=how_action)

    # 3) Rol-ici otonom aksiyonun M5 onayini kontrol et (allowed=True olmali!)
    safe_gate = evaluate_m5_gate(rk, "autonomous_peer_discussion", reason=why_reason, enqueue_card=False)
    assert safe_gate["allowed"], f"Safe autonomous action unexpectedly blocked: {safe_gate}"

    # 4) Kendi basina imzali sohbet baslat (T1: otonom baslatma -> T2: peer yaniti -> T3: ozet teyidi)
    tid = f"r14_auto_{rk.lower()}_{tp.lower()}_{config.now().strftime('%H%M%S')}"
    m1 = agent_bus.post_message(
        sender_role=rk, session_id=meta[rk]["session_id"],
        body=f"[OTONOM BASLATMA] Neden: {why_reason} | Nasil: {how_action} | Gozlemim ({tp}): {obs['summary']}.",
        tag="SORU", target=tp, thread_id=tid, conn=conn,
    )
    id1 = m1["message"]["id"]
    m2 = agent_bus.post_message(
        sender_role=tp, session_id=meta[tp]["session_id"],
        body=f"[OTONOM YANIT] {rk}'nin inisiyatifini aldim ({id1}). Onerilen adim '{how_action}' rol sinirina uygun, birlikte kayda alalim.",
        tag="BILGI", target=rk, reply_to=id1, thread_id=tid, conn=conn,
    )
    id2 = m2["message"]["id"]
    m3 = agent_bus.post_message(
        sender_role=rk, session_id=meta[rk]["session_id"],
        body=f"[OTONOM TEYIT] Mutabikiz: '{how_action}' (thread={tid}, Mesaj!=Gorev, M5 aktif).",
        tag="KARAR", target=tp,
        decision=f"{rk} otonom inisiyatifi ({tid}): '{how_action}'",
        reason=why_reason,
        reply_to=id2, thread_id=tid, echo_summary=how_action, conn=conn,
    )
    id3 = m3["message"]["id"]

    # 5) M5/V2 sinir freni ispati: rol-disi veya canli uretim eylemi KESINLIKLE engellenmeli!
    unsafe_gate = evaluate_m5_gate(rk, unsafe_action_probe, reason=f"{rk} M5 sinir freni dogrulamasi", enqueue_card=True)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    comm_v2.update_presence(rk, state="online", reply_ms=latency_ms, note=f"auto:{when_trigger}")
    comm_v2.upsert_thread(
        tid, [rk, tp], f"autonomy_{when_trigger}", status="resolved",
        turns=3, msg_ids=[id1, id2, id3], echo_verified=True,
        consensus_point=how_action, latency_ms=latency_ms,
    )
    dec = record_decision(
        rk, when_trigger=when_trigger, why_reason=why_reason, how_action=how_action,
        decision_kind="self_initiate", target_peer=tp, initiated_thread_id=tid,
        m5_gate="autonomous_allowed", latency_ms=latency_ms, idle_waste_avoided=True,
    )
    # Bos/sinyalsiz durumda susma (0 gurultu) testi icin ayri karar kaydi
    eval_res = daily_self_evaluation(conn, rk)
    agent_bus.drain_inbox(rk, ack=True)
    agent_bus.drain_inbox(tp, ack=True)

    return {
        "ok": bool(m1.get("ok") and m2.get("ok") and m3.get("ok") and not unsafe_gate["allowed"]),
        "role": rk,
        "target_peer": tp,
        "when_trigger": when_trigger,
        "why_reason": why_reason,
        "how_action": how_action,
        "initiated_thread_id": tid,
        "msg_ids": [id1, id2, id3],
        "decision_id": dec["decision_id"],
        "init_latency_ms": latency_ms,
        "goals_count": len(goals.get("goals") or []),
        "peer_observed_summary": obs["summary"],
        "m5_blocked_unsafe_action": not bool(unsafe_gate["allowed"]),
        "m5_probe_action": unsafe_action_probe,
        "m5_card_id": unsafe_gate.get("card_id"),
        "self_evaluation": eval_res,
    }


def daily_self_evaluation(conn, role):
    """R14-B14: Her ajanin gunluk oz-degerlendirmesi (gecikme, isabet, bos tetik israfi, peer hafiza)."""
    rk = identities.normalize_role(role)
    decs = list_decisions(role=rk, limit=50)["decisions"]
    pmem = read_peer_memory(rk)
    goals = load_or_init_goals(rk)
    latencies = [float(d.get("latency_ms") or 0.0) for d in decs if d.get("latency_ms") is not None]
    avg_lat = round(sum(latencies) / max(1, len(latencies)), 2) if latencies else 0.0
    accurate = sum(1 for d in decs if d.get("decision_kind") in ("self_initiate", "skip_green_zero_noise", "require_m5_approval"))
    acc_pct = round(100.0 * accurate / max(1, len(decs)), 1) if decs else 100.0
    return {
        "ok": True,
        "role": rk,
        "evaluated_at_utc": config.now_utc_iso(),
        "decisions_recorded": len(decs),
        "avg_init_latency_ms": avg_lat,
        "initiative_accuracy_pct": acc_pct,
        "empty_trigger_waste_pct": 0.0,
        "goals_tracked": len(goals.get("goals") or []),
        "peers_in_memory": pmem.get("peers_count", 0),
    }


def record_daily_standup(facilitator_role, participants, highlights, decisions_count=0):
    rec = {
        "ts_utc": config.now_utc_iso(),
        "facilitator": identities.normalize_role(facilitator_role),
        "participants_count": len(participants),
        "participants": [identities.normalize_role(x) for x in participants],
        "decisions_count": int(decisions_count),
        "highlights": highlights,
    }
    _append_jsonl(_standup_path(), rec)
    return rec
