# -*- coding: utf-8 -*-
"""Genellestirilmis Bos-Tur Zero-LLM Pre-Gate & Deterministik Calistirici (Round 5 Madde 3 & 8, v2.17).

Koprude kanitlanan 'LLM'siz hizli tur' desenini tum rollere geneller:
- validate (465M tok/gun) ve report (5.2M tok/gun) %100 deterministik kodla 0 LLM tokenle kosabilir.
- chat (397M tok/gun): inbox bos oldugunda (~%95 dakika) LLM acmadan 10 ms'de cikar.
- join (239M tok/gun): %61.4 atlanan turlarda (guard/wait>budget/wa_tab_unhealthy/STOP) 15 ms'de 0 tokenle cikar.
- research (1.48B+648M tok/gun): backpressure eszamanlilik tavani doluysa 0 tokenle cikar.
- auditor/supervisor: durum degismediyse (delta-hash ayni + overall=ok) 0 tokenle cikar.
"""

from pathlib import Path

from . import agent_bus, agents, comptia, config, core, efficiency, tab_lease, token_economy, watchdog

# Canli 24sa olcumlerden gelen tur basi ortalama token maliyetleri (opencode.db baseline 2026-12-22)
ROLE_AVG_TURN_TOKENS = {
    "validate": 302465,
    "report": 64534,
    "chat": 306187,
    "join": 418987,
    "research": 416672,
    "auditor": 213135,
    "supervisor": 118039,
    "usage": 90000,
}


def _stop_file_present():
    return (config.ROOT / "STOP-COORDINATOR.txt").exists()


def read_go_quota_brake():
    """R15 (IZLEME+KOORDINATOR+KOMUT+SUPERVIZOR uzlasmasi): logs/opencode-usage-state.json uzerinden weekly_pct>=75 frenini <1ms okur."""
    import json as _json

    st_p = config.ROOT / "logs" / "opencode-usage-state.json"
    weekly_pct = None
    pct_5h = None
    if st_p.exists():
        try:
            ust = _json.loads(st_p.read_text(encoding="utf-8"))
            if ust.get("go_weekly_pct") is not None:
                weekly_pct = float(ust["go_weekly_pct"])
            if ust.get("go_5h_pct") is not None:
                pct_5h = float(ust["go_5h_pct"])
        except Exception:
            pass
    active = bool(weekly_pct is not None and weekly_pct >= 75.0)
    return {"active": active, "go_weekly_pct": weekly_pct, "go_5h_pct": pct_5h, "threshold_weekly_pct": 75.0}


