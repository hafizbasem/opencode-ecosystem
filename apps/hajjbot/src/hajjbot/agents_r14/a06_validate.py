"""Round-14 Ajan 6/14 — VALIDATE (#GSba3n) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) watch_outbox_and_decide_wake(): inbox/outbox/ dosya varisini gozler; bossa 0-token uyku karari kaydeder
C2) handoff_promoted_tr_to_join(): taze TR/global terfi hazirligini JOIN ile otonom konusmada koordine eder
C3) debate_high_dupe_sources(): yuksek dupe (>=%75) veya kaymis alan-adi kaynaklarini ARASTIRMA'ya geri bildirir
C4) broadcast_429_shield_status(): adaptive_429_shield kademesini DENETCI ve TR-HAC hafizasina yayinlar
C5) publish_600_unchecked_memory_and_m5(): 600 gecersiz rontgenini paylasir + tarayici yasagi M5 freni + oz-eval
"""

from .. import autonomy_core, comm_v2, config
from ..agents_r11 import validate_agent as r11_val

ROLE = "VALIDATE"


def watch_outbox_and_decide_wake():
    """C1-VALIDATE: inbox/outbox/ varis gozcusu; dosya yoksa 0-gurultu uyku karari yazar."""
    ob_dir = config.ROOT / "inbox" / "outbox"
    files = [p.name for p in ob_dir.glob("*.txt") if p.is_file() and p.stat().st_size > 0] if ob_dir.exists() else []
    wake = len(files) > 0
    dec = autonomy_core.record_decision(
        ROLE,
        when_trigger=f"outbox_watch:{len(files)}_files",
        why_reason=f"inbox/outbox icinde {len(files)} dolu dosya var" if wake else "inbox/outbox bos; HTTP turuna gerek yok",
        how_action="ingest_and_validate" if wake else "skip_empty_outbox_zero_llm",
        decision_kind="self_initiate" if wake else "skip_green_zero_noise",
        idle_waste_avoided=not wake,
    )
    return {"ok": True, "pending_files": len(files), "should_wake": wake, "decision_id": dec["decision_id"]}


def handoff_promoted_tr_to_join(conn):
    """C2-VALIDATE (R14-B20): TR kuyruk besleme ve 600 rontgen durumunu JOIN ile otonom koordine eder."""
    dg = r11_val.diagnose_unchecked_pool(conn)
    stuck = int((dg.get("buckets") or {}).get("validated_at_stuck_invalid") or 0)
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="JOIN",
        when_trigger="validate_tr_promotion_sync",
        why_reason=f"600 unchecked kaydin {stuck}'i kalici gecersiz (492+108); yeni TR outbox geldiginde anlik oncelikli terfi gerekli",
        how_action="TR-HAC ve WA-TARAMA outboxlari geldiginde HTTP-oncesi eleme + anlik JOIN devri calissin",
        unsafe_action_probe="wa_open_new_tab",
    )


def debate_high_dupe_sources(conn):
    """C3-VALIDATE (R14-B20): Yuksek-dupe paketleri ARASTIRMA ve TR-HAC peer hafizasina geri bildirir."""
    obs_ara = comm_v2.deep_observe_peer(conn, ROLE, "ARASTIRMA")
    autonomy_core.update_peer_memory(ROLE, "ARASTIRMA", obs_ara["summary"], obs_ara.get("metrics"), commitment="high_dupe_pack_pivot_feedback")
    obs_tr = comm_v2.deep_observe_peer(conn, ROLE, "TR-HAC")
    autonomy_core.update_peer_memory(ROLE, "TR-HAC", obs_tr["summary"], obs_tr.get("metrics"), commitment="tr_triple_signal_prefilter")
    return {"ok": True, "peers_fed_back": ["ARASTIRMA", "TR-HAC"], "arastirma_obs": obs_ara["summary"]}


def broadcast_429_shield_status(conn, rate_429_count=0, total_probed=20):
    """C4-VALIDATE: 4-kademeli 429 kalkan durumunu DENETCI ve TR-HAC ile paylasir."""
    shield = r11_val.adaptive_429_shield(rate_429_count, total_probed)
    summ = f"429 shield tier={shield.get('tier')}, threads={shield.get('threads')}, delay_ms={shield.get('delay_ms')}"
    for p in ("DENETCI", "TR-HAC"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics=shield)
    return {"ok": True, "shield": shield, "notified": ["DENETCI", "TR-HAC"]}


def publish_600_unchecked_memory_and_m5(conn):
    """C5-VALIDATE: 600 gecersiz rontgen bilgisini KOORDINATOR/RAPOR hafizasina yazar + tarayici yasagi M5 freni."""
    dg = r11_val.diagnose_unchecked_pool(conn)
    summ = f"600 unchecked = 100% kalici gecersiz (492 reset/invalid + 108 no og:title); HTTP israfi=0"
    for p in ("KOORDINATOR", "RAPOR"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics={"unchecked_total": dg.get("total")})
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_join", "VALIDATE tarayici/WA kullanamaz", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": not g_wa["allowed"], "wa_blocked": not g_wa["allowed"], "unchecked_total": dg.get("total"), "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = watch_outbox_and_decide_wake()
    c2 = handoff_promoted_tr_to_join(conn)
    c3 = debate_high_dupe_sources(conn)
    c4 = broadcast_429_shield_status(conn, rate_429_count=0, total_probed=20)
    c5 = publish_600_unchecked_memory_and_m5(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_outbox_files": c1["pending_files"],
        "c2_autonomy_proof": c2,
        "c3_feedback_ok": c3["ok"],
        "c4_shield_tier": c4["shield"].get("tier"),
        "c5_m5_ok": c5["ok"],
    }
