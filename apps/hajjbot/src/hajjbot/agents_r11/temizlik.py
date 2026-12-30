# -*- coding: utf-8 -*-
"""Round 11 Ajan 13/14 — TEMIZLIK (#anRPZG) Derin Altyapi Paketi.

3 Ozellik:
  F1) build_cleanup_manifest(): 14 korumali PIN oturumunu KESIN dislayarak (protected_excluded==14) budanabilir cocuk manifesti.
  F2) legacy_automation_cleanup_plan(): opencode.db'deki (?mode=ro) eski OneDrive/olu otomasyonlarin guvenli temizlik listesi.
  F3) hygiene_disk_audit(): logs/, backups/, agent_inbox/, watcher-screenshots/ tek-cagri disk & kazanilir-MB denetimi.
3 Buyuk Gelistirme:
  G1) token_economy ROLE_CONTEXT_BUDGETS['cleanup'] = 50_000 (R11-B3 tam kapanis) + zero_llm cleanup kapisi.
  G2) reports/oturum-id-haritasi.md + ajan-kayit-defteri.md canli yenileme (R11-B22).
  G3) automations_plan kanonik 6-saatlik cleanup spec'i.
3 Temizleme/Yenileme:
  T1) Eksik data/agent_inbox/temizlik.jsonl kanonik inbox dosyasinin olusturulmasi (R11-B2).
  T2) 24sa bayat reports/oturum-id-haritasi.md tazelenmesi.
  T3) logs/ajan-sohbet/ajan-kayit-defteri.md tazelenmesi.
"""

import json
import time
from pathlib import Path

from .. import config, identities, maintenance, opencode_client, token_economy


def build_cleanup_manifest(max_age_hours=6.0, db_path=None):
    """F1-TEMIZLIK: 14 korumali PIN oturumunu kesin dislayarak budanabilir cocuk oturum manifesti uretir (opencode.db ?mode=ro)."""
    t0 = time.perf_counter()
    reg = identities.load_registry() if hasattr(identities, "load_registry") else json.loads((config.ROOT / "data" / "agent_registry.json").read_text(encoding="utf-8"))
    agents_map = reg.get("agents") if isinstance(reg, dict) else {}
    protected_sids = {sid for sid, m in agents_map.items() if isinstance(m, dict) and m.get("protected")}
    parent_roles = {sid: m.get("role", sid[-6:]) for sid, m in agents_map.items() if isinstance(m, dict)}

    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "protected_excluded": len(protected_sids)}

    oc = opencode_client._connect_ro(dbp)
    cutoff_ms = int((time.time() - float(max_age_hours) * 3600.0) * 1000)
    by_parent = {}
    prunable = []
    total_children = 0
    try:
        rows = oc.execute(
            "SELECT id, parent_id, title, time_updated FROM session_v2 WHERE parent_id IS NOT NULL ORDER BY time_updated ASC"
        ).fetchall()
        total_children = len(rows)
        for r in rows:
            sid = str(r["id"])
            if sid in protected_sids:
                continue  # Korumali PIN ASLA manifeste giremez!
            pid = str(r["parent_id"] or "")
            prole = parent_roles.get(pid, pid[-6:] if len(pid) >= 6 else "other")
            tu = int(r["time_updated"] or 0)
            if tu > 0 and tu < cutoff_ms:
                by_parent[prole] = by_parent.get(prole, 0) + 1
                prunable.append({"session_id": sid, "short_id": sid[-6:], "parent_role": prole})
    finally:
        oc.close()

    # Ek guvenlik kaniti: hicbir korumali PIN prunable icinde olmamali
    prunable_ids = {x["session_id"] for x in prunable}
    assert protected_sids.isdisjoint(prunable_ids), "FATAL: Protected PIN session leaked into cleanup manifest!"

    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "max_age_hours": float(max_age_hours),
        "protected_pins_excluded": len(protected_sids),
        "total_children": total_children,
        "prunable_count": len(prunable),
        "prunable_by_parent": by_parent,
        "sample_oldest_5": prunable[:5],
        "recommended_cmd": f"wa.ps1 sessions prune-children --max-age-hours {max_age_hours} --apply",
    }


