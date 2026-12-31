# -*- coding: utf-8 -*-
"""HajjBot 18-Degismezli Kok Teshis & Guvenli Oto-Onarim Doktoru (Round 6 A23, v2.18).

Tek komutta (`wa.ps1 doctor [--fix]` | `GET /api/doctor` | `hajjbot_fleet(action="doctor")`):
- SQLite butunlugu + WAL + pragma
- events.jsonl tasma siniri (95%+) -> --fix ile otomatik log rotasyonu
- Outbox 24sa veri kaybi + kanal kilitlenmesi
- opencode-ici-sohbet.md APPEND-ONLY butunlugu -> --fix ile oto-onarim
- 11 aktif OpenCode otomasyonu vs config.json kapsama denetimi
- Eski detached dongu vs otomasyon cakisma denetimi (O1)
- Research politikasi + sahte TR-only devre kesici firtinasi (A1) -> --fix ile temizlik
- source_health zehirlenmesi / 200+ consecutive_blocks (A4) -> --fix ile iyilestirme
- 493 research_recipes kullanim orani (A6)
- unchecked_fresh vs kalici gecersiz ayrismasi (A5/A33)
- pending_check tekrarli grup adi denetimi (A9)
- MCP epoch hizalama + Web Panel tazeligi + Browse eklenti yasam dongusu
- Sentinel (logs/antigravity-done.json) vs git HEAD uyumu (Ku3)
- PIN aynasi + cocuk oturum birikimi (Ku1/Ku2) + rol baglam butcesi uyumu (Ku5)
"""

import json
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
from pathlib import Path

from . import (
    agent_bus,
    agents,
    browse_health,
    comptia,
    config,
    db,
    efficiency,
    identities,
    loops,
    maintenance,
    mcp_server,
    query_intel,
    reconcile,
    token_economy,
)


def _git_head_short():
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(config.ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return None


def _active_automations_audit(opencode_db=None):
    import sqlite3
    from . import opencode_client

    cfg = config.CONFIG or {}
    cfg_ids = {
        str(v.get("automation_id") or "")
        for v in (cfg.get("agent_schedules") or {}).values()
        if isinstance(v, dict) and v.get("automation_id")
    }
    dbp = Path(opencode_db) if opencode_db else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": True, "active_total": 0, "missing_in_config": []}
    oc = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=3.0)
    oc.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in oc.execute("SELECT id, name, session_id, trigger FROM automation WHERE status='active'")]
        paused_legacy = [
            dict(r)
            for r in oc.execute("SELECT id, name FROM automation WHERE status='paused'")
            if str(r["id"] or "").startswith("aut_29850")
        ]
    finally:
        oc.close()
    missing = [{"id": r["id"], "name": r["name"], "session_id": r["session_id"]} for r in rows if r["id"] not in cfg_ids]
    return {
        "ok": len(missing) == 0,
        "active_total": len(rows),
        "tracked_in_config": len(rows) - len(missing),
        "missing_in_config": missing,
        "paused_legacy_count": len(paused_legacy),
    }


def check_sentinel_freshness():
    """Ku3: logs/antigravity-done.json sentinelinin git HEAD ile senkron olup olmadigini denetler."""
    sp = config.ROOT / "logs" / "antigravity-done.json"
    head = _git_head_short()
    if not sp.exists():
        return {"ok": False, "reason": "sentinel_missing", "head": head}
    try:
        data = json.loads(sp.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "reason": f"sentinel_corrupt:{e}", "head": head}
    commits = [str(x).strip() for x in (data.get("commits") or [])]
    synced = (not head) or (head in commits) or (str(data.get("head") or "") == head)
    return {
        "ok": synced,
        "head": head,
        "sentinel_last_commit": commits[-1] if commits else None,
        "finished_at": data.get("finished_at"),
        "reason": "ok" if synced else "sentinel_behind_head",
    }


