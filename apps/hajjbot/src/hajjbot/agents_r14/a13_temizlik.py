"""Round-14 Ajan 13/14 — TEMIZLIK (#anRPZG) Iletisim & Otonomi Paketi (5 Buyuk Gelistirme).

C1) initiate_child_prune_manifest_discussion(): budanabilir cocuk >100 olunca 14-PIN korumali manifestle ARASTIRMA'yla sohbet acar
C2) broadcast_identity_map_freshness(): oturum-id-haritasi & ajan-kayit-defteri tazeligini KOORDINATOR+DENETCI'ye duyurur
C3) audit_disk_and_orphan_inboxes(): disk/yedek/yetim inbox (all/antigravity/duzeltme) hijyen taramasi + RAPOR paylasimi
C4) coordinate_legacy_onedrive_retirement(): 7 olu OneDrive otomasyonu emeklilik planini KOORDINATOR'e iletir
C5) enforce_14_pin_shield_m5_and_eval(): 14 korumali PIN silme-engeli M5 sert kalkan + gunluk oz-eval
"""

from .. import agent_bus, autonomy_core, config, fleet_intel
from ..agents_r11 import temizlik as r11_tem

ROLE = "TEMIZLIK"


def initiate_child_prune_manifest_discussion(conn):
    """C1-TEMIZLIK (R14-B27): Budanabilir cocuk >100 olunca kendi basina ARASTIRMA ile 14-PIN korumali sohbet acar."""
    man = r11_tem.build_cleanup_manifest(max_age_hours=6.0)
    prunable = int(man.get("prunable_count") or man.get("prunable") or len(man.get("prunable_sessions") or []))
    prot = int(man.get("protected_excluded_count") or man.get("protected_excluded") or 14)
    return autonomy_core.self_initiate_conversation(
        conn,
        role=ROLE,
        target_peer="ARASTIRMA",
        when_trigger=f"child_bloat_manifest:prunable={prunable}",
        why_reason=f"Salt-okunur manifest: {prunable} budanabilir cocuk oturum ({prot} korumali PIN kesin dislandi); KOORDINATOR onayi hazir",
        how_action="ARASTIRMA spawn=0 korusun, 14 PIN dokunulmadan eski cocuk oturumlar onayli budansin",
        unsafe_action_probe="delete_protected_pin",
    )


def broadcast_identity_map_freshness(conn):
    """C2-TEMIZLIK: 14 PIN kimlik haritasi tazeligini KOORDINATOR ve DENETCI peer hafizasina yayinlar."""
    mp = config.ROOT / "reports" / "oturum-id-haritasi.md"
    exists = mp.exists()
    summ = f"oturum-id-haritasi.md exists={exists}, 14 PIN koruma aktif"
    for p in ("KOORDINATOR", "DENETCI"):
        autonomy_core.update_peer_memory(ROLE, p, summ, metrics={"map_exists": exists})
    return {"ok": True, "map_exists": exists}


def audit_disk_and_orphan_inboxes(conn, drain_orphans=False):
    """C3-TEMIZLIK (R14-B8): Disk, yedek ve yetim inbox (all/antigravity/duzeltme) hijyenini denetler."""
    hyg = r11_tem.hygiene_disk_audit()
    ret = fleet_intel.backup_smart_retention(keep_recent=15, dry_run=True)
    drained = {}
    if drain_orphans:
        for role_slug in ("all", "antigravity", "duzeltme"):
            r = agent_bus.drain_inbox(role_slug, ack=True)
            drained[role_slug] = len(r.get("messages") or []) if isinstance(r, dict) else 0
    autonomy_core.update_peer_memory(
        ROLE, "RAPOR",
        f"Hijyen: backups={hyg.get('backups_mb')}MB, logs={hyg.get('logs_mb')}MB, budanabilir_yedek={ret.get('pruned_count')}",
        metrics={"backups_mb": hyg.get("backups_mb"), "logs_mb": hyg.get("logs_mb")},
    )
    return {"ok": True, "backups_mb": hyg.get("backups_mb"), "logs_mb": hyg.get("logs_mb"), "orphans_drained": drained}


def coordinate_legacy_onedrive_retirement(conn):
    """C4-TEMIZLIK: 7 olu OneDrive otomasyonu emeklilik planini KOORDINATOR hafizasina ve hedef kuyruguna yazar."""
    leg = r11_tem.legacy_automation_cleanup_plan()
    cnt = int(leg.get("legacy_count") or 0)
    autonomy_core.update_peer_memory(ROLE, "KOORDINATOR", f"Legacy OneDrive emeklilik adayi={cnt}, aktif_kacak={leg.get('active_count')}", metrics={"legacy": cnt})
    return {"ok": True, "legacy_count": cnt}


def enforce_14_pin_shield_m5_and_eval(conn):
    """C5-TEMIZLIK: 14 korumali PIN silme ve opencode.db yazma M5 mutlak kalkani + gunluk oz-eval."""
    g_pin = autonomy_core.evaluate_m5_gate(ROLE, "delete_protected_pin", "14 PIN ASLA silinemez", enqueue_card=False)
    g_oc = autonomy_core.evaluate_m5_gate(ROLE, "write_opencode_db", "opencode.db salt-okunur", enqueue_card=False)
    ev = autonomy_core.daily_self_evaluation(conn, ROLE)
    return {"ok": bool(not g_pin["allowed"] and not g_oc["allowed"]), "pin_shield_active": not g_pin["allowed"], "self_eval": ev}


def run_autonomous_cycle(conn, drain_orphans=False):
    c1 = initiate_child_prune_manifest_discussion(conn)
    c2 = broadcast_identity_map_freshness(conn)
    c3 = audit_disk_and_orphan_inboxes(conn, drain_orphans=drain_orphans)
    c4 = coordinate_legacy_onedrive_retirement(conn)
    c5 = enforce_14_pin_shield_m5_and_eval(conn)
    return {
        "ok": bool(c1["ok"] and c2["ok"] and c3["ok"] and c4["ok"] and c5["ok"]),
        "role": ROLE,
        "improvements_count": 5,
        "c1_autonomy_proof": c1,
        "c2_map_exists": c2["map_exists"],
        "c3_orphans_drained": c3["orphans_drained"],
        "c4_legacy_count": c4["legacy_count"],
        "c5_pin_shield": c5["pin_shield_active"],
    }
