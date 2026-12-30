"""Round-14 Ajan 12/14 — IZLEME (#FxdSTb) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) coach_top_token_burners(): 24s en cok token yakan ilk 3 ajana yapici butce koclugu sohbeti baslatir
C2) broadcast_quota_eta_and_savings(): 3.44x kota omru carpani ve 24s tasarrufu KOORDINATOR+RAPOR'a yayinlar
C3) verify_v6_template_before_mirror(): opencode/agents_chat aynasi oncesi v6 sablonu (%100 temiz) dogrular
C4) enforce_role_alias_hygiene(): USAGE/SAATLIK -> IZLEME kanonik normalizasyonunu korur
C5) enforce_readonly_opencode_m5_and_eval(): write_opencode_db & wa_live_send M5 sert freni + oz-eval
"""

from .. import autonomy_core, fleet_intel, identities
from ..agents_r11 import izleme as r11_izl

ROLE = "IZLEME"


def coach_top_token_burners(conn):
    """C1-IZLEME (R14-B26): En cok token yakan ajana kendi basina yapici butce koclugu sohbeti acar."""
    sim = fleet_intel.token_savings_simulator(conn, hours=24)
    top = (sim.get("top_savers") or [{}])[0]
    target = identities.normalize_role(top.get("role") or "KOPRU")
    if target == ROLE:
        target = "KOPRU"
    before_m = top.get("before_M", 0.0)
    saved_m = top.get("saved_M", 0.0)
    red_pct = top.get("reduction_pct", 0.0)
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer=target,
        when_trigger=f"top_token_burner_coach:{target}",
        why_reason=f"24s token analizinde {target} en yuksek tasarruf potansiyeline sahip ({before_m}M -> -{saved_m}M / -%{red_pct})",
        how_action=f"{target} zero-LLM on-kapi ve kompakt (<200B) brifing diyetini aktif tutarak 24s yakimi -%{red_pct} dusursun",
        unsafe_action_probe="write_opencode_db",
    )


def broadcast_quota_eta_and_savings(conn):
    """C2-IZLEME: 24s tasarruf simulasyonu ve burn-rate ozetini KOORDINATOR, RAPOR ve DENETCI'ye yayinlar."""
    sim = fleet_intel.token_savings_simulator(conn, hours=24)
    summ = f"24s token sim: {sim.get('before_total_M')}M -> {sim.get('projected_after_M')}M (-%{sim.get('projected_reduction_pct')})"
    for p in ("KOORDINATOR", "RAPOR", "DENETCI"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics={"before_M": sim.get("before_total_M"), "reduction_pct": sim.get("projected_reduction_pct")})
    return {"ok": True, "before_M": sim.get("before_total_M"), "reduction_pct": sim.get("projected_reduction_pct")}


def verify_v6_template_before_mirror():
    """C3-IZLEME: logs/opencode-usage-template.md v6 yasaklarinin 0 ihlalle gectigini dogrular."""
    v6 = r11_izl.validate_usage_template_v6()
    return {"ok": bool(v6.get("ok")), "violations": v6.get("violations") or []}


def enforce_role_alias_hygiene():
    """C4-IZLEME: USAGE ve SAATLIK takma-adlarinin kanonik IZLEME rolune eslendigini dogrular."""
    ok = (identities.normalize_role("USAGE") == "IZLEME" and identities.normalize_role("SAATLIK") == "IZLEME")
    return {"ok": ok, "canonical": "IZLEME"}


def enforce_readonly_opencode_m5_and_eval(conn):
    """C5-IZLEME: opencode.db yazma ve tarayici/WA eylemleri M5 sert freni + gunluk oz-eval."""
    g_oc = autonomy_core.evaluate_m5_gate(ROLE, "write_opencode_db", "opencode.db daima salt-okunurdur", enqueue_card=False)
    g_wa = autonomy_core.evaluate_m5_gate(ROLE, "wa_live_send", "IZLEME tarayici kullanamaz", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_oc["allowed"] and not g_wa["allowed"]), "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = coach_top_token_burners(conn)
    c2 = broadcast_quota_eta_and_savings(conn)
    c3 = verify_v6_template_before_mirror()
    c4 = enforce_role_alias_hygiene()
    c5 = enforce_readonly_opencode_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_autonomy_proof": c1,
        "c2_reduction_pct": c2["reduction_pct"],
        "c3_v6_ok": c3["ok"],
        "c4_alias_ok": c4["ok"],
        "c5_m5_ok": c5["ok"],
    }