def run_doctor(conn, fix=False, opencode_db=None):
    """24 degismezi tek cagrida denetler (v13.5 UNIFIED-OS: 18 HajjBot + 6 Unified/ADHAM)."""
    checks = []
    fixes_applied = []

    def _add(key, severity, ok, summary, detail=None):
        checks.append(
            {
                "key": key,
                "severity": severity,
                "ok": bool(ok),
                "summary": summary,
                "detail": detail,
            }
        )

    # 1) SQLite integrity + WAL
    qc = conn.execute("PRAGMA quick_check").fetchone()[0]
    jm = str(conn.execute("PRAGMA journal_mode").fetchone()[0] or "").lower()
    _add("sqlite_integrity_wal", "P0", qc == "ok" and jm == "wal", f"quick_check={qc}, journal_mode={jm}")

    # 2) events.jsonl rotation threshold
    ev_p = config.rel_path("events")
    ev_max = int((config.CONFIG.get("maintenance") or {}).get("log_max_bytes", 2097152))
    ev_sz = ev_p.stat().st_size if ev_p.exists() else 0
    ev_pct = round(100.0 * ev_sz / max(1, ev_max), 1)
    if ev_pct >= 95.0 and fix:
        rot = maintenance.rotate_logs(max_bytes=ev_max)
        fixes_applied.append({"action": "rotate_logs", "rotated": rot.get("rotated")})
        ev_sz = ev_p.stat().st_size if ev_p.exists() else 0
        ev_pct = round(100.0 * ev_sz / max(1, ev_max), 1)
    _add("events_jsonl_rotation", "P1", ev_pct < 95.0, f"events.jsonl={ev_sz}B ({ev_pct}% of {ev_max}B)")

    # 3) Outbox 24h integrity
    oi = comptia.outbox_integrity_audit(window_hours=24)
    _add(
        "outbox_integrity_24h",
        "P0",
        oi.get("ok"),
        f"lost={oi.get('lost_messages_count')}, resolved={oi.get('historical_resolved_count')}, pending={oi.get('pending_now')}",
    )

    # 4) Outbox SLA (Round 10 R10-B2 + Round 14 R14-B32: paused/resume sonrasi birikmis kuyruk sahte P0/P1 uretmez!)
    is_paused = bool(db.get_state(conn, "paused", False))
    resumed_at = db.get_state(conn, "resumed_at", None)
    osla = comptia.outbox_sla_stats(paused=is_paused, resumed_at=resumed_at)
    _add(
        "outbox_sla",
        "P1",
        not (osla.get("critical_breach") or osla.get("outbox_stalled")),
        f"outbox={osla.get('outbox_total')}, oldest_min={osla.get('max_outbox_minutes')}, paused={is_paused}",
    )

    # 5) Chat log APPEND-ONLY integrity (Round 10 Bulgu R10-B2: current_lines alani duzeltildi)
    ci = agent_bus.verify_chat_integrity()
    if not ci.get("ok") and fix:
        rec = agent_bus.recover_chat_log(dry_run=False)
        fixes_applied.append({"action": "recover_chat_log", "restored": rec.get("restored_count")})
        ci = agent_bus.verify_chat_integrity()
    _add("chat_log_append_only", "P0", ci.get("ok"), f"lines={ci.get('current_lines')}, missing={ci.get('missing_bus_lines')}")

    # 6) Active automations coverage (11 vs config.json)
    aa = _active_automations_audit(opencode_db=opencode_db)
    _add(
        "active_automations_coverage",
        "P1",
        aa["ok"],
        f"tracked={aa['tracked_in_config']}/{aa['active_total']}, missing={len(aa['missing_in_config'])}, paused_legacy={aa['paused_legacy_count']}",
        detail=aa["missing_in_config"][:5] if aa["missing_in_config"] else None,
    )

    # 7) Legacy detached loop conflicts (O1)
    lc = loops.audit_loop_vs_automation_conflicts(db_path=opencode_db)
    _add("legacy_loop_conflicts", "P1", lc["ok"], f"conflicts={len(lc['conflicts'])}, active_loops={len(lc['active_detached_loops'])}")

    # 8) Research policy & circuit-breaker hygiene (A1)
    cb_map = db.get_state(conn, "circuit_breaker", {}) or {}
    now = config.now()
    open_cbs = []
    policy_cbs = []
    if isinstance(cb_map, dict):
        for aname, ent in list(cb_map.items()):
            until = config.parse_iso((ent or {}).get("open_until"))
            le = str((ent or {}).get("last_error") or "").lower()
            is_pol = ("tr-only" in le) or ("dil paketi" in le) or ("policy" in le)
            if is_pol:
                policy_cbs.append(aname)
            if until and until > now:
                open_cbs.append(aname)
            elif fix:
                cb_map.pop(aname, None)
        if fix and (policy_cbs or len(cb_map) != len(open_cbs)):
            for k in policy_cbs:
                cb_map.pop(k, None)
            db.set_state(conn, "circuit_breaker", cb_map)
            conn.commit()
            fixes_applied.append({"action": "clean_expired_and_policy_circuits", "policy_cleared": policy_cbs})
            open_cbs = [k for k in open_cbs if k not in policy_cbs]
    _add("research_circuits_clean", "P1", len(open_cbs) == 0 and len(policy_cbs) == 0, f"open={len(open_cbs)}, false_policy={len(policy_cbs)}")

    # 9) Source-health poisoning / decay (A4)
    sh_raw = db.get_state(conn, "source_health", {}) or {}
    poisoned = [k for k, v in sh_raw.items() if isinstance(v, dict) and int(v.get("consecutive_blocks") or 0) > 8]
    if poisoned and fix:
        for k in poisoned:
            sh_raw[k]["consecutive_blocks"] = min(4, int(sh_raw[k].get("consecutive_blocks") or 0))
        db.set_state(conn, "source_health", sh_raw)
        conn.commit()
        fixes_applied.append({"action": "cap_poisoned_source_blocks", "sources": poisoned})
        poisoned = []
    sh = efficiency.get_source_health(conn)
    _add("source_health_no_poison", "P2", len(poisoned) == 0, f"poisoned={len(poisoned)}, blocked_now={len(sh.get('blocked_sources') or [])}")

    # 10) Research recipes utilization (A6)
    qi = query_intel.diagnose_pack_yield(conn)
    _add("research_recipes_active", "P2", qi["recipes_used"] > 0 or qi["recipes_total"] == 0, f"used={qi['recipes_used']}/{qi['recipes_total']} (unused={qi['recipes_unused_pct']}%)")

    # 11) Unchecked fresh vs dead invalid separation (A5/A33)
    unch_fresh = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NULL").fetchone()["c"] or 0)
    unch_dead = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NOT NULL").fetchone()["c"] or 0)
    _add("unchecked_dead_visibility", "P2", unch_dead == 0 or unch_fresh == 0, f"unchecked_fresh={unch_fresh}, permanently_invalid_unarchived={unch_dead}")

    # 12) Pending duplicate group names (A9)
    dup_names = int(
        conn.execute(
            "SELECT COUNT(*) c FROM (SELECT LOWER(TRIM(name)) n, COUNT(*) cnt FROM groups WHERE status='pending_check' AND name IS NOT NULL AND TRIM(name)!='' GROUP BY n HAVING cnt>1)"
        ).fetchone()["c"]
        or 0
    )
    _add("pending_duplicate_names", "P2", dup_names == 0, f"duplicate_name_clusters={dup_names}")

    # 13) MCP epoch alignment (K6)
    mh = mcp_server.mcp_health_report(include_processes=False)
    _add("mcp_epoch_aligned", "P1", not mh.get("stale_mcp_connection"), f"boot_epoch={mh.get('boot_epoch')}, current_epoch={mh.get('current_epoch')}")

    # 14) Browse extension lifecycle (K2)
    bh = browse_health.check_relay_health(run_cli_status=False, run_probe=False)
    _add("browse_extension_healthy", "P1", bh.get("ok"), f"state={bh.get('state')}, tier={(bh.get('recovery_plan') or {}).get('tier')}")

    # 15) Sentinel HEAD sync (Ku3)
    sf = check_sentinel_freshness()
    _add("sentinel_synced_with_head", "P2", sf["ok"], f"head={sf.get('head')}, sentinel={sf.get('sentinel_last_commit')}")

    # 16) PIN mirror & child sessions (Ku1/Ku2)
    pv = identities.pin_visibility_report(db_path=opencode_db, sync_mirror=bool(fix))
    child_tot = int(pv.get("child_sessions_total") or 0)
    _add("pin_mirror_and_children", "P2", pv.get("pinned_count", 0) >= 12 and child_tot < 500, f"pins={pv.get('pinned_count')}, children={child_tot}")

    # 17) Snapshot reconciliation status (O4)
    rec_st = reconcile.reconcile_snapshot_to_db(conn, apply=False)
    _add(
        "snapshot_reconcile_ready",
        "P2",
        rec_st.get("ok", True),
        f"snapshot_groups={rec_st.get('snapshot_total_groups', 0)}, codes={rec_st.get('snapshot_unique_invite_codes', 0)}, exact_pending={rec_st.get('exact_code_matches_count', 0)}",
    )

    # 18) Context budget compliance (Ku5)
    cbud = token_economy.context_budget_compliance_report(db_path=opencode_db, hours=24)
    over_n = int(cbud.get("over_budget_count") or 0) if cbud.get("ok") else 0
    _add("context_budget_compliance", "P2", over_n == 0, f"compliance={cbud.get('compliance_pct', 100.0)}%, over_budget={over_n}")

    # --- v13.5 UNIFIED-OS KERNEL (+6 Invariants -> 24 Total!) ---
    import sqlite3 as _sq
    import urllib.request as _ur

    # 19) ADHAM DB SQLite integrity + WAL + triggers
    adham_db_p = config.ROOT / "data" / "adham_offers.sqlite3"
    adham_db_ok = False
    adham_db_msg = "missing"
    if adham_db_p.exists():
        try:
            ac = _sq.connect(str(adham_db_p), timeout=3.0)
            aqc = ac.execute("PRAGMA quick_check").fetchone()[0]
            ajm = str(ac.execute("PRAGMA journal_mode").fetchone()[0] or "").lower()
            acnt = ac.execute("SELECT COUNT(*) FROM offers").fetchone()[0]
            ac.close()
            adham_db_ok = (aqc == "ok" and ajm == "wal")
            adham_db_msg = f"quick_check={aqc}, journal_mode={ajm}, offers={acnt}"
        except Exception as _e:
            adham_db_msg = f"err:{_e}"
    _add("adham_db_integrity_wal", "P0", adham_db_ok, adham_db_msg)

    # 20) ADHAM Portal local mirror zero-masking & zero-PIN contract
    portal_json_p = Path(r"C:\COMPUTERUSEAGENT\adham-ai-offers\docs\data\offers.json")
    portal_ok = False
    portal_msg = "missing"
    if portal_json_p.exists():
        raw_p = portal_json_p.read_text(encoding="utf-8", errors="ignore")
        has_mask = any(bad in raw_p for bad in ("REDACTED", "[HIDDEN]", "+90 ***", "+966 ***"))
        portal_ok = (not has_mask) and ("zero_masking" in raw_p or "offers" in raw_p)
        portal_msg = f"bytes={len(raw_p)}, has_mask={has_mask}"
    _add("adham_portal_zero_mask", "P1", portal_ok, portal_msg)

    # 21) WA-ARBITER & Single-Pass 8-Group Omni Sentinel health
    omni_p = config.ROOT / "data" / "omni_sidebar_state.json"
    omni_ok = False
    omni_msg = "omni_state_missing"
    if omni_p.exists():
        try:
            od = json.loads(omni_p.read_text(encoding="utf-8"))
            omni_ok = bool(od.get("ok")) or od.get("state") in ("logged_in", "ready")
            omni_msg = f"state={od.get('state')}, rows={od.get('total_visible_rows')}, ms={od.get('elapsed_ms')}"
        except Exception as _e:
            omni_msg = f"err:{_e}"
    _add("wa_arbiter_omni_sentinel", "P1", omni_ok, omni_msg)

    # 22) Unified Dual-DB 3-2-1 backup freshness
    bdir = config.ROOT / "data" / "backups"
    h_bks = list(bdir.glob("hajjbot-*.sqlite3")) if bdir.exists() else []
    a_bdir = config.ROOT / "data" / "adham-offers" / "backups"
    a_bks = list(a_bdir.glob("*.sqlite3")) if a_bdir.exists() else []
    if not a_bks and bdir.exists():
        a_bks = list(bdir.glob("adham-*.sqlite3"))
    _add("unified_321_backup_fresh", "P2", len(h_bks) > 0 and len(a_bks) > 0, f"hajjbot_backups={len(h_bks)}, adham_backups={len(a_bks)}")

    # 23) Blood 35 formal packages present
    blood_dir = config.ROOT / "blood"
    bpkgs = [p for p in blood_dir.iterdir() if p.is_dir() and (p / "package.blood").exists()] if blood_dir.exists() else []
    _add("blood_35_packages_present", "P2", len(bpkgs) >= 35, f"blood_packages={len(bpkgs)}/35")

    # 24) Unified hajjbotd :8766 live with 134 MCP tools & v14.0.0
    mcp_ok = False
    mcp_msg = "hajjbotd_down"
    try:
        with _ur.urlopen("http://127.0.0.1:8766/health", timeout=2.0) as resp:
            hd = json.loads(resp.read().decode("utf-8"))
            mcp_n = int(hd.get("mcp_tools") or 0)
            mcp_ok = bool(hd.get("ok")) and mcp_n >= 134
            mcp_msg = f"version={hd.get('version')}, crates={hd.get('crates')}, blood={hd.get('blood_packages')}, mcp={mcp_n}"
    except Exception as _e:
        mcp_msg = f"err:{_e}"
    _add("unified_mcp_134_live", "P1", mcp_ok, mcp_msg)

    # Score calculation (P0=-25, P1=-10, P2=-4)
    penalties = {"P0": 25, "P1": 10, "P2": 4}
    score = 100
    failed = []
    for ch in checks:
        if not ch["ok"]:
            score -= penalties.get(ch["severity"], 5)
            failed.append(ch["key"])
    score = max(0, score)

    return {
        "ok": not any((not c["ok"]) and c["severity"] == "P0" for c in checks),
        "score": score,
        "total_checks": len(checks),
        "passed_checks": sum(1 for c in checks if c["ok"]),
        "failed_checks": failed,
        "fixes_applied": fixes_applied,
        "checks": checks,
        "unified_messaging": comptia.unified_messaging_integrity_audit(window_hours=24),
        "now": config.now_iso(),
        "now_utc": config.now_utc_iso(),
    }
