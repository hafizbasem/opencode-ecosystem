"""Round-14 Ajan 11/14 — RAPOR (#WkZb1G) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) synthesize_5_agent_standup(): LISTE, IZLEME, JOIN, VALIDATE ve ARASTIRMA ozetlerini birlestirir
C2) decide_delta_publish(): degisim yoksa 0-yazim/0-mesaj susar; delta varsa yayin karari acar
C3) audit_masking_before_broadcast(): report-latest ve ozet metinde 0 ham davet kodu garantisi
C4) coordinate_report_archive_with_temizlik(): reports/ >30 (canlida 43!) olunca TEMIZLIK ile otonom arsiv sohbeti acar
C5) answer_executive_kpi_and_m5(): 4-konulu KPI yaniti + DB mutasyon/tarayici M5 freni + oz-eval
"""

from .. import autonomy_core, comm_v2, config
from ..agents_r11 import rapor as r11_rapor

ROLE = "RAPOR"


def synthesize_5_agent_standup(conn):
    """C1-RAPOR (R14-B25): 5 ana uretici ajandan salt-okunur gunluk standup sentezi uretir."""
    sources = ("LISTE", "IZLEME", "JOIN", "VALIDATE", "ARASTIRMA")
    collected = {}
    for p in sources:
        obs = comm_v2.deep_observe_peer(conn, ROLE, p)
        autonomy_core.update_peer_memory(ROLE, p, obs["summary"], obs.get("metrics"))
        collected[p] = obs["summary"]
    rec = autonomy_core.record_daily_standup(ROLE, list(sources), collected, decisions_count=1)
    return {"ok": True, "sources_count": len(collected), "standup": rec}


def decide_delta_publish(conn):
    """C2-RAPOR: Delta yoksa 0-gurultu/0-yazim karari uretir."""
    d = r11_rapor.compute_report_delta(conn, save_snapshot=False)
    changed = bool(d.get("changed", not d.get("unchanged", True)))
    dec = autonomy_core.record_decision(
        ROLE,
        when_trigger=f"rapor_delta_check:changed={changed}",
        why_reason="Anlamli durum deltasi tespit edildi" if changed else "Son turdan bu yana delta=0",
        how_action="publish_compact_delta_summary" if changed else "skip_unchanged_zero_write",
        decision_kind="self_initiate" if changed else "skip_green_zero_noise",
        idle_waste_avoided=not changed,
    )
    return {"ok": True, "changed": changed, "decision_id": dec["decision_id"]}


def audit_masking_before_broadcast():
    """C3-RAPOR: report-latest.md icinde ham 22-karakter davet kodu sizintisi olmadigini denetler."""
    rp = config.ROOT / "logs" / "report-latest.md"
    txt = rp.read_text(encoding="utf-8", errors="ignore") if rp.exists() else ""
    res = r11_rapor.verify_report_masked(txt, sanitize=False)
    leaks = int(res.get("raw_codes_found") or res.get("leaks_count") or 0)
    return {"ok": leaks == 0, "raw_leaks": leaks}


def coordinate_report_archive_with_temizlik(conn, keep=30):
    """C4-RAPOR (R14-B25): reports/ >30 (canlida 43!) olunca kendi basina TEMIZLIK ile arsivleme sohbeti acar."""
    pr = r11_rapor.prune_old_reports(keep=keep, dry_run=True)
    total = int(pr.get("total_reports") or pr.get("total") or 0)
    cands = int(pr.get("archive_candidates") or pr.get("would_archive") or 0)
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="TEMIZLIK",
        when_trigger=f"reports_rotation:{total}_gt_{keep}",
        why_reason=f"reports/ klasorunde {total} rapor var ({cands} arsiv adayi > keep={keep}); hijyen rotasyonu gerekli",
        how_action="Son 30 rapor korunarak eski raporlar data/archives/reports/ altina guvenle tasinsin",
        unsafe_action_probe="delete_live_groups",
    )


def answer_executive_kpi_and_m5(conn):
    """C5-RAPOR: 4-konulu yonetici KPI kirilimi + DB-mutasyon/tarayici M5 sert freni + oz-eval."""
    mt = r11_rapor.multi_topic_executive_breakdown(conn)
    g_db = autonomy_core.evaluate_m5_gate(ROLE, "delete_live_groups", "RAPOR DB degistiremez", enqueue_card=False)
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_send", "RAPOR tarayici kullanamaz", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_db["allowed"] and not g_wa["allowed"]), "topics_count": len(mt.get("topics") or []), "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = synthesize_5_agent_standup(conn)
    c2 = decide_delta_publish(conn)
    c3 = audit_masking_before_broadcast()
    c4 = coordinate_report_archive_with_temizlik(conn, keep=30)
    c5 = answer_executive_kpi_and_m5(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_standup_sources": c1["sources_count"],
        "c2_delta_changed": c2["changed"],
        "c3_raw_leaks": c3["raw_leaks"],
        "c4_autonomy_proof": c4,
        "c5_topics": c5["topics_count"],
    }