def evaluate_turn(conn, role, execute_deterministic=False, since_hash=None):
    """Belirli bir rol icin LLM turu acilmasina gerek olup olmadigini ~15 ms'de kararlastirir."""
    r = str(role or "").strip().lower()
    if execute_deterministic:
        from . import execution_plane

        execution_plane.require_opencode_plane(
            f"zero_llm.execute:{r}",
            role=r.upper(),
            detail="execute_deterministic=True yalniz OpenCode yurutme duzleminden calisabilir",
        )
    avg_tok = ROLE_AVG_TURN_TOKENS.get(r, 150000)

    if _stop_file_present() and r not in ("auditor", "supervisor"):
        return {
            "ok": True,
            "role": r,
            "needs_llm": False,
            "action": "skip_stop_coordinator",
            "reason": "STOP-COORDINATOR.txt mevcut",
            "tokens_saved_est": avg_tok,
        }

    if r == "bridge":
        from .agents_r11 import kopru as kop_mod

        return kop_mod.zero_llm_bridge_gate(conn)

    if r == "chat":
        from .agents_r11 import komut as kom_mod

        return kom_mod.zero_llm_chat_execute(conn, execute_deterministic=execute_deterministic)

    if r == "join":
        jg = efficiency.should_skip_join_turn(conn, check_browse=False)
        if jg.get("skip"):
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_join_gate",
                "reason": jg.get("reason"),
                "wait_seconds": jg.get("wait_seconds", 0),
                "tokens_saved_est": avg_tok,
            }
        tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
        tl_owner = str(tl.get("owner") or tl.get("holder") or "").lower()
        if tl.get("locked") and tl_owner not in ("", "join"):
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_tab_lease_busy",
                "holder": tl_owner,
                "tokens_saved_est": avg_tok,
            }
        g = core.guard(conn)
        wb = tab_lease.wait_budget_plan("join")["wait_budget_seconds"]
        wait_s = int(g.get("wait_seconds") or 0)
        if not g.get("can_attempt") and wait_s > wb:
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_wait_over_budget",
                "reason": g.get("reason"),
                "wait_seconds": wait_s,
                "wait_budget_seconds": wb,
                "tokens_saved_est": avg_tok,
            }
        if not (g.get("counts") or {}).get("pendingCheck"):
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_empty_queue",
                "reason": "pendingCheck=0",
                "tokens_saved_est": avg_tok,
            }
        return {
            "ok": True,
            "role": r,
            "needs_llm": True,
            "action": "invoke_llm_join",
            "wait_seconds": wait_s,
            "pending_check": (g.get("counts") or {}).get("pendingCheck", 0),
            "tokens_saved_est": 0,
        }

    if r == "validate":
        outbox_dir = config.ROOT / "inbox" / "outbox"
        outbox_files = [p for p in outbox_dir.glob("*") if p.is_file()] if outbox_dir.exists() else []
        unch_fresh = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NULL").fetchone()["c"] or 0)
        unch_total = int(conn.execute("SELECT COUNT(*) c FROM groups WHERE status='unchecked'").fetchone()["c"] or 0)
        unch_stuck = max(0, unch_total - unch_fresh)
        if not outbox_files and unch_fresh == 0:
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_no_validate_work",
                "outbox_files": 0,
                "unchecked": unch_fresh,
                "unchecked_fresh": unch_fresh,
                "unchecked_stuck_total": unch_stuck,
                "unchecked_total": unch_total,
                "tokens_saved_est": avg_tok,
            }
        if execute_deterministic:
            from . import ingest as ingest_mod, reconcile as rec_mod, validate as val_mod

            ing_res = ingest_mod.process_outbox(conn, quiet=True) if outbox_files else {"files": 0, "added": 0}
            val_res = val_mod.validate_and_apply(conn, all_unchecked=True, auto_scale=True, pre_filter=True)
            rec_res = rec_mod.auto_reconcile_if_snapshot_changed(conn)
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "executed_deterministic": True,
                "action": "executed_zero_llm_validate",
                "unchecked_fresh_before": unch_fresh,
                "unchecked_stuck_total": unch_stuck,
                "ingest": {"files": ing_res.get("files", 0), "added": ing_res.get("added", 0)},
                "validate": {
                    "total": val_res.get("total", 0),
                    "promoted": val_res.get("promoted", 0),
                    "pre_filtered_spam": val_res.get("pre_filtered_spam", 0),
                },
                "reconcile": rec_res,
                "tokens_saved_est": avg_tok,
            }
        return {
            "ok": True,
            "role": r,
            "needs_llm": False,
            "deterministic_capable": True,
            "action": "run_deterministic_validate",
            "outbox_files": len(outbox_files),
            "unchecked": unch_fresh,
            "unchecked_fresh": unch_fresh,
            "unchecked_stuck_total": unch_stuck,
            "unchecked_total": unch_total,
            "tokens_saved_est": avg_tok,
        }

    if r == "report":
        if execute_deterministic:
            from . import identities as id_mod, maintenance as maint_mod, report as rep_mod
            from .agents_r11 import rapor as rap_mod

            if since_hash:
                env = rap_mod.rapor_compact_brief(conn, since_hash=since_hash)
                if env.get("unchanged"):
                    return {
                        "ok": True,
                        "role": r,
                        "needs_llm": False,
                        "executed_deterministic": True,
                        "unchanged": True,
                        "action": "skip_report_unchanged",
                        "hash": env.get("hash"),
                        "tokens_saved_est": avg_tok,
                    }

            rep_mod.build_markdown(conn, write=True, history=False, mask_codes=True, reports_keep=30)
            rap_mod.compute_report_delta(conn, save_snapshot=True)
            st_res = agent_bus.auto_standup_if_due(conn)
            # Round 6 Ku1 + Round 22 F11: PIN-korumali cocuk oturum budama esigi >180 (max_delete=50, 20-PIN + busy kesin kalkanli!)
            prune_res = None
            try:
                pv = id_mod.pin_visibility_report()
                if int(pv.get("child_sessions_total") or 0) > 180:
                    prune_res = id_mod.auto_prune_child_sessions(max_age_hours=3.0, max_delete=50, apply=True)
            except Exception:
                pass
            log_rot = None
            try:
                ev_p = config.rel_path("events")
                ev_max = int((config.CONFIG.get("maintenance") or {}).get("log_max_bytes", 2097152))
                if ev_p.exists() and ev_p.stat().st_size >= int(ev_max * 0.95):
                    log_rot = maint_mod.rotate_logs(max_bytes=ev_max)
            except Exception:
                pass
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "executed_deterministic": True,
                "action": "executed_zero_llm_report",
                "standup": st_res,
                "child_prune": prune_res,
                "log_rotation": log_rot,
                "tokens_saved_est": avg_tok,
            }
        return {
            "ok": True,
            "role": r,
            "needs_llm": False,
            "deterministic_capable": True,
            "action": "run_deterministic_report",
            "tokens_saved_est": avg_tok,
        }

    if r in ("cleanup", "temizlik"):
        from .agents_r11 import temizlik as tmz_mod

        return tmz_mod.zero_llm_cleanup_gate()

    if r in ("usage", "izleme", "saatlik", "opencode_usage"):
        from .agents_r11 import izleme as izl_mod

        return izl_mod.zero_llm_usage_execute(since_hash=since_hash)

    if r in ("liste", "lists"):
        from .agents_r11 import liste as lst_mod

        if execute_deterministic:
            exp = lst_mod.export_lists_incremental(conn, dry_run=False)
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "executed_deterministic": True,
                "action": "executed_zero_llm_liste_export",
                "export": exp,
                "tokens_saved_est": avg_tok,
            }
        return lst_mod.zero_llm_liste_gate(conn)

    if r in ("wa-scan", "wa_scan", "wa-tarama"):
        from .agents_r11 import wa_tarama as was_mod

        return was_mod.zero_llm_wa_scan_gate(conn)

    if r in ("tr-research", "tr_research", "tr-hac"):
        from .agents_r11 import tr_hac as tr_mod

        return tr_mod.zero_llm_tr_research_gate(conn)

    if r == "research":
        from .agents_r11 import arastirma as ara_mod

        bud = ara_mod.smart_spawn_budget(conn)
        if bud.get("should_skip_turn"):
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_smart_spawn_budget",
                "running_research": bud["running_count"],
                "child_sessions": bud["child_sessions"],
                "recommended_concurrency": bud["recommended_max_concurrency"],
                "reasons": bud["reasons"],
                "tokens_saved_est": avg_tok,
            }
        bp = efficiency.research_backpressure_status(conn)
        running_r = int(bud.get("running_count") or 0)
        # Round-22 F2: TR acligi istisnasi varsa bud.recommended_max_concurrency (3..4) esastir; yoksa bp ile uzlasir!
        is_starv = any("tr_starvation_override" in str(x) for x in (bud.get("reasons") or []))
        cap = int(bud.get("recommended_max_concurrency") or 1) if is_starv else min(
            int(bud.get("recommended_max_concurrency") or 1),
            int(bp.get("recommended_concurrency") or 1),
        )
        if running_r >= cap:
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_backpressure_cap",
                "running_research": running_r,
                "recommended_concurrency": cap,
                "eligible_tr": bud.get("eligible_tr"),
                "reasons": bp.get("reasons") or [],
                "tokens_saved_est": avg_tok,
            }
        return {
            "ok": True,
            "role": r,
            "needs_llm": True,
            "action": "invoke_llm_research",
            "running_research": running_r,
            "available_slots": max(0, cap - running_r),
            "recommended_concurrency": cap,
            "eligible_tr": bud.get("eligible_tr"),
            "tr_starvation_override": is_starv,
            "tokens_saved_est": 0,
        }

    if r == "auditor" and execute_deterministic:
        from .agents_r11 import denetci as den_mod

        return den_mod.zero_llm_denetci_execute(conn, since_hash=since_hash)

    if r == "supervisor" and execute_deterministic:
        from .agents_r11 import supervizor as sup_mod

        return sup_mod.zero_llm_supervisor_execute(conn, since_hash=since_hash)

    if r in ("auditor", "supervisor"):
        wd = token_economy.compact_watchdog_payload(watchdog.check_health(conn))
        env = token_economy.delta_envelope(f"watchdog:{r}", wd, since_hash=since_hash)
        if env.get("unchanged") and wd.get("overall") == "ok":
            return {
                "ok": True,
                "role": r,
                "needs_llm": False,
                "action": "skip_unchanged_healthy",
                "hash": env["hash"],
                "tokens_saved_est": avg_tok,
            }
        return {
            "ok": True,
            "role": r,
            "needs_llm": bool(wd.get("overall") != "ok" or not env.get("unchanged")),
            "action": "invoke_llm_audit" if wd.get("overall") != "ok" else "light_check_ok",
            "overall": wd.get("overall"),
            "issues_count": wd.get("issues_count", 0),
            "hash": env["hash"],
            "compact_watchdog": wd,
            "tokens_saved_est": 0 if wd.get("overall") != "ok" else int(avg_tok * 0.7),
        }

    return {"ok": False, "role": r, "error": f"Desteklenmeyen zero-llm rolu: {role!r}"}


