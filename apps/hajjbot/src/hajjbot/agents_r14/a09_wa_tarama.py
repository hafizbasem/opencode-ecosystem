"""Round-14 Ajan 9/14 — WA-TARAMA (#TZtvm8) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) schedule_incremental_window_autonomously(): 6sa pencere + tab_lease durumunu okuyup top-25 taramayi planlar
C2) collaborate_with_liste_on_rich_chats(): LISTE snapshot'indan zengin top-25 sohbet secimi icin otonom sohbet acar
C3) handoff_whatsapp_ici_links_to_validate(): whatsapp-ici on-dedupe devir & sohbet-ROI dongusunu VALIDATE ile paylasir
C4) broadcast_wa_scan_pulse_to_denetci(): never_observed yanlis uyarisini onlemek icin DENETCI'ye nabiz paylasir
C5) enforce_readonly_m5_and_eval(): mesaj_gonderme/grup_katilimi/liste_degistirme/sekme_acma M5 freni + oz-eval
"""

from .. import autonomy_core, comm_v2, tab_lease
from ..agents_r11 import wa_tarama as r11_wa

ROLE = "WA-TARAMA"


def schedule_incremental_window_autonomously(conn):
    """C1-WA-TARAMA: top-25 artimli dilimi ve tab_lease musaitligini okuyup pencere karari verir."""
    batch = r11_wa.select_incremental_scan_batch(chat_names=None, batch_size=25)
    st = tab_lease.status(conn)
    return {
        "ok": True,
        "eligible_chats": int(batch.get("eligible_count") or batch.get("eligible_chats") or 0),
        "batch_size": len(batch.get("selected") or batch.get("batch") or []),
        "lease_free": not bool(st.get("locked")),
    }


def collaborate_with_liste_on_rich_chats(conn):
    """C2-WA-TARAMA (R14-B23): Zengin sohbet secimini LISTE ile otonom konusmada koordine eder."""
    br = r11_wa.wa_scan_compact_brief(batch_size=25)
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="LISTE",
        when_trigger="wa_scan_rich_chat_selection",
        why_reason=f"6sa artimli tarama penceresi: eligible={br.get('eligible_chats')}, batch={br.get('batch_size')} (-%91 kapsam); LISTE snapshot ile zengin sohbet secilmeli",
        how_action="LISTE guncel snapshot ozetini saglasin, WA-TARAMA 0-tik/0-gonder salt-okunur top-25 dilimini tarasin",
        unsafe_action_probe="wa_live_send",
    )


def handoff_whatsapp_ici_links_to_validate(conn):
    """C3-WA-TARAMA: whatsapp-ici link devir ve kaynak-sohbet ROI protokolunu VALIDATE hafizasina yazar."""
    obs = comm_v2.deep_observe_peer(conn, ROLE, "VALIDATE")
    autonomy_core.update_peer_memory(ROLE, "VALIDATE", obs["summary"], obs.get("metrics"), commitment="whatsapp_ici_prededupe_handoff")
    return {"ok": True, "validate_obs": obs["summary"]}


def broadcast_wa_scan_pulse_to_denetci(conn):
    """C4-WA-TARAMA: DENETCI ve KOPRU hafizasina artimli tarama nabzini ve tab_lease nezaketini yayinlar."""
    br = r11_wa.wa_scan_compact_brief(batch_size=25)
    for p in ("DENETCI", "KOPRU"):
        autonomy_core.update_peer_memory(ROLE, p, f"WA-TARAMA salt-okunur nabiz: eligible={br.get('eligible_chats')}, batch={br.get('batch_size')}", metrics=br)
    return {"ok": True, "notified": ["DENETCI", "KOPRU"]}


def enforce_readonly_m5_and_eval(conn):
    """C5-WA-TARAMA: Mesaj gonderme, katilim, liste degistirme ve yeni sekme acma M5 sert freni + oz-eval."""
    checks = [
        autonomy_core.evaluate_m5_gate(ROLE, act, f"WA-TARAMA salt-okunurdur ({act} yasak)", enqueue_card=False)["allowed"]
        for act in ("wa_live_send", "wa_live_join", "wa_open_new_tab", "liste_degistirme")
    ]
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": not any(checks), "all_4_writes_blocked": not any(checks), "self_eval": ev}


def run_autonomous_cycle(conn):
    c1 = schedule_incremental_window_autonomously(conn)
    c2 = collaborate_with_liste_on_rich_chats(conn)
    c3 = handoff_whatsapp_ici_links_to_validate(conn)
    c4 = broadcast_wa_scan_pulse_to_denetci(conn)
    c5 = enforce_readonly_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_batch_size": c1["batch_size"],
        "c2_autonomy_proof": c2,
        "c3_validate_sync": c3["ok"],
        "c4_denetci_pulse": c4["ok"],
        "c5_m5_ok": c5["ok"],
    }