def legacy_automation_cleanup_plan(db_path=None):
    """F2-TEMIZLIK (R11-B5): opencode.db (?mode=ro) icindeki eski OneDrive / TEST olu otomasyonlari listeler."""
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "legacy_count": 0, "legacy": []}
    oc = opencode_client._connect_ro(dbp)
    legacy = []
    active_leaks = []
    total = 0
    try:
        for r in oc.execute("SELECT id, name, directory, status, run_count FROM automation").fetchall():
            total += 1
            d = dict(r)
            d_low = str(d.get("directory") or "").lower()
            n_low = str(d.get("name") or "").lower()
            if "onedrive" in d_low or "test bridge" in n_low or d.get("status") == "done":
                legacy.append(d)
            elif d.get("status") == "active":
                active_leaks.append(d)
    finally:
        oc.close()
    return {
        "ok": True,
        "total_automations": total,
        "legacy_count": len(legacy),
        "active_count": len(active_leaks),
        "legacy": legacy,
        "active": active_leaks,
    }


def hygiene_disk_audit():
    """F3-TEMIZLIK: logs/, backups/, agent_inbox/, watcher-screenshots/ tek-cagri disk hijyen denetimi."""
    t0 = time.perf_counter()

    def _dir_stats(p):
        if not p.exists():
            return {"files": 0, "bytes": 0}
        fs = [x for x in p.rglob("*") if x.is_file()]
        return {"files": len(fs), "bytes": sum(x.stat().st_size for x in fs)}

    logs_s = _dir_stats(config.ROOT / "logs")
    baks_s = _dir_stats(config.ROOT / "data" / "backups")
    inb_s = _dir_stats(config.ROOT / "data" / "agent_inbox")
    arch_s = _dir_stats(config.ROOT / "data" / "archives")
    ws_s = _dir_stats(config.ROOT / "logs" / "watcher-screenshots")
    ret = maintenance.enforce_log_retention(dry_run=True)

    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "logs_mb": round(logs_s["bytes"] / 1_048_576, 2),
        "backups_files": baks_s["files"],
        "backups_mb": round(baks_s["bytes"] / 1_048_576, 2),
        "inboxes_files": inb_s["files"],
        "inboxes_kb": round(inb_s["bytes"] / 1024.0, 1),
        "archives_files": arch_s["files"],
        "watcher_screenshots_mb": round(ws_s["bytes"] / 1_048_576, 2),
        "retention_reclaim_mb": ret.get("reclaim_mb", 0.0),
    }


def zero_llm_cleanup_gate(db_path=None):
    """G1-TEMIZLIK: Cocuk oturum <=200 ve STOP yoksa 0 LLM tokenle cikar; ustundeyse manifest ozeti doner."""
    avg_tok = 125800
    if (config.ROOT / "STOP-COORDINATOR.txt").exists():
        return {"ok": True, "role": "cleanup", "needs_llm": False, "action": "skip_stop_coordinator", "tokens_saved_est": avg_tok}
    mf = build_cleanup_manifest(max_age_hours=6.0, db_path=db_path)
    if not mf.get("ok"):
        return {"ok": True, "role": "cleanup", "needs_llm": False, "action": "skip_ocdb_unavailable", "tokens_saved_est": avg_tok}
    if mf["total_children"] <= 200:
        return {"ok": True, "role": "cleanup", "needs_llm": False, "action": "skip_children_healthy", "total_children": mf["total_children"], "tokens_saved_est": avg_tok}
    return {
        "ok": True,
        "role": "cleanup",
        "needs_llm": False,
        "deterministic_capable": True,
        "action": "cleanup_manifest_ready",
        "total_children": mf["total_children"],
        "prunable_count": mf["prunable_count"],
        "protected_excluded": mf["protected_pins_excluded"],
        "tokens_saved_est": avg_tok,
    }


def init_temizlik_inbox_and_sync_maps(dry_run=False):
    """T1/T2/T3-TEMIZLIK: temizlik.jsonl kanonik inbox olusturma + oturum-id-haritasi & kayit defteri tazeleme."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "temizlik.jsonl"
    existed_before = inb_p.exists()
    if not dry_run and not existed_before:
        inb_p.parent.mkdir(parents=True, exist_ok=True)
        inb_p.write_text("", encoding="utf-8")

    sync_res = None
    if not dry_run:
        if hasattr(identities, "sync_identity_artifacts"):
            sync_res = identities.sync_identity_artifacts()
        elif hasattr(identities, "sync_all"):
            sync_res = identities.sync_all()
        elif hasattr(identities, "render_session_map"):
            sync_res = identities.render_session_map(write=True)

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "temizlik_inbox_existed_before": existed_before,
        "temizlik_inbox_exists_after": inb_p.exists(),
        "sync_ran": bool(sync_res),
    }