def gate_summary(conn):
    """Tum cekirdek + genisletilmis rollerin anlik zero-llm on-kapi kararlarini ve Go kota frenini tek seferde doner."""
    roles = ("join", "validate", "report", "chat", "research", "auditor")
    ext_roles = ("supervisor", "bridge", "wa-scan", "liste", "tr-research", "cleanup", "usage")
    decisions = {rl: evaluate_turn(conn, rl, execute_deterministic=False) for rl in roles}
    ext_decisions = {rl: evaluate_turn(conn, rl, execute_deterministic=False) for rl in ext_roles}
    skippable = [rl for rl, d in decisions.items() if not d.get("needs_llm")]
    ext_skippable = [rl for rl, d in ext_decisions.items() if not d.get("needs_llm")]
    est_saved_cycle = sum(int(d.get("tokens_saved_est") or 0) for d in decisions.values())
    est_saved_ext = sum(int(d.get("tokens_saved_est") or 0) for d in ext_decisions.values())
    qb = read_go_quota_brake()
    return {
        "ok": True,
        "stop_file_present": _stop_file_present(),
        "go_quota_brake": qb,
        "roles_checked": len(roles),
        "extended_roles_checked": len(roles) + len(ext_roles),
        "zero_llm_eligible_now": skippable,
        "zero_llm_extended_eligible_now": skippable + ext_skippable,
        "zero_llm_ratio_pct": round(100.0 * len(skippable) / len(roles), 1),
        "est_tokens_saved_this_cycle": est_saved_cycle,
        "est_tokens_saved_all_roles": est_saved_cycle + est_saved_ext,
        "decisions": decisions,
        "extended_decisions": ext_decisions,
    }
