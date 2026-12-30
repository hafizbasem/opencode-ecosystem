# -*- coding: utf-8 -*-
"""HajjBot 2.0 CLI: tick / next / apply / skip / mark / validate / ingest / research / report /
pause / resume / stop / clear-stop / status / watchdog / check-codes / backup / maintain / selftest.
"""

import argparse
import json
import sys
from pathlib import Path

from . import config, db, core, agents

FAST_COMMANDS = frozenset(
    {
        "status",
        "tick",
        "next",
        "claim",
        "apply",
        "release",
        "defer",
        "watchdog",
        "check-codes",
        "agent",
        "agents",
        "pause",
        "resume",
        "stop",
        "clear-stop",
        "comptia",
        "channels",
        "automations",
        "archive-invalid",
        "loop",
        "usage",
        "sanitize-logs",
        "tab-lease",
        "bus",
        "fleet",
        "identities",
        "efficiency",
        "sessions",
        "screenshot",
        "db-hygiene",
        "browse-health",
        "mcp-health",
        "topics",
        "zero-llm",
        "token-economy",
        "outcome-model",
        "reconcile",
        "research",
        "doctor",
        "query-intel",
        "auth-assist",
        "fix-langs",
        "layout",
        "link-registry",
        "campaign",
        "link-health",
        "snap",
        "daily-digest",
        "linked-devices",
        "cadence",
        "restore-drill",
        "log-retention",
        "clean-pending",
        "control-plane",
        "machines",
        "fast-win",
        "search-accel",
        "r19-bench",
        "fast-uia",
        "r20-bench",
        "live-ops",
        "tr-discovery",
        "funnel",
    }
)


def out(obj, pretty=True):
    print(json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None))


def _conn():
    conn = db.connect()
    db.init_db(conn)
    agents.ensure_agents(conn)
    return conn


# ------------------------------------------------------------------ pure JSON executors
def _exec_tick(args):
    conn = _conn()
    try:
        return core.guard(conn), True
    finally:
        conn.close()


def _exec_status(args):
    conn = _conn()
    try:
        g = core.guard(conn)
        g.pop("next_codes", None)
        return g, True
    finally:
        conn.close()


def _exec_claim(args):
    return core.claim_run(note=args.note or ""), True


def _exec_release(args):
    conn = _conn()
    try:
        return (
            core.release_run(
                conn,
                note=args.note or "",
                defer_code=getattr(args, "defer", None),
                defer_seconds=getattr(args, "defer_seconds", 600),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_defer(args):
    conn = _conn()
    try:
        return (
            core.add_cooldown(
                conn, args.code, args.seconds, args.note or "manual defer"
            ),
            True,
        )
    finally:
        conn.close()


def _exec_next(args):
    conn = _conn()
    try:
        tr_only = None
        if getattr(args, "tr_only", False):
            tr_only = True
        elif getattr(args, "all_langs", False):
            tr_only = False
        return (
            core.next_candidates(
                conn,
                args.limit,
                include_score=bool(getattr(args, "scores", False)),
                tr_only=tr_only,
            ),
            True,
        )
    finally:
        conn.close()


def _exec_comptia(args):
    from . import comptia

    conn = _conn()
    try:
        sc = args.comptia_cmd
        if sc == "init":
            return comptia.init_state(conn, reset=args.reset), True
        if sc == "sync":
            return comptia.sync(conn), True
        if sc == "chat-job":
            return comptia.chat_job(conn), True
        if sc == "send-file":
            return (
                comptia.queue_file(
                    args.path,
                    kind=args.kind,
                    channel=getattr(args, "channel", None),
                ),
                True,
            )
        if sc == "ack":
            return comptia.ack(args.ids), True
        if sc == "ack-outbox":
            return comptia.ack_outbox(
                args.ids, delivery_meta=getattr(args, "meta", None)
            ), True
        if sc == "fail-outbox":
            return (
                comptia.record_send_failure(
                    args.id,
                    reason=getattr(args, "reason", "send_failed") or "send_failed",
                    max_attempts=int(getattr(args, "max_attempts", 5) or 5),
                ),
                True,
            )
        if sc == "integrity":
            wh = getattr(args, "window_hours", 24)
            if wh is not None and float(wh) <= 0:
                wh = None
            return comptia.outbox_integrity_audit(window_hours=wh), True
        if sc == "resolve-losses":
            return (
                comptia.resolve_outbox_losses(
                    reason=getattr(args, "reason", "verified_fix") or "verified_fix",
                    ids=getattr(args, "ids", None) or None,
                    before_ts=getattr(args, "before", None) or None,
                ),
                True,
            )
        if sc == "bridge-meta":
            return comptia.bridge_script_meta(), True
        if sc == "channel-discipline":
            return comptia.channel_discipline_audit(), True
        if sc == "goal":
            if args.reset:
                return comptia.set_goal_reset(args.target), True
            return comptia.set_goal(args.target), True
        if sc == "state":
            return comptia._state(), True
        raise ValueError("Bilinmeyen comptia komutu: " + str(sc))
    finally:
        conn.close()


def _exec_agent(args):
    conn = _conn()
    try:
        sc = args.agent_cmd
        if sc == "list":
            return (
                {
                    "now": config.now_iso(),
                    "global_paused": bool(db.get_state(conn, "paused", False)),
                    "agents": agents.list_agents(conn),
                },
                True,
            )
        name = args.name
        if not name:
            raise ValueError("Ajan adi gerekli: wa.ps1 agent " + sc + " <ajan>")
        if sc == "work-check":
            return {
                "ok": True,
                "agent": name,
                **agents.has_pending_work(conn, name),
            }, True
        if sc == "claim":
            if name == "join":
                return core.claim_run(note=args.note or "agent claim"), True
            if name.startswith("research-"):
                default_lease = int(config.PACE.get("research_lock_lease_seconds", 900))
            elif name == "report":
                default_lease = 180
            else:
                default_lease = int(config.PACE.get("lock_lease_seconds", 420))
            r = agents.acquire(
                conn,
                name,
                args.lease or default_lease,
                note=args.note or "agent claim",
                task=args.task or "",
                if_work=bool(getattr(args, "if_work", False)),
            )
            if r.get("claimed") and name.startswith("research-"):
                pack = name[len("research-") :]
                outbox = f"inbox/outbox/{name}__{r['run_id']}.txt"
                r.update(
                    {
                        "pack": pack,
                        "outbox_file": outbox,
                        "outbox_abs": str(config.ROOT / outbox),
                    }
                )
            return r, True
        if sc == "hb":
            return (
                agents.heartbeat(
                    conn,
                    name,
                    token=args.token,
                    task=args.task,
                    lease=args.lease,
                    force=bool(getattr(args, "force", False)),
                    require_token=not bool(getattr(args, "force", False)),
                ),
                True,
            )
        if sc == "finish":
            return (
                agents.finish_agent(
                    conn,
                    name,
                    token=args.token,
                    status=args.status,
                    summary=args.summary or "",
                    force=bool(getattr(args, "force", False)),
                ),
                True,
            )
        if sc == "pause":
            return agents.pause_agent(conn, name, True, note=args.note or ""), True
        if sc == "resume":
            return agents.pause_agent(conn, name, False, note=args.note or ""), True
        if sc == "reset":
            return agents.force_reset(conn, name), True
        if sc == "runs":
            if name == "-":
                return agents.global_agent_runs(conn, limit=args.limit or 30), True
            rows = conn.execute(
                "SELECT id, agent, started_at, ended_at, status, summary FROM agent_runs WHERE agent=? ORDER BY id DESC LIMIT ?",
                (name, args.limit or 15),
            ).fetchall()
            return [dict(r) for r in rows], True
        raise ValueError("Bilinmeyen agent komutu: " + str(sc))
    finally:
        conn.close()


def _exec_agents_next_research(args):
    conn = _conn()
    try:
        return (
            agents.next_research_agent(
                conn, note=args.note or "next-research", lease=args.lease
            ),
            True,
        )
    finally:
        conn.close()


def _exec_pause(args):
    conn = _conn()
    try:
        g = core.pause(conn, args.note or "")
        return {k: g[k] for k in ("paused", "paused_at", "can_attempt", "reason")}, True
    finally:
        conn.close()


def _exec_resume(args):
    conn = _conn()
    try:
        rearm = bool(getattr(args, "rearm", False))
        g = core.resume(conn, args.note or "", rearm=rearm)
        res = {
            k: g[k]
            for k in (
                "paused",
                "can_attempt",
                "reason",
                "next_eligible_at",
                "wait_seconds",
            )
        }
        if "reaped" in g:
            res["reaped"] = g["reaped"]
        if "watchdog_overall" in g:
            res["watchdog_overall"] = g["watchdog_overall"]
        if "watchdog_issues" in g:
            res["watchdog_issues"] = g["watchdog_issues"]
        if rearm and "rearm_nudged" in g:
            res["rearm_nudged"] = g["rearm_nudged"]
        return res, True
    finally:
        conn.close()


def _exec_stop(args):
    conn = _conn()
    try:
        g = core.stop_for(conn, hours=args.hours, note=args.note or "")
        return {
            k: g[k] for k in ("stop_until", "stop_active", "can_attempt", "reason")
        }, True
    finally:
        conn.close()


def _exec_clear_stop(args):
    conn = _conn()
    try:
        g = core.clear_stop(conn, note="")
        return {k: g[k] for k in ("stop_until", "can_attempt", "reason")}, True
    finally:
        conn.close()


def _exec_watchdog(args):
    from . import token_economy, watchdog

    conn = _conn()
    try:
        if getattr(args, "heal", False) or getattr(args, "rearm", False):
            targets = getattr(args, "targets", None) or None
            return (
                watchdog.heal(
                    conn, rearm=bool(getattr(args, "rearm", False)), targets=targets
                ),
                True,
            )
        wd = watchdog.check_health(conn)
        if getattr(args, "compact", False):
            wd = token_economy.compact_watchdog_payload(wd)
        sh = getattr(args, "since_hash", None)
        if sh:
            return token_economy.delta_envelope("watchdog", wd, since_hash=sh), True
        return wd, True
    finally:
        conn.close()


def _exec_check_codes(args):
    from . import ingest as ingest_mod

    codes = list(getattr(args, "codes", None) or [])
    file_path = getattr(args, "file", None)
    if file_path:
        p = Path(file_path)
        if not p.is_absolute():
            p = config.ROOT / p
        codes.extend(
            ingest_mod.extract_codes(p.read_text(encoding="utf-8", errors="ignore"))
        )
    expanded = []
    for c in codes:
        if "," in c:
            expanded.extend([x.strip() for x in c.split(",") if x.strip()])
        else:
            expanded.append(c)
    conn = _conn()
    try:
        return ingest_mod.check_known_codes(conn, expanded), True
    finally:
        conn.close()


def _exec_channels(args):
    from . import comptia

    sc = args.ch_cmd
    if sc == "list":
        return comptia.channels_info(), True
    if sc == "mark-created":
        return (
            comptia.configure_channel(
                args.channel,
                chat_name=getattr(args, "chat", None),
                created=not bool(getattr(args, "unset", False)),
                icon_set=True if getattr(args, "icon_set", False) else None,
            ),
            True,
        )
    if sc == "send":
        item = comptia.queue_message(
            args.text, kind=args.kind or "manual", channel=args.channel
        )
        return {"ok": bool(item), "queued": item}, True
    if sc == "agents-chat-setup":
        return comptia.prepare_agents_chat_setup(participant=getattr(args, "participant", "+905448993706")), True
    if sc == "coalesce":
        chs = [x.strip() for x in str(getattr(args, "channels", "opencode,alerts") or "opencode,alerts").split(",") if x.strip()]
        return (
            comptia.coalesce_redundant_outbox(
                channels=tuple(chs),
                keep_latest_opencode=int(getattr(args, "keep_opencode", 1) or 1),
                dedupe_repeat_alerts=not bool(getattr(args, "no_alert_dedupe", False)),
                dry_run=not bool(getattr(args, "apply", False)),
            ),
            True,
        )
    raise ValueError("Bilinmeyen channels komutu: " + str(sc))


def _exec_automations(args):
    from . import automations_plan

    sc = args.aut_cmd
    if sc == "spec":
        return automations_plan.get_rebind_plan(), True
    if sc == "verify":
        return automations_plan.verify_bindings(), True
    if sc == "prompt-audit":
        return automations_plan.audit_live_automation_prompts(), True
    if sc == "bind":
        return (
            automations_plan.bind_automation(
                args.key,
                args.id,
                session=getattr(args, "session", None),
                interval_minutes=getattr(args, "interval", None),
            ),
            True,
        )
    raise ValueError("Bilinmeyen automations komutu: " + str(sc))


def _exec_loop(args):
    from . import loops as loops_mod

    sc = args.loop_cmd
    if sc == "list":
        return loops_mod.list_loops(), True
    if sc == "register":
        return (
            loops_mod.register_loop(
                args.name, pid=args.pid, reason=args.reason or "cli"
            ),
            True,
        )
    if sc == "hb":
        return loops_mod.heartbeat_loop(
            args.name, pid=args.pid, note=args.note or ""
        ), True
    if sc == "stop":
        return loops_mod.stop_loop(
            args.name, pid=args.pid, reason=args.reason or "cli"
        ), True
    if sc == "retire":
        return loops_mod.retire_legacy_loop(
            args.name, reason=args.reason or "migrated_to_opencode_automation"
        ), True
    if sc == "conflicts":
        return loops_mod.audit_loop_vs_automation_conflicts(), True
    raise ValueError("Bilinmeyen loop komutu: " + str(sc))


def _exec_usage(args):
    from . import comptia, usage_monitor

    rep = usage_monitor.build_usage_report(
        update_state=bool(getattr(args, "update_state", False))
    )
    if getattr(args, "queue", False) and rep.get("ok"):
        rep["queued"] = comptia.queue_message(
            rep["text"], kind="usage", channel="opencode", meta={"auto_periodic": True}
        )
    return rep, True


def _exec_sanitize_logs(args):
    from . import maintenance

    return (
        maintenance.sanitize_existing_logs(
            dry_run=not bool(getattr(args, "apply", False))
        ),
        True,
    )


def _exec_tab_lease(args):
    from . import tab_lease as tl_mod

    conn = _conn()
    try:
        sc = args.tl_cmd
        if sc == "status":
            return tl_mod.status(conn), True
        if sc == "acquire":
            return (
                tl_mod.acquire(
                    conn,
                    args.owner,
                    token=getattr(args, "token", None),
                    lease_seconds=getattr(args, "lease", 120),
                    purpose=getattr(args, "purpose", "") or "",
                    tab_id=getattr(args, "tab_id", None),
                    priority=getattr(args, "priority", None),
                    enqueue_if_busy=not bool(getattr(args, "no_queue", False)),
                ),
                True,
            )
        if sc == "try-acquire":
            return (
                tl_mod.try_acquire(
                    conn,
                    args.owner,
                    token=getattr(args, "token", None),
                    lease_seconds=getattr(args, "lease", 120),
                    purpose=getattr(args, "purpose", "") or "",
                    tab_id=getattr(args, "tab_id", None),
                    priority=getattr(args, "priority", None),
                ),
                True,
            )
        if sc == "hb":
            return (
                tl_mod.heartbeat(
                    conn,
                    args.owner,
                    args.token,
                    lease_seconds=getattr(args, "lease", 120),
                    tab_id=getattr(args, "tab_id", None),
                    tab_state=getattr(args, "state", None),
                    tab_url=getattr(args, "url", None),
                ),
                True,
            )
        if sc == "release":
            return (
                tl_mod.release(
                    conn,
                    args.owner,
                    token=getattr(args, "token", None),
                    force=bool(getattr(args, "force", False)),
                ),
                True,
            )
        if sc == "observe":
            return (
                tl_mod.observe_tab(
                    conn,
                    tab_id=getattr(args, "tab_id", None),
                    url=getattr(args, "url", "") or "",
                    state_hint=getattr(args, "state", "ok") or "ok",
                    observer=getattr(args, "observer", "cli") or "cli",
                    authorized_change=bool(getattr(args, "authorized", False)),
                    notify=not bool(getattr(args, "no_notify", False)),
                ),
                True,
            )
        if sc == "cadence-audit":
            return tl_mod.lease_cadence_audit(conn), True
        if sc == "wait-budget":
            return tl_mod.wait_budget_plan(args.owner), True
        if sc == "skip-check":
            return tl_mod.should_skip_wa_turn(conn, args.owner), True
        raise ValueError("Bilinmeyen tab-lease komutu: " + str(sc))
    finally:
        conn.close()


def _exec_bus(args):
    from . import agent_bus

    sc = args.bus_cmd
    if sc == "tail":
        return (
            agent_bus.tail_messages(
                limit=getattr(args, "limit", 20),
                compact=bool(getattr(args, "compact", False)),
            ),
            True,
        )
    if sc == "inbox":
        return (
            agent_bus.read_inbox(
                args.role,
                include_read=bool(getattr(args, "all", False)),
                limit=getattr(args, "limit", 30),
            ),
            True,
        )
    if sc == "drain":
        return (
            agent_bus.drain_inbox(
                args.role,
                ack=not bool(getattr(args, "no_ack", False)),
                limit=getattr(args, "limit", 30),
            ),
            True,
        )
    if sc == "post":
        conn = _conn()
        try:
            return (
                agent_bus.post_message(
                    args.role,
                    args.session_id,
                    args.text,
                    tag=getattr(args, "tag", "GOZLEM") or "GOZLEM",
                    target=getattr(args, "target", None),
                    decision=getattr(args, "decision", None),
                    reason=getattr(args, "reason", None),
                    sync_wa=bool(getattr(args, "sync_wa", False)),
                    conn=conn,
                ),
                True,
            )
        finally:
            conn.close()
    if sc == "verify":
        return agent_bus.verify_chat_integrity(), True
    if sc == "recover":
        return agent_bus.recover_chat_log(
            dry_run=bool(getattr(args, "dry_run", False))
        ), True
    if sc == "migration-status":
        return agent_bus.migration_status(), True
    if sc == "sig-audit":
        return agent_bus.signature_compliance_audit(limit=int(getattr(args, "limit", 120) or 120)), True
    if sc == "nudge":
        conn = _conn()
        try:
            return (
                agent_bus.nudge_agent(
                    conn,
                    args.role,
                    args.session_id,
                    args.target,
                    args.reason,
                    cooldown_minutes=getattr(args, "cooldown", 15),
                ),
                True,
            )
        finally:
            conn.close()
    if sc == "standup":
        conn = _conn()
        try:
            return (
                agent_bus.daily_standup(
                    conn,
                    sender_role=getattr(args, "role", "KOORDINATOR") or "KOORDINATOR",
                    session_id=getattr(args, "session_id", None),
                    force=bool(getattr(args, "force", False)),
                ),
                True,
            )
        finally:
            conn.close()
    if sc == "alarm":
        conn = _conn()
        try:
            return (
                agent_bus.route_alarm(
                    conn,
                    args.role,
                    args.session_id,
                    args.title,
                    evidence=getattr(args, "evidence", "") or "",
                    recommendation=getattr(args, "rec", "") or "",
                    severity=getattr(args, "severity", "P1") or "P1",
                    cooldown_minutes=getattr(args, "cooldown", 60),
                    nudge_coordinator=bool(getattr(args, "nudge", False)),
                    queue_wa_alert=True if getattr(args, "wa_alert", False) else None,
                ),
                True,
            )
        finally:
            conn.close()
    if sc == "resilient-alert":
        conn = _conn()
        try:
            return (
                agent_bus.send_resilient_alert(
                    conn,
                    args.role,
                    args.session_id,
                    args.title,
                    evidence=getattr(args, "evidence", "") or "",
                    recommendation=getattr(args, "rec", "") or "",
                    severity=getattr(args, "severity", "P1") or "P1",
                    cooldown_minutes=getattr(args, "cooldown", 60),
                    ensure_standup_backup=not bool(getattr(args, "no_standup", False)),
                ),
                True,
            )
        finally:
            conn.close()
    raise ValueError("Bilinmeyen bus komutu: " + str(sc))


def _exec_identities(args):
    from . import identities

    sc = args.id_cmd
    if sc == "list":
        return {"ok": True, "agents": identities.list_registered_agents()}, True
    if sc == "contracts":
        return {"ok": True, "contracts": identities.ROLE_CONTRACTS}, True
    if sc == "verify-unique":
        return identities.verify_short_id_uniqueness(), True
    if sc == "sync":
        return identities.sync_registry_and_map(), True
    if sc == "pin":
        return identities.set_session_pin(args.identifier, protected=True), True
    if sc == "unpin":
        return identities.set_session_pin(args.identifier, protected=False), True
    if sc == "pins":
        return identities.pin_visibility_report(sync_mirror=bool(getattr(args, "sync_mirror", False))), True
    if sc == "check-perm":
        return identities.check_role_permission(args.role, args.action), True
    if sc == "register":
        return (
            identities.register_agent(
                args.role,
                args.session_id,
                purpose=getattr(args, "purpose", "") or "",
                title=getattr(args, "title", "") or "",
                protected=not bool(getattr(args, "unprotected", False)),
            ),
            True,
        )
    raise ValueError("Bilinmeyen identities komutu: " + str(sc))


def _exec_efficiency(args):
    from . import efficiency

    conn = _conn()
    try:
        sc = args.eff_cmd
        if sc == "metrics":
            return efficiency.compute_agent_metrics(
                conn, recent_limit=getattr(args, "recent", 60)
            ), True
        if sc == "sources":
            cands = [
                x.strip()
                for x in (getattr(args, "candidates", "") or "").split(",")
                if x.strip()
            ] or None
            return efficiency.get_source_health(
                conn, candidates=cands, topic=getattr(args, "topic", None)
            ), True
        if sc == "record-source":
            return (
                efficiency.record_source_outcome(
                    conn,
                    args.source,
                    outcome=args.outcome,
                    note=getattr(args, "note", "") or "",
                    added=getattr(args, "added", 0),
                    topic=getattr(args, "topic", None),
                ),
                True,
            )
        if sc == "join-gate":
            return efficiency.should_skip_join_turn(conn), True
        if sc == "cadence":
            return efficiency.cadence_alignment_audit(conn), True
        if sc == "validate-capacity":
            from . import validate as val_mod

            return val_mod.recommended_validate_capacity(conn), True
        if sc == "backpressure":
            return efficiency.research_backpressure_status(conn), True
        if sc == "diversity":
            return efficiency.source_diversity_report(conn), True
        if sc == "quality":
            return efficiency.live_source_quality_stats(conn), True
        if sc == "gate-check":
            row = conn.execute(
                "SELECT code, name, hint, note, region, source, member_count, last_message_at, topic FROM groups WHERE code=?",
                (args.code,),
            ).fetchone()
            if not row:
                return {"ok": False, "error": "kod bulunamadi: " + str(args.code)}, True
            res = efficiency.check_join_quality_gate(
                dict(row), topic=getattr(args, "topic", None)
            )
            if not res["passed"] and getattr(args, "record", False):
                efficiency.record_quality_feedback(
                    row["code"], row["name"], res["reason"], source=row["source"] or ""
                )
            return {"ok": True, **res}, True
        raise ValueError("Bilinmeyen efficiency komutu: " + str(sc))
    finally:
        conn.close()


def _exec_sessions(args):
    from . import identities

    sc = args.ses_cmd
    if sc == "audit":
        return (
            identities.session_lifecycle_audit(
                stale_hours=getattr(args, "stale_hours", 48.0),
                child_stale_hours=getattr(args, "child_stale_hours", 12.0),
            ),
            True,
        )
    if sc == "cleanup":
        return (
            identities.cleanup_stale_sessions(
                stale_hours=getattr(args, "stale_hours", 48.0),
                apply=bool(getattr(args, "apply", False)),
                include_children=bool(getattr(args, "include_children", False)),
                child_stale_hours=getattr(args, "child_stale_hours", 12.0),
                max_delete=int(getattr(args, "max_delete", 50) or 50),
            ),
            True,
        )
    if sc == "prune-children":
        return (
            identities.auto_prune_child_sessions(
                max_age_hours=float(getattr(args, "max_age_hours", 6.0) or 6.0),
                max_delete=int(getattr(args, "max_delete", 100) or 100),
                apply=bool(getattr(args, "apply", False)),
            ),
            True,
        )
    raise ValueError("Bilinmeyen sessions komutu: " + str(sc))


def _exec_screenshot(args):
    from . import screenshot_guard

    sc = args.sc_cmd
    if sc == "verify":
        return screenshot_guard.verify_screenshot(args.path), True
    if sc == "audit":
        prefs = [
            x.strip()
            for x in (getattr(args, "expected", "") or "").split(",")
            if x.strip()
        ] or None
        return (
            screenshot_guard.audit_directory(
                args.dir,
                expected_prefixes=prefs,
                use_cache=not bool(getattr(args, "no_cache", False)),
            ),
            True,
        )
    if sc == "prune-dupes":
        return (
            screenshot_guard.prune_duplicate_screenshots(
                args.dir,
                dry_run=not bool(getattr(args, "apply", False)),
            ),
            True,
        )
    if sc == "plan":
        return screenshot_guard.build_capture_plan(), True
    if sc == "batch-spec":
        return screenshot_guard.build_batch_capture_spec(out_dir=getattr(args, "out_dir", None)), True
    raise ValueError("Bilinmeyen screenshot komutu: " + str(sc))


def _exec_browse_health(args):
    from . import browse_health

    if getattr(args, "capabilities", False):
        return browse_health.browse_capabilities_report(), True
    if getattr(args, "self_heal_cycle", False):
        conn = _conn()
        try:
            return browse_health.extension_self_heal_cycle(conn=conn), True
        finally:
            conn.close()
    if getattr(args, "apply_settings", False):
        return browse_health.apply_recommended_browse_settings(), True
    if getattr(args, "settings_audit", False):
        return browse_health.audit_browse_settings(), True
    if getattr(args, "heal", False) or getattr(args, "force", False):
        conn = _conn()
        try:
            return (
                browse_health.heal_relay(
                    conn=conn,
                    force=bool(getattr(args, "force", False)),
                    smoke_test=bool(getattr(args, "smoke", False)),
                ),
                True,
            )
        finally:
            conn.close()
    do_probe = bool(getattr(args, "probe", False))
    hlth = browse_health.check_relay_health(run_cli_status=True, run_probe=do_probe)
    if do_probe and not hlth.get("ok"):
        conn = _conn()
        try:
            hlth["alarm"] = browse_health.notify_auditor_if_unhealthy(
                conn, hlth, probe=hlth.get("probe")
            )
        finally:
            conn.close()
    return hlth, True


def _exec_mcp_health(args):
    from . import mcp_server

    return mcp_server.mcp_health_report(
        include_processes=not bool(getattr(args, "no_procs", False))
    ), True


def _exec_db_hygiene(args):
    from . import maintenance

    conn = _conn()
    try:
        rep = maintenance.db_hygiene_report(conn)
        if getattr(args, "prune", False) or getattr(args, "prune_apply", False):
            rep["telemetry_prune"] = maintenance.prune_old_telemetry(
                conn,
                keep_events=int(getattr(args, "keep_events", 5000) or 5000),
                keep_runs=int(getattr(args, "keep_runs", 2000) or 2000),
                dry_run=not bool(getattr(args, "prune_apply", False)),
            )
        return rep, True
    finally:
        conn.close()


def _exec_fleet(args):
    from . import token_economy, web as web_mod

    conn = _conn()
    try:
        fl = web_mod.api_fleet(conn)
        if getattr(args, "compact", False):
            fl = token_economy.compact_fleet_payload(fl)
        sh = getattr(args, "since_hash", None)
        if sh:
            return token_economy.delta_envelope("fleet", fl, since_hash=sh), True
        return fl, True
    finally:
        conn.close()


def _exec_zero_llm(args):
    from . import zero_llm

    conn = _conn()
    try:
        if args.role == "summary":
            return zero_llm.gate_summary(conn), True
        return (
            zero_llm.evaluate_turn(
                conn,
                args.role,
                execute_deterministic=bool(getattr(args, "execute", False)),
                since_hash=getattr(args, "since_hash", None),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_token_economy(args):
    from . import token_economy

    hrs = float(getattr(args, "hours", 24) or 24)
    if getattr(args, "diet", False):
        conn = _conn()
        try:
            return token_economy.per_turn_token_diet_report(conn=conn, hours=hrs), True
        finally:
            conn.close()
    if getattr(args, "auto_compact", False):
        return token_economy.auto_compact_over_budget_workers(
            dry_run=bool(getattr(args, "dry_run", False)),
            max_per_run=int(getattr(args, "max_per_run", 3) or 3),
        ), True
    if getattr(args, "compaction_plan", False):
        return token_economy.session_compaction_plan(hours=hrs), True
    if getattr(args, "budgets", False):
        return token_economy.context_budget_compliance_report(hours=hrs), True
    if getattr(args, "context_audit", False):
        return token_economy.session_context_bloat_audit(hours=hrs), True
    return token_economy.measure_role_token_budget(hours=hrs), True


def _exec_doctor(args):
    from . import doctor

    conn = _conn()
    try:
        return doctor.run_doctor(conn, fix=bool(getattr(args, "fix", False))), True
    finally:
        conn.close()


def _exec_query_intel(args):
    from . import query_intel

    conn = _conn()
    try:
        sc = getattr(args, "qi_cmd", None) or "diagnose"
        if sc == "feedback":
            return query_intel.closed_loop_rotation_feedback(conn), True
        if sc == "record":
            return (
                query_intel.record_query_outcome(
                    conn,
                    args.pack,
                    args.engine,
                    query=getattr(args, "query", "") or "",
                    found=int(getattr(args, "found", 0) or 0),
                    added=int(getattr(args, "added", 0) or 0),
                    dupes=int(getattr(args, "dupes", 0) or 0),
                    outcome=getattr(args, "outcome", "ok") or "ok",
                    note=getattr(args, "note", "") or "",
                ),
                True,
            )
        return query_intel.diagnose_pack_yield(conn, pack=getattr(args, "pack", None) or None), True
    finally:
        conn.close()


def _exec_auth_assist(args):
    from . import wa_auth_assist

    conn = _conn()
    try:
        if getattr(args, "purge_qr", False):
            return wa_auth_assist.purge_expired_qr(force=True), True
        return wa_auth_assist.auth_assist_status(conn), True
    finally:
        conn.close()


def _exec_research_policy(args):
    conn = _conn()
    try:
        if getattr(args, "mode", None):
            packs = [x.strip() for x in (getattr(args, "packs", "") or "").split(",") if x.strip()] or None
            return (
                agents.set_research_policy(
                    conn,
                    mode=args.mode,
                    allowed_packs=packs,
                    note=getattr(args, "note", "") or "",
                ),
                True,
            )
        return {"ok": True, "policy": agents.get_research_policy(conn)}, True
    finally:
        conn.close()


def _exec_research_claim_batch(args):
    from . import research

    conn = _conn()
    try:
        return (
            research.claim_research_batch(
                conn,
                max_slots=getattr(args, "max_slots", None),
                compact=not bool(getattr(args, "full", False)),
                write_prompt_files=not bool(getattr(args, "no_files", False)),
                inline_prompts=bool(getattr(args, "inline", False)),
                note=getattr(args, "note", "claim-batch") or "claim-batch",
                lease=getattr(args, "lease", None),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_reconcile(args):
    from . import reconcile

    conn = _conn()
    try:
        sc = args.rec_cmd
        if sc == "snapshot":
            return (
                reconcile.reconcile_snapshot_to_db(
                    conn,
                    snapshot_path=getattr(args, "file", None) or None,
                    apply=bool(getattr(args, "apply", False)),
                    include_unchecked=not bool(getattr(args, "only_pending", False)),
                ),
                True,
            )
        if sc == "enrich":
            return (
                reconcile.enrich_snapshot_with_invite_codes(
                    snapshot_path=getattr(args, "file", None) or None,
                    write=bool(getattr(args, "write", False)),
                ),
                True,
            )
        if sc == "extract-plan":
            return (
                reconcile.build_code_extraction_plan(
                    conn,
                    snapshot_path=getattr(args, "file", None) or None,
                    max_items=int(getattr(args, "limit", 30) or 30),
                ),
                True,
            )
        raise ValueError("Bilinmeyen reconcile komutu: " + str(sc))
    finally:
        conn.close()


def _exec_outcome_model(args):
    from . import outcome_learner

    conn = _conn()
    try:
        if getattr(args, "train", False):
            return outcome_learner.train_outcome_model(conn), True
        m = outcome_learner.load_outcome_model(conn)
        return {"ok": True, **{k: v for k, v in m.items() if k != "known_member_names"}, "known_member_names_count": m.get("known_member_names_count", 0)}, True
    finally:
        conn.close()


def _exec_topics(args):
    from . import research as res_mod, topics as topics_mod

    conn = _conn()
    try:
        sc = args.tp_cmd
        if sc == "list":
            act = topics_mod.get_active_topic(conn)
            return {
                "ok": True,
                "active_topic": act["slug"],
                "topics": topics_mod.list_topics(
                    only_enabled=bool(getattr(args, "only_enabled", False))
                ),
            }, True
        if sc == "active":
            act = topics_mod.get_active_topic(conn)
            return {"ok": True, "active_topic": act["slug"], "topic": act}, True
        if sc == "use":
            return topics_mod.set_active_topic(conn, args.slug), True
        if sc == "add":
            spec = {
                "slug": args.slug,
                "title": args.title or args.slug,
                "description": args.description or "",
                "priority": int(args.priority or 70),
                "languages": [
                    x.strip() for x in (args.languages or "tr").split(",") if x.strip()
                ],
                "regions": [
                    x.strip()
                    for x in (args.regions or "Türkiye").split(",")
                    if x.strip()
                ],
                "positive_pattern": args.pattern or "",
                "positive_keywords": [
                    x.strip() for x in (args.keywords or "").split(",") if x.strip()
                ],
                "exclude_pattern": args.exclude or "",
                "search_terms": [
                    x.strip() for x in (args.terms or "").split("|") if x.strip()
                ],
                "sites": [x.strip() for x in (args.sites or "").split(",") if x.strip()]
                or None,
            }
            if getattr(args, "bonus_json", None):
                spec["bonus_signals"] = json.loads(args.bonus_json)
            return topics_mod.register_topic(spec), True
        if sc == "classify":
            row = conn.execute(
                "SELECT code, name, hint, note, region, source, member_count, last_message_at, topic FROM groups WHERE code=?",
                (args.code,),
            ).fetchone()
            if not row:
                return {"ok": False, "error": "kod bulunamadi: " + str(args.code)}, True
            d = dict(row)
            return {
                "ok": True,
                "code": d["code"],
                "name": d["name"],
                "matches": topics_mod.classify_group_topics(d),
            }, True
        if sc == "recipes":
            slug = args.slug or topics_mod.get_active_topic(conn)["slug"]
            return topics_mod.build_topic_recipes(slug), True
        if sc == "prompt":
            slug = args.slug or topics_mod.get_active_topic(conn)["slug"]
            txt = res_mod.render_topic_agent_prompt(
                slug,
                outbox_file=getattr(args, "outbox", None),
                agent_name=getattr(args, "agent", None),
                token=getattr(args, "token", None),
            )
            return {"ok": True, "topic": slug, "prompt": txt}, True
        if sc == "update-activity":
            return (
                topics_mod.update_group_activity(
                    conn,
                    args.code,
                    member_count=getattr(args, "members", None),
                    last_message_at=getattr(args, "last_msg", None),
                    topic=getattr(args, "topic", None),
                ),
                True,
            )
        if sc == "benchmark":
            return topics_mod.evaluate_topic_readiness(conn), True
        if sc == "dashboard":
            return topics_mod.topic_yield_dashboard(conn), True
        if sc == "calendar":
            return topics_mod.topic_discovery_calendar(conn), True
        if sc == "rotate":
            return topics_mod.rotate_to_next_topic(conn), True
        raise ValueError("Bilinmeyen topics komutu: " + str(sc))
    finally:
        conn.close()


def _exec_archive_invalid(args):
    from . import maintenance

    conn = _conn()
    try:
        if getattr(args, "diagnose", False):
            return maintenance.diagnose_stuck_unchecked(conn), True
        return (
            maintenance.archive_invalid(
                conn,
                older_days=getattr(args, "older_days", 14),
                dry_run=not bool(getattr(args, "apply", False)),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_fix_langs(args):
    from . import maintenance

    conn = _conn()
    try:
        return (
            maintenance.fix_mislabeled_langs(
                conn,
                dry_run=not bool(getattr(args, "apply", False)),
                include_ar=not bool(getattr(args, "only_id", False)),
                include_tr_rescue=not bool(getattr(args, "only_id", False)),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_layout(args):
    from . import live_screen, screen_layout

    sc = args.ly_cmd
    if sc == "list":
        return screen_layout.list_live_windows(), True
    if sc == "audit":
        return screen_layout.audit_live_desktop(), True
    if sc == "profiles":
        return screen_layout.get_profiles_spec(), True
    if sc == "policy":
        return {"ok": True, "focus_policy": screen_layout.FOCUS_POLICY}, True
    if sc == "scenarios":
        sn = getattr(args, "scenario", None)
        if sn:
            return screen_layout.recommend_profile_for_scenario(sn), True
        return {"ok": True, "scenarios": screen_layout.SCENARIO_ROUTING}, True
    if sc == "tidy":
        return screen_layout.tidy_live_desktop(), True
    if sc == "apply":
        return (
            screen_layout.apply_live_profile(
                profile_name=args.profile,
                tidy=not bool(getattr(args, "no_tidy", False)),
                focus_app=getattr(args, "focus", None) or None,
            ),
            True,
        )
    if sc == "move":
        return screen_layout.move_window(args.app, x=args.x, y=args.y), True
    if sc == "resize":
        return screen_layout.resize_window(args.app, width=args.width, height=args.height), True
    if sc == "slide":
        return screen_layout.slide_window(args.app, direction=args.direction, step=args.step), True
    if sc == "scale":
        return screen_layout.scale_window(args.app, delta_pct=args.delta_pct), True
    if sc == "state":
        return screen_layout.set_window_state(args.app, state=args.window_state, force=bool(getattr(args, "force", False))), True
    if sc == "swap":
        return screen_layout.swap_windows(args.app_a, args.app_b), True
    if sc == "watch":
        if getattr(args, "history", False):
            return live_screen.read_watch_history(limit=int(getattr(args, "limit", 10) or 10)), True
        return (
            live_screen.live_monitor_tick(
                include_browser=not bool(getattr(args, "no_browser", False)),
                capture_diff=bool(getattr(args, "diff", False)),
            ),
            True,
        )
    raise ValueError("Bilinmeyen layout komutu: " + str(sc))


def _exec_link_registry(args):
    from . import link_registry

    sc = args.lr_cmd
    if sc == "stats":
        return link_registry.registry_stats(), True
    if sc == "check":
        conn = _conn()
        try:
            items = []
            for code in args.codes or []:
                blocked, reason, entry = link_registry.is_blocked_for_join(code, conn=conn)
                items.append({"code": code, "blocked": blocked, "reason": reason, "entry": entry})
            return {"ok": True, "checked": len(items), "blocked_count": sum(1 for x in items if x["blocked"]), "items": items}, True
        finally:
            conn.close()
    raise ValueError("Bilinmeyen link-registry komutu: " + str(sc))


def _exec_campaign(args):
    from . import campaign

    sc = args.camp_cmd
    if sc == "optout-list":
        return {"ok": True, **campaign.load_optouts()}, True
    if sc == "optout-add":
        return campaign.add_optout(args.identifier, reason=getattr(args, "reason", "user_optout")), True
    if sc == "optout-rm":
        return campaign.remove_optout(args.identifier), True
    if sc == "receipt":
        return campaign.record_delivery(args.campaign_id, args.code, group_name=getattr(args, "name", "") or "", outcome=getattr(args, "outcome", "sent") or "sent"), True
    if sc == "plan":
        conn = _conn()
        try:
            return (
                campaign.plan_campaign(
                    conn,
                    args.campaign_id,
                    args.template,
                    topic=getattr(args, "topic", None) or None,
                    lang=getattr(args, "lang", None) or None,
                    min_interval_seconds=int(getattr(args, "interval", 180) or 180),
                    daily_cap=int(getattr(args, "cap", 20) or 20),
                ),
                True,
            )
        finally:
            conn.close()
    raise ValueError("Bilinmeyen campaign komutu: " + str(sc))


def _exec_link_health(args):
    from . import link_health

    conn = _conn()
    try:
        return (
            link_health.probe_pending_health(
                conn,
                limit=int(getattr(args, "limit", 20) or 20),
                min_age_days=float(getattr(args, "min_age_days", 0.0) or 0.0),
                topic=getattr(args, "topic", None) or None,
                apply=bool(getattr(args, "apply", False)),
            ),
            True,
        )
    finally:
        conn.close()


def _exec_snap(args):
    from . import screenshot_service

    return (
        screenshot_service.capture_on_demand(
            target=getattr(args, "target", "desktop") or "desktop",
            out_path=getattr(args, "out", None) or None,
        ),
        True,
    )


def _exec_daily_digest(args):
    from . import daily_digest

    conn = _conn()
    try:
        if getattr(args, "queue", False):
            return (
                daily_digest.maybe_queue_daily_digest(
                    conn,
                    target_hour=int(getattr(args, "hour", 21) or 21),
                    force=bool(getattr(args, "force", False)),
                ),
                True,
            )
        return daily_digest.build_daily_digest(conn), True
    finally:
        conn.close()


def _exec_linked_devices(args):
    from . import linked_devices

    sc = args.ld_cmd
    if sc == "status":
        return linked_devices.inventory_status(), True
    if sc == "approve":
        return linked_devices.approve_device(args.name, platform=getattr(args, "platform", "") or "", label=getattr(args, "label", "") or ""), True
    if sc == "check":
        conn = _conn()
        try:
            devs = [x.strip() for x in (getattr(args, "devices", "") or "").split("|") if x.strip()]
            return linked_devices.evaluate_linked_devices(conn, devs, alarm_on_unknown=not bool(getattr(args, "no_alarm", False))), True
        finally:
            conn.close()
    raise ValueError("Bilinmeyen linked-devices komutu: " + str(sc))


def _exec_cadence(args):
    from . import cadence_scaler

    conn = _conn()
    try:
        return cadence_scaler.apply_cadence_to_config(conn, dry_run=not bool(getattr(args, "apply", False))), True
    finally:
        conn.close()


def _exec_restore_drill(args):
    from . import maintenance

    conn = _conn()
    try:
        return maintenance.restore_drill(backup_path=getattr(args, "file", None) or None, conn=conn), True
    finally:
        conn.close()


def _exec_log_retention(args):
    from . import maintenance

    return (
        maintenance.enforce_log_retention(
            max_age_days=float(getattr(args, "days", 14.0) or 14.0),
            watcher_png_days=float(getattr(args, "png_days", 7.0) or 7.0),
            dry_run=not bool(getattr(args, "apply", False)),
        ),
        True,
    )


def _exec_clean_pending(args):
    from . import maintenance

    conn = _conn()
    try:
        return maintenance.clean_pending_spam_and_dupes(conn, dry_run=not bool(getattr(args, "apply", False))), True
    finally:
        conn.close()


def _exec_backup(args):
    from . import maintenance

    conn = _conn()
    try:
        return (
            maintenance.backup_db(
                conn,
                keep=getattr(args, "keep", None),
                tag=getattr(args, "tag", "manual") or "manual",
            ),
            True,
        )
    finally:
        conn.close()


def _exec_maintain(args):
    from . import maintenance

    conn = _conn()
    try:
        return (
            maintenance.maintain(
                conn,
                do_backup=not bool(getattr(args, "no_backup", False)),
                do_rotate=not bool(getattr(args, "no_rotate", False)),
                keep_backups=getattr(args, "keep", None),
                max_log_bytes=getattr(args, "max_log_bytes", None),
                tag=getattr(args, "tag", "manual") or "manual",
                prune_archives=bool(getattr(args, "prune_archives", False)),
            ),
            True,
        )
    finally:
        conn.close()


# ------------------------------------------------------------------ CLI handlers
def _json_handler(exec_fn):
    def _h(args):
        obj, pretty = exec_fn(args)
        out(obj, pretty=pretty)

    _h._exec_fn = exec_fn
    return _h


h_tick = _json_handler(_exec_tick)
h_status = _json_handler(_exec_status)
h_claim = _json_handler(_exec_claim)
h_release = _json_handler(_exec_release)
h_defer = _json_handler(_exec_defer)
h_next = _json_handler(_exec_next)
h_comptia = _json_handler(_exec_comptia)
h_channels = _json_handler(_exec_channels)
h_automations = _json_handler(_exec_automations)
h_archive_invalid = _json_handler(_exec_archive_invalid)
h_loop = _json_handler(_exec_loop)
h_usage = _json_handler(_exec_usage)
h_sanitize_logs = _json_handler(_exec_sanitize_logs)
h_tab_lease = _json_handler(_exec_tab_lease)
h_bus = _json_handler(_exec_bus)
h_identities = _json_handler(_exec_identities)
h_efficiency = _json_handler(_exec_efficiency)
h_sessions = _json_handler(_exec_sessions)
h_fleet = _json_handler(_exec_fleet)
h_screenshot = _json_handler(_exec_screenshot)
h_db_hygiene = _json_handler(_exec_db_hygiene)
h_browse_health = _json_handler(_exec_browse_health)
h_mcp_health = _json_handler(_exec_mcp_health)
h_topics = _json_handler(_exec_topics)
h_zero_llm = _json_handler(_exec_zero_llm)
h_token_economy = _json_handler(_exec_token_economy)
h_research_claim_batch = _json_handler(_exec_research_claim_batch)
h_research_policy = _json_handler(_exec_research_policy)
h_reconcile = _json_handler(_exec_reconcile)
h_doctor = _json_handler(_exec_doctor)
h_query_intel = _json_handler(_exec_query_intel)
h_auth_assist = _json_handler(_exec_auth_assist)
h_fix_langs = _json_handler(_exec_fix_langs)
h_layout = _json_handler(_exec_layout)
h_link_registry = _json_handler(_exec_link_registry)
h_campaign = _json_handler(_exec_campaign)
h_link_health = _json_handler(_exec_link_health)
h_snap = _json_handler(_exec_snap)
h_daily_digest = _json_handler(_exec_daily_digest)
h_linked_devices = _json_handler(_exec_linked_devices)
h_cadence = _json_handler(_exec_cadence)
h_restore_drill = _json_handler(_exec_restore_drill)
h_log_retention = _json_handler(_exec_log_retention)
h_clean_pending = _json_handler(_exec_clean_pending)
h_outcome_model = _json_handler(_exec_outcome_model)
h_agent = _json_handler(_exec_agent)
h_agents_next_research = _json_handler(_exec_agents_next_research)
h_pause = _json_handler(_exec_pause)
h_resume = _json_handler(_exec_resume)
h_stop = _json_handler(_exec_stop)
h_clear_stop = _json_handler(_exec_clear_stop)
h_watchdog = _json_handler(_exec_watchdog)
h_check_codes = _json_handler(_exec_check_codes)
h_backup = _json_handler(_exec_backup)
h_maintain = _json_handler(_exec_maintain)


def _exec_apply(args):
    """Round-22 F8: Fast-RPC apply (r16-strict-v1 core.apply_result kalkanini korur; OpenCode JOIN shell workaround'unu kaldirir!)."""
    conn = _conn()
    try:
        p = Path(args.result_file)
        if not p.is_absolute():
            p = config.ROOT / p
        res = json.loads(p.read_text(encoding="utf-8"))
        r = core.apply_result(
            conn,
            res,
            source=str(p),
            token=getattr(args, "token", None),
            strict_token=bool(getattr(args, "strict_token", False)),
        )
        return (
            {
                "ok": True,
                "counts": r.get("counts"),
                "guard": r.get("guard"),
                "attempted": r.get("attempted"),
                "lock_released": r.get("lock_released"),
                "signature": r.get("signature"),
                "lines": r.get("lines", []),
            },
            True,
        )
    finally:
        conn.close()


def h_apply(args):
    r, _ = _exec_apply(args)
    for l in r.get("lines") or []:
        print(l)
    print(
        "OK "
        + json.dumps(
            {
                k: r[k]
                for k in (
                    "counts",
                    "guard",
                    "attempted",
                    "lock_released",
                    "signature",
                )
            },
            ensure_ascii=False,
        )
    )


h_apply._exec_fn = _exec_apply


def h_validate_inbox(args):
    from . import ingest as ingest_mod

    conn = _conn()
    try:
        r = ingest_mod.process_outbox(conn, quiet=True)
        out(r)
    finally:
        conn.close()


def h_skip(args):
    conn = _conn()
    try:
        r = core.skip_codes(conn, args.codes, note=args.note)
        out(r, pretty=False)
    finally:
        conn.close()


def h_mark(args):
    conn = _conn()
    try:
        out(
            core.mark_code(
                conn, args.code, args.status, name=args.name, note=args.note
            ),
            pretty=False,
        )
    finally:
        conn.close()


def h_validate(args):
    from . import execution_plane, validate

    execution_plane.require_opencode_plane("cli.validate", role="VALIDATE")
    conn = _conn()
    try:
        codes = list(args.codes or [])
        for c in list(codes):
            if "," in c:
                codes.remove(c)
                codes.extend([x.strip() for x in c.split(",") if x.strip()])
        r = validate.validate_and_apply(
            conn,
            codes=codes or None,
            all_unchecked=bool(args.all),
            retry_failed=bool(args.retry_failed),
            max_codes=getattr(args, "max_codes", None),
            pre_filter=not bool(getattr(args, "no_prefilter", False)),
            auto_scale=bool(getattr(args, "auto_scale", False)),
            verbose=bool(getattr(args, "verbose", False)),
        )
        print(
            f"applied: promoted={r['promoted']} pre_filtered_spam={r.get('pre_filtered_spam', 0)} pendingCheck={r['counts']['pendingCheck']} unchecked={r['counts']['unchecked']}"
        )
    finally:
        conn.close()


def h_ingest(args):
    from . import execution_plane, ingest as ingest_mod

    execution_plane.require_opencode_plane("cli.ingest", role="VALIDATE")
    conn = _conn()
    try:
        results = []
        for f in args.files:
            r = ingest_mod.ingest_file(
                conn,
                f,
                raw=args.raw,
                lang=args.lang,
                source=args.source,
                region=args.region,
                hint=args.hint,
                do_validate=not args.no_validate,
                quiet=args.quiet,
            )
            results.append(r)
            if not args.quiet:
                print(
                    json.dumps(
                        {
                            k: r.get(k)
                            for k in (
                                "file",
                                "added",
                                "dupes",
                                "bad",
                                "total",
                                "promoted",
                                "valid",
                            )
                        },
                        ensure_ascii=False,
                    )
                )
        if args.json:
            out({"ok": True, "results": results, "counts": core.counts(conn)})
    finally:
        conn.close()


def h_research(args):
    from . import research

    conn = _conn()
    try:
        if args.rcmd == "take":
            out(research.take_batch(conn, count=args.count, pack=args.pack))
        elif args.rcmd == "agent-prompt":
            # Round 5 EK: CLI varsayilani artik prefix-cache kompakt (-81%% token); eski 7.7 KB sablon icin --full
            use_compact = not bool(getattr(args, "full", False))
            print(
                research.render_agent_prompt(
                    args.pack,
                    outbox_file=getattr(args, "outbox", None),
                    agent_name=getattr(args, "agent", None),
                    token=getattr(args, "token", None),
                    compact=use_compact,
                )
            )
        elif args.rcmd == "stats":
            out(research.research_stats(conn))
        elif args.rcmd == "packs":
            out(
                [
                    {
                        "pack": k,
                        "title": v["title"],
                        "languages": v["languages"],
                        "file": v["file"],
                        "sites": v["sites"],
                    }
                    for k, v in research.PACKS.items()
                ]
            )
    finally:
        conn.close()


def h_report(args):
    from . import execution_plane, report as report_mod

    if getattr(args, "write", False):
        execution_plane.require_opencode_plane("cli.report_write", role="RAPOR")
    conn = _conn()
    try:
        if getattr(args, "compact", False):
            out(report_mod.build_compact_summary(conn, write=args.write, history=args.history), pretty=False)
            return
        md = report_mod.build_markdown(conn, write=args.write, history=args.history)
        print(md)
        if args.write:
            print("\n[kaydedildi] " + str(config.rel_path("report")), file=sys.stderr)
    finally:
        conn.close()


def h_boot_check(args):
    from . import bootcheck

    r = bootcheck.boot_check(source=args.source or "manual")
    out(
        {
            k: r[k]
            for k in (
                "ok",
                "new_boot",
                "boot_at",
                "uptime_seconds",
                "source",
                "cleaned",
                "anomalies",
                "checks",
                "report",
            )
        }
    )


def h_analyze(args):
    from . import bootcheck

    r = bootcheck.analyze(write=True)
    print(r["markdown"])


def h_web(args):
    from . import web

    web.run_server(host=args.host, port=args.port)


def h_selftest(args):
    from . import research, priority, watchdog, maintenance

    conn = _conn()
    errs = []
    try:
        qc = conn.execute("PRAGMA quick_check").fetchone()
        if not qc or str(qc[0]).lower() != "ok":
            errs.append("sqlite quick_check failed: " + str(qc[0] if qc else None))
        cnt = core.counts(conn)
        total = core.total_groups(conn)
        extra = conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE status NOT IN (%s)"
            % ",".join("?" * len(core.COUNT_KEYS)),
            tuple(core.COUNT_KEYS.values()),
        ).fetchone()["c"]
        if total != sum(cnt.values()) + extra:
            errs.append(f"count mismatch total={total} sum={sum(cnt.values())}+{extra}")
        g = core.guard(conn)
        for k in (
            "now",
            "paused",
            "cap",
            "used",
            "can_attempt",
            "reason",
            "counts",
            "next_codes",
        ):
            if k not in g:
                errs.append("guard missing key " + k)
        if g["can_attempt"] and g["reason"] != "ok":
            errs.append("guard reason/can mismatch: " + str(g["reason"]))
        if g["wait_seconds"] > 0 and g["can_attempt"]:
            errs.append("guard wait>0 but can_attempt=True")
        if not g["can_attempt"] and g["next_codes"]:
            errs.append("guard returned next_codes while cannot attempt")
        nc = core.next_candidates(conn, 3)
        if not isinstance(nc, list):
            errs.append("next_candidates not list")
        nc_sc = core.next_candidates(conn, 3, include_score=True)
        if not isinstance(nc_sc, list) or (nc_sc and "priority_score" not in nc_sc[0]):
            errs.append("priority_score missing from scored candidates")
        db.init_db(conn)
        agents.ensure_agents(conn)
        if len(agents.list_agents(conn)) < 13:
            errs.append("agents registry eksik")
        rec = research.build_recipes()
        n = conn.execute("SELECT COUNT(*) c FROM research_recipes").fetchone()["c"]
        if n != len(rec):
            errs.append(f"recipes count mismatch db={n} built={len(rec)}")
        ids = [r["id"] for r in rec]
        if len(ids) != len(set(ids)):
            errs.append("duplicate recipe ids")
        seqs = [r["seq"] for r in rec]
        if len(seqs) != len(set(seqs)):
            errs.append("duplicate recipe seq")
        # watchdog + maintenance modulleri duman testi
        if not hasattr(watchdog, "check_health") or not hasattr(
            maintenance, "backup_db"
        ):
            errs.append("watchdog/maintenance module incomplete")
        if not callable(priority.select_candidates):
            errs.append("priority.select_candidates not callable")
        # agent prompt template render check (only if template exists)
        tpl_path = config.rel_path("agent_prompt")
        if tpl_path.exists():
            phs = [
                "{PACK}",
                "{PACK_TITLE}",
                "{LANGUAGES}",
                "{OUT_FILE}",
                "{INBOX_DIR}",
                "{TERMS}",
                "{SITES}",
                "{METHODS}",
                "{REGION_HINT}",
                "{WEBSEARCH_TERMS}",
            ]
            for pack in research.PACKS:
                txt = research.render_agent_prompt(pack)
                left = [t for t in phs if t in txt]
                if left:
                    errs.append(
                        "agent prompt placeholder kaldi: " + pack + " " + ",".join(left)
                    )
        json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    except Exception as e:
        errs.append("exception: " + repr(e))
    out(
        {
            "ok": not errs,
            "errors": errs,
            "counts": core.counts(conn),
            "total": core.total_groups(conn),
            "recipes": conn.execute(
                "SELECT COUNT(*) c FROM research_recipes"
            ).fetchone()["c"],
        }
    )
    conn.close()
    if errs:
        sys.exit(1)


# ------------------------------------------------------------------ parser
def build_parser():
    p = argparse.ArgumentParser(
        prog="hajjbot", description="HajjBot 2.0 — WhatsApp Hac/Umre grup sistemi"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tick", help="Guard + limit + siradaki kodlar (JSON)").set_defaults(
        fn=h_tick
    )
    cl = sub.add_parser(
        "claim", help="Tek-ucus kilidi al; busy/paused/stop/cap ise claimed=false doner"
    )
    cl.add_argument("--note", default="")
    cl.set_defaults(fn=h_claim)
    rl = sub.add_parser("release", help="Tur kilidini birak (retry/bos tur sonunda)")
    rl.add_argument("--note", default="")
    rl.add_argument("--defer", default=None, help="Bu kodu retry cooldown'ina al (kod)")
    rl.add_argument(
        "--defer-seconds",
        type=int,
        default=600,
        help="Cooldown suresi (varsayilan 600 sn)",
    )
    rl.set_defaults(fn=h_release)

    df = sub.add_parser("defer", help="Kodu retry cooldown'ina al (kuyrugu tikamaz)")
    df.add_argument("code")
    df.add_argument("--seconds", type=int, default=600)
    df.add_argument("--note", default="")
    df.set_defaults(fn=h_defer)

    n = sub.add_parser("next", help="Siradaki pending_check adaylari (JSON)")
    n.add_argument("--limit", type=int, default=int(config.PACE["max_codes_per_run"]))
    n.add_argument(
        "--scores", action="store_true", help="Oncelik puanlarini da ciktiya ekle"
    )
    n.add_argument(
        "--tr-only",
        action="store_true",
        help="Yalniz uygun TR Hac/Umre adaylarini filtrele (config ustune yazar)",
    )
    n.add_argument(
        "--all-langs",
        action="store_true",
        help="TR-only filtresini bu cagri icin kapat (tum diller)",
    )
    n.set_defaults(fn=h_next)

    a = sub.add_parser("apply", help="result.json sonucunu uygula")
    a.add_argument("result_file")
    a.add_argument("--token", default=None, help="Kilit token fencing dogrulamasi")
    a.add_argument(
        "--strict-token",
        action="store_true",
        help="Aktif kilit varken tokeni zorunlu kil",
    )
    a.set_defaults(fn=h_apply)

    s = sub.add_parser("skip", help="Kodlari skipped_irrelevant yap")
    s.add_argument("codes", nargs="+")
    s.add_argument("--note", default="alakasiz bulundu (Hac/Umre disi)")
    s.set_defaults(fn=h_skip)

    mk = sub.add_parser("mark", help="Tek kodu elle durumlandir")
    mk.add_argument("code")
    mk.add_argument("status")
    mk.add_argument("--name")
    mk.add_argument("--note")
    mk.set_defaults(fn=h_mark)

    v = sub.add_parser("validate", help="HTTP og:title dogrulamasi ve terfi")
    v.add_argument(
        "--all",
        action="store_true",
        help="DB'deki dogrulanmamis tum unchecked kayitlari dogrula",
    )
    v.add_argument(
        "--retry-failed",
        action="store_true",
        help="--all ile: daha once basarisiz dogrulananlari da tekrar dene",
    )
    v.add_argument(
        "--max-codes",
        type=int,
        default=None,
        help="Tur basina en fazla dogrulanacak kod sayisi (adaptif kapasite limiti)",
    )
    v.add_argument(
        "--no-prefilter",
        action="store_true",
        help="HTTP oncesi spam on-elemesini kapat",
    )
    v.add_argument(
        "--auto-scale",
        action="store_true",
        help="Kuyruk derinligine gore batch ve thread kapasitesini otomatik olcekle",
    )
    v.add_argument(
        "--verbose",
        action="store_true",
        help="Tum kod satirlarini yazdir (varsayilan baglam korumasi icin 12 satirla sinirlidir)",
    )
    v.add_argument("codes", nargs="*", help="Acik kodlar veya virgullu liste")
    v.set_defaults(fn=h_validate)

    ig = sub.add_parser("ingest", help="Inbox dosyalarini ekle + dogrula")
    ig.add_argument("files", nargs="+")
    ig.add_argument(
        "--raw",
        action="store_true",
        help="Kanounik format yerine serbest metinden kod cikar",
    )
    ig.add_argument("--no-validate", action="store_true")
    ig.add_argument("--quiet", action="store_true")
    ig.add_argument("--json", action="store_true")
    ig.add_argument("--lang")
    ig.add_argument("--source")
    ig.add_argument("--region")
    ig.add_argument("--hint")
    ig.set_defaults(fn=h_ingest)

    r = sub.add_parser("research", help="Arastirma receteleri")
    rsub = r.add_subparsers(dest="rcmd", required=True)
    rt = rsub.add_parser("take", help="Siradaki sorgu partisini al (round-robin)")
    rt.add_argument("--count", type=int, default=None)
    rt.add_argument("--pack", default=None)
    rt.set_defaults(fn=h_research)
    rp = rsub.add_parser("agent-prompt", help="Paralel arastirma ajani promptu (paket)")
    rp.add_argument("pack")
    rp.add_argument(
        "--outbox",
        default=None,
        help="Ajan cikti dosyasi (orn. inbox/outbox/research-ar-gulf__12.txt)",
    )
    rp.add_argument("--agent", default=None, help="Ajan adi (agent hb/finish icin)")
    rp.add_argument("--token", default=None, help="Ajan kilit tokeni")
    rp.add_argument("--compact", action="store_true", help="Prefix-cache dostu -%%80 daha kisa prompt (varsayilan)")
    rp.add_argument("--full", action="store_true", help="Eski 7.7 KB tam sablonu uret")
    rp.set_defaults(fn=h_research)
    rcb = rsub.add_parser(
        "claim-batch",
        help="Tek cagrida geri-basincli paket kilitle + kompakt prompt dosyalarini yaz (Round 5 EK)",
    )
    rcb.add_argument("--max-slots", type=int, default=None)
    rcb.add_argument("--full", action="store_true")
    rcb.add_argument("--inline", action="store_true")
    rcb.add_argument("--no-files", action="store_true")
    rcb.add_argument("--note", default="claim-batch")
    rcb.add_argument("--lease", type=int, default=None)
    rcb.set_defaults(fn=h_research_claim_batch)
    rpol = rsub.add_parser(
        "policy",
        help="Arastirma paket politikasi (all | tr_only | custom; sahte circuit breaker firtinasini onler)",
    )
    rpol.add_argument("--mode", choices=["all", "tr_only", "custom"], default=None)
    rpol.add_argument("--packs", default="", help="Virgulle ayrilmis izinli paket listesi")
    rpol.add_argument("--note", default="")
    rpol.set_defaults(fn=h_research_policy)
    rsub.add_parser("stats", help="Recipe kullanim istatistikleri").set_defaults(
        fn=h_research
    )
    rsub.add_parser("packs", help="Paket listesi").set_defaults(fn=h_research)

    rep = sub.add_parser("report", help="Markdown rapor")
    rep.add_argument(
        "--write", action="store_true", help="logs/report-latest.md dosyasina yaz"
    )
    rep.add_argument(
        "--history",
        action="store_true",
        help="--write ile reports/ altina tarihli kopya da yaz",
    )
    rep.add_argument(
        "--compact",
        action="store_true",
        help="Stdout'a 57 KB ham rapor yerine <500 B ozet JSON bas (-%%99 token)",
    )
    rep.set_defaults(fn=h_report)

    pa = sub.add_parser("pause", help="Otomasyonu duraklat (kill-switch)")
    pa.add_argument("--note", default="")
    pa.set_defaults(fn=h_pause)
    re_ = sub.add_parser("resume", help="Duraklatmayi kaldir")
    re_.add_argument("--note", default="")
    re_.add_argument(
        "--rearm",
        action="store_true",
        help="Duraklatma kalktiktan sonra gecikmis OpenCode oturumlarini durt",
    )
    re_.set_defaults(fn=h_resume)
    st = sub.add_parser("stop", help="Belirli saat durdur (stop_until)")
    st.add_argument("--hours", type=float, default=None)
    st.add_argument("--note", default="")
    st.set_defaults(fn=h_stop)
    cs = sub.add_parser("clear-stop", help="stop_until temizle")
    cs.set_defaults(fn=h_clear_stop)
    sub.add_parser("status", help="Ozet durum (JSON)").set_defaults(fn=h_status)

    wd = sub.add_parser(
        "watchdog", help="Otomasyon tetik sagligi, bayat kilit temizligi ve re-arm"
    )
    wd.add_argument("--heal", action="store_true", help="Bayat kilit/run temizle")
    wd.add_argument(
        "--rearm", action="store_true", help="Heal + gecikmis oturumlari durt"
    )
    wd.add_argument(
        "--targets", nargs="*", default=None, help="Sadece belirli anahtarlari durt"
    )
    wd.add_argument("--compact", action="store_true", help="LLM dostu -%%90 kompakt cikti")
    wd.add_argument("--since-hash", default=None, help="Degismediyse unchanged:true delta don")
    wd.set_defaults(fn=h_watchdog)

    cc = sub.add_parser(
        "check-codes", help="Kodlari DB'de on-dedupe kontrol et (known vs new)"
    )
    cc.add_argument("codes", nargs="*")
    cc.add_argument("--file", default=None, help="Kodlari dosyadan oku")
    cc.set_defaults(fn=h_check_codes)

    bk = sub.add_parser("backup", help="Tutarli SQLite yedegi al (data/backups)")
    bk.add_argument("--keep", type=int, default=None)
    bk.add_argument("--tag", default="manual")
    bk.set_defaults(fn=h_backup)

    mt = sub.add_parser("maintain", help="SQLite yedekleme + log rotasyonu")
    mt.add_argument("--no-backup", action="store_true")
    mt.add_argument("--no-rotate", action="store_true")
    mt.add_argument("--keep", type=int, default=None)
    mt.add_argument("--max-log-bytes", type=int, default=None)
    mt.add_argument("--tag", default="manual")
    mt.add_argument("--prune-archives", action="store_true", help="14+ gunluk inbox/archive ve eski raporlari buda")
    mt.set_defaults(fn=h_maintain)

    bc = sub.add_parser(
        "boot-check",
        help="Acilis/yeniden baslatma kontrolu + bayat kilit temizligi + tani raporu",
    )
    bc.add_argument("--source", default="manual")
    bc.set_defaults(fn=h_boot_check)
    sub.add_parser(
        "analyze", help="Kuyruk/ajan/arastirma analizi + oneriler (logs/analysis-*.md)"
    ).set_defaults(fn=h_analyze)

    ag = sub.add_parser(
        "agent", help="Ajan yonetimi: list/claim/hb/finish/pause/resume/reset/runs"
    )
    ag.add_argument(
        "agent_cmd",
        choices=[
            "list",
            "claim",
            "hb",
            "finish",
            "pause",
            "resume",
            "reset",
            "runs",
            "work-check",
        ],
    )
    ag.add_argument("name", nargs="?", default=None)
    ag.add_argument("--token", default=None)
    ag.add_argument("--task", default=None)
    ag.add_argument("--lease", type=int, default=None)
    ag.add_argument("--note", default="")
    ag.add_argument("--status", default="done")
    ag.add_argument("--summary", default="")
    ag.add_argument("--limit", type=int, default=None)
    ag.add_argument(
        "--if-work",
        action="store_true",
        help="claim oncesi bekleyen is yoksa kilitleme",
    )
    ag.add_argument(
        "--force",
        action="store_true",
        help="token fencing zorlamasini as (acil kurtarma)",
    )
    ag.set_defaults(fn=h_agent)

    ags = sub.add_parser("agents", help="Coklu ajan yardimcilari")
    agsub = ags.add_subparsers(dest="agents_cmd", required=True)
    nr = agsub.add_parser(
        "next-research", help="Siradaki musait arastirma ajanini (paket) kilitle"
    )
    nr.add_argument("--note", default="")
    nr.add_argument("--lease", type=int, default=None)
    nr.set_defaults(fn=h_agents_next_research)

    vi = sub.add_parser(
        "validate-inbox",
        help="inbox/outbox icindeki ajan ciktilari: ice al + dogrula + arsivle",
    )
    vi.set_defaults(fn=h_validate_inbox)

    cp = sub.add_parser(
        "comptia",
        help="Cok-kanalli WhatsApp koprusu (geri uyumlu 'comptia' takma adi): hedef/kutlama/sohbet kuyrugu",
    )
    cps = cp.add_subparsers(dest="comptia_cmd", required=True)
    ci = cps.add_parser("init", help="Hedef takibini baslat (taban cizgi)")
    ci.add_argument("--reset", action="store_true")
    cps.add_parser("sync", help="Yeni katilim kutlamalari + durum mesaji kuyruga ekle")
    cps.add_parser("chat-job", help="Chat ajani icin bekleyen mesajlar + canli ozet")
    sf = cps.add_parser(
        "send-file", help="UTF-8 dosyadaki metni gonderim kuyruguna ekle"
    )
    sf.add_argument("path")
    sf.add_argument("--kind", default="manual")
    sf.add_argument("--channel", default=None)
    ak = cps.add_parser("ack", help="Islenen kullanici mesajlarini inbox'tan dus")
    ak.add_argument("ids", nargs="+")
    ako = cps.add_parser(
        "ack-outbox",
        help="Yalniz basarili gonderim SONRASINDA outbox mesajini dus ve deftere yaz (A1)",
    )
    ako.add_argument("ids", nargs="+")
    ako.add_argument("--meta", default=None)
    fo = cps.add_parser(
        "fail-outbox",
        help="Basarisiz gonderimi kaydet (5 hata sonrasi deadletter karantinasi)",
    )
    fo.add_argument("id")
    fo.add_argument("--reason", default="send_failed")
    fo.add_argument("--max-attempts", type=int, default=5)
    ci_int = cps.add_parser(
        "integrity",
        help="Outbox teslimat defteri butunluk denetimi (zaman pencereli + resolved destekli)",
    )
    ci_int.add_argument("--window-hours", type=float, default=24.0)
    ci_res = cps.add_parser(
        "resolve-losses",
        help="Fix-sonrasi tarihsel kayiplari APPEND-ONLY resolved olayiyla kapat (EK a)",
    )
    ci_res.add_argument("--reason", default="verified_fix")
    ci_res.add_argument("--ids", nargs="*", default=None)
    ci_res.add_argument("--before", default=None)
    cps.add_parser(
        "bridge-meta",
        help="Bridge JS SHA-256 ozeti ve kuyruk durumu (hash'li kosullu okuma, ~180 B)",
    )
    cps.add_parser(
        "channel-discipline",
        help="Kanal kullanim ve CHANNEL_CONTRACT disiplin denetimi",
    )
    gl = cps.add_parser("goal", help="Yeni katilim hedefini ayarla")
    gl.add_argument("--target", type=int, required=True)
    gl.add_argument(
        "--reset",
        action="store_true",
        help="Sayaci sifirla ve mevcut joinedChat'i taban al",
    )
    cps.add_parser("state", help="CompTIA state JSON")
    cp.set_defaults(fn=h_comptia)

    chs = sub.add_parser(
        "channels", help="Cok-kanalli WhatsApp gruplari: list / mark-created / send"
    )
    chsub = chs.add_subparsers(dest="ch_cmd", required=True)
    chsub.add_parser(
        "list", help="Tum kanallari, ikon yollarini ve bekleyen kuyrugu listele"
    )
    chm = chsub.add_parser(
        "mark-created", help="WhatsApp grubunu olusturuldu olarak isaretle"
    )
    chm.add_argument("channel")
    chm.add_argument("--chat", default=None, help="Opsiyonel yeni grup adi")
    chm.add_argument("--unset", action="store_true", help="created=false yap")
    chm.add_argument("--icon-set", action="store_true", help="icon_set=true isaretle")
    chsd = chsub.add_parser("send", help="Belirli kanala mesaj kuyrukla")
    chsd.add_argument("channel")
    chsd.add_argument("text")
    chsd.add_argument("--kind", default="manual")
    chag = chsub.add_parser("agents-chat-setup", help="Ajanlar Konusuyor grubu tek-atis kurulum sozlesmesi")
    chag.add_argument("--participant", default="+905448993706")
    chco = chsub.add_parser("coalesce", help="Sifir-kayip (lost=0) tekrarli opencode/alerts outbox birlestirme (Round-21 E3)")
    chco.add_argument("--channels", default="opencode,alerts")
    chco.add_argument("--keep-opencode", type=int, default=1)
    chco.add_argument("--no-alert-dedupe", action="store_true")
    chco.add_argument("--apply", action="store_true", help="Gercekten birlestir (varsayilan dry-run)")
    chs.set_defaults(fn=h_channels)

    aut = sub.add_parser(
        "automations",
        help="Kanonik OpenCode otomasyon plani (spec) ve config.json baglama (bind)",
    )
    autsub = aut.add_subparsers(dest="aut_cmd", required=True)
    autsub.add_parser(
        "spec",
        help="6 kanonik C:\\COMPUTERUSEAGENT otomasyon tanimini ve sapmalari listele",
    )
    autsub.add_parser(
        "verify", help="Yeni baglanan otomasyonlarin aktif ve kanonik oldugunu dogrula"
    )
    autsub.add_parser(
        "prompt-audit",
        help="Canli opencode.db otomasyon promptlarini 6 uyumluluk kapisiyla denetle (Round 9)",
    )
    autb = autsub.add_parser(
        "bind", help="Yeni olusturulan automation_id bilgisini config.json'a bagla"
    )
    autb.add_argument("--key", required=True)
    autb.add_argument("--id", required=True)
    autb.add_argument("--session", default=None)
    autb.add_argument("--interval", type=int, default=None)
    aut.set_defaults(fn=h_automations)

    ai = sub.add_parser(
        "archive-invalid",
        help="Kalici gecersiz dogrulanmis kayitlar icin arsiv politikasi (varsayilan dry-run)",
    )
    ai.add_argument("--older-days", type=float, default=14.0)
    ai.add_argument("--diagnose", action="store_true", help="600 stuck unchecked + yaslanan kuyruk dry-run tani raporu")
    ai.add_argument("--apply", action="store_true", help="Arsivle ve expired isaretle")
    ai.set_defaults(fn=h_archive_invalid)

    lp = sub.add_parser(
        "loop", help="Singleton arka plan dongu kayit defteri (list/register/hb/stop)"
    )
    lpsub = lp.add_subparsers(dest="loop_cmd", required=True)
    lpsub.add_parser("list", help="Kayitli donguleri ve dis log sinyallerini listele")
    lpr = lpsub.add_parser("register", help="Singleton dongu kaydet")
    lpr.add_argument("name")
    lpr.add_argument("--pid", type=int, default=None)
    lpr.add_argument("--reason", default="start")
    lph = lpsub.add_parser("hb", help="Dongu heartbeat guncelle")
    lph.add_argument("name")
    lph.add_argument("--pid", type=int, default=None)
    lph.add_argument("--note", default="")
    lps = lpsub.add_parser("stop", help="Donguyu durduruldu isaretle")
    lps.add_argument("name")
    lps.add_argument("--pid", type=int, default=None)
    lps.add_argument("--reason", default="stopped")
    lpret = lpsub.add_parser("retire", help="Eski oturum-ici donguyu kalici emekli et (Round 6 O1)")
    lpret.add_argument("name")
    lpret.add_argument("--reason", default="migrated_to_opencode_automation")
    lpsub.add_parser("conflicts", help="Aktif otomasyon vs eski detached dongu cakisma denetimi (O1)")
    lp.set_defaults(fn=h_loop)

    us = sub.add_parser(
        "usage", help="DB-birincil OpenCode token/Go kullanimi ozeti (v6 sablon)"
    )
    us.add_argument("--update-state", action="store_true")
    us.add_argument("--queue", action="store_true", help="opencode kanalina kuyrukla")
    us.set_defaults(fn=h_usage)

    sl = sub.add_parser(
        "sanitize-logs",
        help="Tarihsel log dosyalarindaki ham davet kodlarini yedekli maskele",
    )
    sl.add_argument("--apply", action="store_true")
    sl.set_defaults(fn=h_sanitize_logs)

    tlp = sub.add_parser(
        "tab-lease", help="wa-join tek-sahip sekme mutex/lease ve sapma gozlemi (5c)"
    )
    tlsub = tlp.add_subparsers(dest="tl_cmd", required=True)
    tlsub.add_parser("status", help="Aktif sekme sahibi, kuyruk ve tab baseline")
    tla = tlsub.add_parser("acquire", help="wa-join sekme kirasi al")
    tla.add_argument("owner")
    tla.add_argument("--token", default=None)
    tla.add_argument("--lease", type=int, default=120)
    tla.add_argument("--purpose", default="")
    tla.add_argument("--tab-id", default=None)
    tla.add_argument("--priority", type=int, default=None)
    tla.add_argument("--no-queue", action="store_true")
    tlta = tlsub.add_parser(
        "try-acquire",
        help="Fail-fast wa-join sekme kirasi (doluysa kuyruga girmez, acquired=true zorunlu)",
    )
    tlta.add_argument("owner")
    tlta.add_argument("--token", default=None)
    tlta.add_argument("--lease", type=int, default=120)
    tlta.add_argument("--purpose", default="")
    tlta.add_argument("--tab-id", default=None)
    tlsc = tlsub.add_parser("skip-check", help="Genellestirilmis WA bos-tur on-kapi kontrolu (bridge/liste/wa_scan/join)")
    tlsc.add_argument("owner")
    tlta.add_argument("--priority", type=int, default=None)
    tlh = tlsub.add_parser("hb", help="wa-join sekme kirasini yenile")
    tlh.add_argument("owner")
    tlh.add_argument("--token", required=True)
    tlh.add_argument("--lease", type=int, default=120)
    tlh.add_argument("--tab-id", default=None)
    tlh.add_argument("--state", default=None)
    tlh.add_argument("--url", default=None)
    tlr = tlsub.add_parser("release", help="wa-join sekme kirasini birak")
    tlr.add_argument("owner")
    tlr.add_argument("--token", default=None)
    tlr.add_argument("--force", action="store_true")
    tlo = tlsub.add_parser(
        "observe", help="Sekme ID/QR durumu bildir (izinsiz degisimde alarm uretir)"
    )
    tlo.add_argument("--tab-id", default=None)
    tlo.add_argument("--url", default="")
    tlo.add_argument("--state", default="ok")
    tlo.add_argument("--observer", default="cli")
    tlo.add_argument("--authorized", action="store_true")
    tlo.add_argument("--no-notify", action="store_true")
    tlsub.add_parser(
        "cadence-audit",
        help="Join kadansi vs 300sn guard ve bekleme butcesi tutarlilik denetimi",
    )
    tlwb = tlsub.add_parser(
        "wait-budget",
        help="Belirli sahip rolu icin lease TTL ve bekleme butcesi sozlesmesi",
    )
    tlwb.add_argument("owner")
    tlp.set_defaults(fn=h_tab_lease)

    bsp = sub.add_parser(
        "bus",
        help="Ajanlar arasi APPEND-ONLY sohbet gunlugu ve Mesaj!=Gorev gelen kutusu (5b)",
    )
    bssub = bsp.add_subparsers(dest="bus_cmd", required=True)
    bst = bssub.add_parser(
        "tail", help="Son ajan sohbet mesajlari ve okunmamis kutular"
    )
    bst.add_argument("--limit", type=int, default=20)
    bst.add_argument("--compact", action="store_true", help="Cift chat_tail alanini atip -%%93 kucuk cikti don")
    bsi = bssub.add_parser("inbox", help="Ajanin gelen kutusunu oku")
    bsi.add_argument("role")
    bsi.add_argument("--all", action="store_true")
    bsi.add_argument("--limit", type=int, default=30)
    bsd = bssub.add_parser(
        "drain", help="Tur bitiminde gelen kutusunu bosalt ve okundu isaretle"
    )
    bsd.add_argument("role")
    bsd.add_argument("--no-ack", action="store_true")
    bsd.add_argument("--limit", type=int, default=30)
    bspost = bssub.add_parser("post", help="Imzali mesaj yaz ([ROL #kisaID] [ETIKET])")
    bspost.add_argument("role")
    bspost.add_argument("session_id")
    bspost.add_argument("text")
    bspost.add_argument("--tag", default="GOZLEM")
    bspost.add_argument("--target", default=None)
    bspost.add_argument("--decision", default=None)
    bspost.add_argument("--reason", default=None)
    bspost.add_argument("--sync-wa", action="store_true")
    bsal = bssub.add_parser("alarm", help="Koordinatore M2 baskilamali alarm yonlendir")
    bsal.add_argument("role")
    bsal.add_argument("session_id")
    bsal.add_argument("title")
    bsal.add_argument("--evidence", default="")
    bsal.add_argument("--rec", default="")
    bsal.add_argument("--severity", default="P1")
    bsal.add_argument("--cooldown", type=int, default=60)
    bsal.add_argument("--nudge", action="store_true")
    bsal.add_argument("--wa-alert", action="store_true")
    bssub.add_parser(
        "verify", help="opencode-ici-sohbet.md APPEND-ONLY butunluk denetimi"
    )
    bsrec = bssub.add_parser(
        "recover", help="Silinen sohbet satirlarini yedek + bus.jsonl'den geri yukle"
    )
    bsrec.add_argument("--dry-run", action="store_true")
    bssub.add_parser(
        "migration-status",
        help="bus.jsonl tek-kaynak goc durumu ve eski dosya emeklilik denetimi",
    )
    bssa = bssub.add_parser(
        "sig-audit", help="Sohbet gunlugunde [ROL #6-kar] imza uyum orani denetimi"
    )
    bssa.add_argument("--limit", type=int, default=120)
    bsnd = bssub.add_parser(
        "nudge", help="Ajanlar arasi cooldown'lu [DURTME] (Mesaj!=Gorev)"
    )
    bsnd.add_argument("role")
    bsnd.add_argument("session_id")
    bsnd.add_argument("target")
    bsnd.add_argument("reason")
    bsnd.add_argument("--cooldown", type=int, default=15)
    bsst = bssub.add_parser("standup", help="Gunluk 1 satirlik filo ozeti ([OZET])")
    bsst.add_argument("--role", default="KOORDINATOR")
    bsst.add_argument("--session-id", default=None)
    bsst.add_argument("--force", action="store_true")
    bsra = bssub.add_parser(
        "resilient-alert",
        help="Cok-yollu guvenilir alarm + gunluk standup yedegi (Round 4 A3)",
    )
    bsra.add_argument("role")
    bsra.add_argument("session_id")
    bsra.add_argument("title")
    bsra.add_argument("--evidence", default="")
    bsra.add_argument("--rec", default="")
    bsra.add_argument("--severity", default="P1")
    bsra.add_argument("--cooldown", type=int, default=60)
    bsra.add_argument("--no-standup", action="store_true")
    bsp.set_defaults(fn=h_bus)

    idp = sub.add_parser(
        "identities",
        help="Ajan kimlik/kisa-ID kayit defteri, pin ve rol sinirlari (5a/v2.14)",
    )
    idsub = idp.add_subparsers(dest="id_cmd", required=True)
    idsub.add_parser("list", help="Kayitli kalici ajanlari listele")
    idsub.add_parser(
        "contracts", help="Makine okunur rol sinir sozlesmeleri (Denetci vs Supervizor)"
    )
    idsub.add_parser(
        "verify-unique",
        help="opencode.db oturumlarinda 6-kar kisa ID tekilligini dogrula",
    )
    idsub.add_parser(
        "sync",
        help="agent_registry.json + ajan-kayit-defteri.md + oturum-id-haritasi.md esitle",
    )
    idpin = idsub.add_parser(
        "pin", help="Oturumu silmeye karsi korumali (protected=true) isaretle"
    )
    idpin.add_argument("identifier")
    idunpin = idsub.add_parser(
        "unpin", help="Oturumun pin korumasini kaldir (protected=false)"
    )
    idunpin.add_argument("identifier")
    idpins = idsub.add_parser(
        "pins", help="PIN gorunurluk raporu ve data/pinned_sessions.json aynasi"
    )
    idpins.add_argument("--sync-mirror", action="store_true")
    idcp = idsub.add_parser(
        "check-perm", help="Rol sinir sozlesmesi teknik eylem izni denetimi"
    )
    idcp.add_argument("role")
    idcp.add_argument("action")
    idr = idsub.add_parser("register", help="Yeni ajan kimligi kaydet")
    idr.add_argument("role")
    idr.add_argument("session_id")
    idr.add_argument("--title", default="")
    idr.add_argument("--purpose", default="")
    idr.add_argument("--unprotected", action="store_true")
    idp.set_defaults(fn=h_identities)

    efp = sub.add_parser(
        "efficiency",
        help="Verimlilik metrikleri, kaynak 429/captcha rotasyonu ve join kalite kapisi (5e)",
    )
    efsub = efp.add_subparsers(dest="eff_cmd", required=True)
    efm = efsub.add_parser(
        "metrics", help="Ajan tur suresi, basari/atlama ve 429/captcha oranlari"
    )
    efm.add_argument("--recent", type=int, default=60)
    efs = efsub.add_parser(
        "sources", help="Kaynak blokaj durumu ve onerilen temiz kaynaklar"
    )
    efs.add_argument("--candidates", default="")
    efs.add_argument("--topic", default=None)
    efrs = efsub.add_parser(
        "record-source", help="Kaynak 429/captcha/ok sonucunu kaydet"
    )
    efrs.add_argument("source")
    efrs.add_argument("outcome")
    efrs.add_argument("--added", type=int, default=0)
    efrs.add_argument("--note", default="")
    efrs.add_argument("--topic", default=None)
    efsub.add_parser("join-gate", help="Join gereksiz-tur onleyici hizli kontrol")
    efsub.add_parser(
        "cadence",
        help="Join kadansi vs 300sn guard cakisma ve gunluk skip orani denetimi",
    )
    efsub.add_parser(
        "validate-capacity",
        help="Unchecked kuyruguna orantili onerilen validate kapasitesi",
    )
    efsub.add_parser(
        "backpressure", help="Kuyruk doyum & 429 duvari arastirma geri-basinc durumu"
    )
    efsub.add_parser(
        "diversity", help="Arama motoru vs sosyal medya kaynak cesitlilik raporu"
    )
    efsub.add_parser(
        "quality", help="Canli kaynak/dil join donusum kalite istatistikleri"
    )
    efg = efsub.add_parser(
        "gate-check",
        help="Bir grup kodunu aktif konu (veya --topic) kalite kapisindan gecir",
    )
    efg.add_argument("code")
    efg.add_argument("--topic", default=None)
    efg.add_argument("--record", action="store_true")
    efp.set_defaults(fn=h_efficiency)

    ssp = sub.add_parser(
        "sessions",
        help="Oturum yasam dongusu denetimi, cocuk oturumlar, pin korumasi ve temizlik (5f/v2.14)",
    )
    sssub = ssp.add_subparsers(dest="ses_cmd", required=True)
    ssa = sssub.add_parser(
        "audit",
        help="Korunan, isim-duzeltme gereken ve yasli ust+cocuk oturumlari raporla",
    )
    ssa.add_argument("--stale-hours", type=float, default=48.0)
    ssa.add_argument("--child-stale-hours", type=float, default=12.0)
    ssc = sssub.add_parser(
        "cleanup", help="Korumasiz yasli oturumlari listele veya --apply ile temizle"
    )
    ssc.add_argument("--stale-hours", type=float, default=48.0)
    ssc.add_argument("--child-stale-hours", type=float, default=12.0)
    ssc.add_argument("--include-children", action="store_true")
    ssc.add_argument("--max-delete", type=int, default=50)
    ssc.add_argument("--apply", action="store_true")
    sspc = sssub.add_parser(
        "prune-children",
        help="Cocuk oturum birikimini PIN/mesgul koruyarak temizle (varsayilan dry-run)",
    )
    sspc.add_argument("--max-age-hours", type=float, default=6.0)
    sspc.add_argument("--max-delete", type=int, default=100)
    sspc.add_argument("--apply", action="store_true")
    ssp.set_defaults(fn=h_sessions)

    scp = sub.add_parser(
        "screenshot",
        help="Ekran goruntusu butunluk, bos-kare ve klasor denetimi (v2.14)",
    )
    scsub = scp.add_subparsers(dest="sc_cmd", required=True)
    scv = scsub.add_parser("verify", help="Tek PNG/JPEG dosyasini dogrula")
    scv.add_argument("path")
    sca = scsub.add_parser(
        "audit", help="Klasordeki tum ekran goruntulerini toplu denetle (mtime+size disk onbellekli)"
    )
    sca.add_argument("dir")
    sca.add_argument("--expected", default="")
    sca.add_argument("--no-cache", action="store_true", help="Disk onbellegini atla (soguk tam tarama)")
    scpd = scsub.add_parser(
        "prune-dupes", help="Ayni SHA-256'ya sahip kopya ekran goruntulerini arsive ayir"
    )
    scpd.add_argument("dir")
    scpd.add_argument("--apply", action="store_true", help="Kopyalari _duplicates_archive altina tasi")
    scsub.add_parser(
        "plan",
        help="Kayitli ust + aktif cocuk oturumlar icin ekran goruntusu yakalama plani",
    )
    scbs = scsub.add_parser(
        "batch-spec",
        help="14 oturum hizli capture-batch JSON spesifikasyonu ve hiz tahmini",
    )
    scbs.add_argument("--out-dir", default=None)
    scp.set_defaults(fn=h_screenshot)

    bh = sub.add_parser(
        "browse-health",
        help="OpenCode Browse role & zombi WS tespiti / guvenli restart (v2.15)",
    )
    bh.add_argument(
        "--probe",
        action="store_true",
        help="Guvenli about:blank target create+close testi (WA'ya dokunmaz)",
    )
    bh.add_argument(
        "--heal",
        action="store_true",
        help="Yari-acik zombi WS tespit edilirse browse.exe restart ile onar",
    )
    bh.add_argument(
        "--force",
        action="store_true",
        help="Cooldown atlayarak zorla browse.exe restart",
    )
    bh.add_argument(
        "--smoke",
        action="store_true",
        help="Onarim sonrasi about:blank target create+close dogrulamasi",
    )
    bh.add_argument(
        "--settings-audit",
        action="store_true",
        help="OpenCode Browse 0.5.1 ayar uyumunu denetle (Round 8)",
    )
    bh.add_argument(
        "--apply-settings",
        action="store_true",
        help="OpenCode Browse 0.5.1 ayarlarini HajjBot politikasina uygula",
    )
    bh.add_argument(
        "--capabilities",
        action="store_true",
        help="OpenCode Browse 0.5.1 canli yetenekler ve wa-join sozlesme raporu",
    )
    bh.add_argument(
        "--self-heal-cycle",
        action="store_true",
        help="Uctan uca probe->heal->post-probe extension kurtarma dongusu (Round 10 K3)",
    )
    bh.set_defaults(fn=h_browse_health)

    mcph = sub.add_parser(
        "mcp-health",
        help="MCP nesil (epoch) tazeligi ve bayat surec saglik raporu (v2.15)",
    )
    mcph.add_argument("--no-procs", action="store_true")
    mcph.set_defaults(fn=h_mcp_health)

    dbh = sub.add_parser(
        "db-hygiene",
        help="SQLite DB buyume, tablo dagilimi ve telemetri budama (v2.14)",
    )
    dbh.add_argument("--prune", action="store_true", help="Telemetri budama dry-run")
    dbh.add_argument(
        "--prune-apply",
        action="store_true",
        help="Fazla events/agent_runs satirlarini temizle",
    )
    dbh.add_argument("--keep-events", type=int, default=5000)
    dbh.add_argument("--keep-runs", type=int, default=2000)
    dbh.set_defaults(fn=h_db_hygiene)

    flp = sub.add_parser(
        "fleet",
        help="Tek bakista tum ajan filosu, sekme kilidi, verimlilik ve sohbet ozeti (5d)",
    )
    flp.add_argument("--compact", action="store_true", help="LLM dostu -%%95 kompakt filo ozeti")
    flp.add_argument("--since-hash", default=None, help="Degismediyse unchanged:true delta don")
    flp.set_defaults(fn=h_fleet)

    zlp = sub.add_parser(
        "zero-llm",
        help="Bos-tur zero-LLM on-kapi ve deterministik calistirici (Round 5)",
    )
    zlp.add_argument(
        "role",
        choices=[
            "join",
            "validate",
            "report",
            "chat",
            "research",
            "tr-research",
            "bridge",
            "auditor",
            "supervisor",
            "wa-scan",
            "liste",
            "cleanup",
            "usage",
            "summary",
        ],
    )
    zlp.add_argument(
        "--execute",
        action="store_true",
        help="validate/report icin isi 0 LLM tokeniyle dogrudan calistir",
    )
    zlp.add_argument("--since-hash", default=None)
    zlp.set_defaults(fn=h_zero_llm)

    tep = sub.add_parser(
        "token-economy",
        help="Canli opencode.db rol bazli 24sa token tuketimi ve baglam/cache_read denetimi",
    )
    tep.add_argument("--hours", type=float, default=24.0)
    tep.add_argument(
        "--context-audit",
        action="store_true",
        help="Aktif otomasyon oturumlarinin son-tur cache_read baglam sismesini ve 3.926B tasarruf modelini olc",
    )
    tep.add_argument(
        "--budgets",
        action="store_true",
        help="Rol bazli tur-basi baglam butcesi uyum raporunu goster (Round 6 Ku5)",
    )
    tep.add_argument(
        "--diet",
        action="store_true",
        help="5 agir uc payload diyeti + tur-basi oturum sıkistirma raporu (Round 9)",
    )
    tep.add_argument(
        "--compaction-plan",
        action="store_true",
        help="Baglam butcesini asan oturumlar icin /compact eylem plani (Round 9)",
    )
    tep.add_argument(
        "--auto-compact",
        action="store_true",
        help="K-105 v11.0 Context Governor: Bosta sisen isci oturumlarini epizodik hafiza + resmi API ile compact et (KOMUTAN korumali)",
    )
    tep.add_argument("--dry-run", action="store_true", help="--auto-compact icin kuru calistirma")
    tep.add_argument("--max-per-run", type=int, default=3, help="--auto-compact tur basi en fazla oturum")
    tep.set_defaults(fn=h_token_economy)

    docp = sub.add_parser("doctor", help="18-degismezli kok teshis ve guvenli oto-onarim doktoru (Round 6 A23)")
    docp.add_argument("--fix", action="store_true", help="Guvenli otomatik onarimlari uygula")
    docp.set_defaults(fn=h_doctor)

    qip = sub.add_parser("query-intel", help="Sorgu/paket verim matrisi ve 4-yonlu kok neden tanisi (Round 6 K5)")
    qisub = qip.add_subparsers(dest="qi_cmd")
    qid = qisub.add_parser("diagnose", help="Paket & motor verim tanisini goster")
    qid.add_argument("--pack", default=None)
    qisub.add_parser("feedback", help="Kapali devre motor & recete rotasyon geri bildirimi (Round 10 O1)")
    qir = qisub.add_parser("record", help="Sorgu sonucunu 4-yonlu siniflandirmayla kaydet")
    qir.add_argument("pack")
    qir.add_argument("engine")
    qir.add_argument("--query", default="")
    qir.add_argument("--found", type=int, default=0)
    qir.add_argument("--added", type=int, default=0)
    qir.add_argument("--dupes", type=int, default=0)
    qir.add_argument("--outcome", default="ok")
    qir.add_argument("--note", default="")
    qip.set_defaults(fn=h_query_intel)

    aap = sub.add_parser("auth-assist", help="Uzaktan telefon-kodu giris rehberi ve kisa-omurlu QR durumu (Round 6 Ku6)")
    aap.add_argument("--purge-qr", action="store_true")
    aap.set_defaults(fn=h_auth_assist)

    rcp = sub.add_parser(
        "reconcile",
        help="Snapshot -> DB kesin davet kodu kesisimi uzlastirmasi (Round 5 EK b)",
    )
    rcsub = rcp.add_subparsers(dest="rec_cmd", required=True)
    rcs = rcsub.add_parser("snapshot", help="Snapshot kod kesisimini pending_check ile uzlastir (ad benzerligi ASLA isaretlenmez)")
    rcs.add_argument("--file", default=None)
    rcs.add_argument("--apply", action="store_true", help="Kesin kod eslesmelerini resmi already_member yoluyla uygula")
    rcs.add_argument("--only-pending", action="store_true")
    rce = rcsub.add_parser("enrich", help="Snapshot kayitlarindaki URL/aciklamalardan invite_code alanini normalle")
    rce.add_argument("--file", default=None)
    rce.add_argument("--write", action="store_true")
    rcep = rcsub.add_parser("extract-plan", help="Snapshot'ta invite_code'u eksik gruplar icin oncelikli cikarma plani (Round 10 O4)")
    rcep.add_argument("--file", default=None)
    rcep.add_argument("--limit", type=int, default=30)
    rcp.set_defaults(fn=h_reconcile)

    omp = sub.add_parser(
        "outcome-model",
        help="Sonuc-ogrenmeli readonly/already_member join kalite modeli",
    )
    omp.add_argument("--train", action="store_true", help="Modeli yeniden egitip DB state'e kaydet")
    omp.set_defaults(fn=h_outcome_model)

    tpp = sub.add_parser(
        "topics",
        help="Konu-agnostik grup kesfi kayit defteri (Round 4 E1/E2/E3, v2.16)",
    )
    tpsub = tpp.add_subparsers(dest="tp_cmd", required=True)
    tpl = tpsub.add_parser("list", help="Kayitli konulari ve aktif konuyu listele")
    tpl.add_argument("--only-enabled", action="store_true")
    tpsub.add_parser("active", help="Aktif kesif/katilim konusunu goster")
    tpu = tpsub.add_parser("use", help="Aktif konuyu degistir (konu konu ilerleme)")
    tpu.add_argument("slug")
    tpa = tpsub.add_parser("add", help="Kod degisikligi olmadan yeni konu kaydet")
    tpa.add_argument("slug")
    tpa.add_argument("--title", default="")
    tpa.add_argument("--description", default="")
    tpa.add_argument(
        "--keywords", default="", help="Virgulle ayrilmis pozitif anahtar kelimeler"
    )
    tpa.add_argument("--pattern", default="", help="Dogrudan regex positive_pattern")
    tpa.add_argument("--exclude", default="", help="Opsiyonel regex exclude_pattern")
    tpa.add_argument("--terms", default="", help="'|' ile ayrilmis arama terimleri")
    tpa.add_argument("--sites", default="", help="Virgulle ayrilmis hedef siteler")
    tpa.add_argument("--languages", default="tr")
    tpa.add_argument("--regions", default="Türkiye")
    tpa.add_argument("--priority", type=int, default=70)
    tpa.add_argument("--bonus-json", default=None, help="JSON bonus_signals dizisi")
    tpc = tpsub.add_parser(
        "classify",
        help="Grup kodunu kayitli tum konulara gore cok-etiketli siniflandir",
    )
    tpc.add_argument("code")
    tpr = tpsub.add_parser(
        "recipes", help="Konu icin dinamik arama/sosyal medya receteleri uret"
    )
    tpr.add_argument("slug", nargs="?", default=None)
    tppr = tpsub.add_parser("prompt", help="Konu icin arastirma alt-ajan promptu uret")
    tppr.add_argument("slug", nargs="?", default=None)
    tppr.add_argument("--outbox", default=None)
    tppr.add_argument("--agent", default=None)
    tppr.add_argument("--token", default=None)
    tpua = tpsub.add_parser(
        "update-activity",
        help="E3: WA ici taramadan gelen uye sayisi ve son mesaj tazeligini isle",
    )
    tpua.add_argument("code")
    tpua.add_argument("--members", type=int, default=None)
    tpua.add_argument("--last-msg", default=None)
    tpua.add_argument("--topic", default=None)
    tpsub.add_parser(
        "benchmark",
        help="Tum kayitli konular icin canli DB eslesmesi, recete ve source_health hazirlik olcumu",
    )
    tpsub.add_parser("dashboard", help="Konu basina gercek DB verim panosu (Round 10 Y1)")
    tpsub.add_parser("calendar", help="Konu basina gunluk rotasyon kesif takvimi (Round 10 Y1)")
    tpsub.add_parser("rotate", help="Tek komutla takvimdeki siradaki etkin konuya gec (Round 10 Y1)")
    tpp.set_defaults(fn=h_topics)

    flp = sub.add_parser(
        "fix-langs",
        help="Yanlis lang etiketli Endonezce/Arapca/TR kayitlarini idempotent duzelt (Round 7)",
    )
    flp.add_argument("--apply", action="store_true", help="Degisiklikleri DB'ye uygula (varsayilan dry-run)")
    flp.add_argument("--only-id", action="store_true", help="Yalniz Endonezce tr->id duzeltmesini uygula")
    flp.set_defaults(fn=h_fix_langs)

    lyp = sub.add_parser(
        "layout",
        help="Masaustu ekran duzeni, ortusme denetimi ve sifir-ortusmeli profil yoneticisi (Round 8)",
    )
    lysub = lyp.add_subparsers(dest="ly_cmd", required=True)
    lysub.add_parser("list", help="Gercek pencereleri (overlay/cloaked haric) listele")
    lysub.add_parser("audit", help="Ortusme yuzdesi, Chrome sismesi ve temizlik skoru (0-100)")
    lysub.add_parser("profiles", help="5 sifir-ortusmeli yerlesim profilini ve odak kurallarini goster")
    lysub.add_parser("policy", help="Tek odak sahibi ve arka-plan ajan kurallarini goster")
    lysub.add_parser("tidy", help="Basibos terminal/ayar/Taskmgr pencerelerini alta al")
    lya = lysub.add_parser("apply", help="DWM kenar telafili sifir-ortusmeli ekran profilini uygula")
    lya.add_argument("profile", nargs="?", default="tri-command", choices=["tri-command", "ops-split", "dev-split", "agent-pair", "focus-wa"])
    lya.add_argument("--no-tidy", action="store_true", help="Diger pencereleri alta alma")
    lya.add_argument("--focus", default=None, help="Uygulama sonrasi one getirilecek bolge (antigravity|opencode|chrome)")
    lysc = lysub.add_parser("scenarios", help="Gorev senaryosuna gore ekran profili yonlendirme matrisi (Round 9)")
    lysc.add_argument("scenario", nargs="?", default=None)
    lymv = lysub.add_parser("move", help="Pencereyi DWM telafili (X, Y) koordinatina tasi (Round 9)")
    lymv.add_argument("app")
    lymv.add_argument("--x", type=int, default=None)
    lymv.add_argument("--y", type=int, default=None)
    lyrs = lysub.add_parser("resize", help="Pencereyi DWM telafili (W x H) boyutlandir (Round 9)")
    lyrs.add_argument("app")
    lyrs.add_argument("--width", type=int, default=None)
    lyrs.add_argument("--height", type=int, default=None)
    lysl = lysub.add_parser("slide", help="Pencereyi left|right|up|down yonunde piksel adimiyla kaydir (Round 9)")
    lysl.add_argument("app")
    lysl.add_argument("direction", choices=["left", "right", "up", "down"])
    lysl.add_argument("--step", type=int, default=120)
    lysc2 = lysub.add_parser("scale", help="Pencereyi yuzdesel buyut (+15) veya kucult (-15) (Round 9)")
    lysc2.add_argument("app")
    lysc2.add_argument("delta_pct", type=int)
    lyst = lysub.add_parser("state", help="Pencereyi minimize/maximize/restore et (Chrome minimize engelli)")
    lyst.add_argument("app")
    lyst.add_argument("window_state", choices=["minimize", "maximize", "restore"])
    lyst.add_argument("--force", action="store_true")
    lysw = lysub.add_parser("swap", help="Iki pencerenin ekrandaki yerlerini DWM telafili takas et")
    lysw.add_argument("app_a")
    lysw.add_argument("app_b")
    lywt = lysub.add_parser("watch", help="Canli ekran + Browse 0.5.1 delta + PNG degisim izleme turu (Round 9)")
    lywt.add_argument("--no-browser", action="store_true")
    lywt.add_argument("--diff", action="store_true", help="Masustu PNG bazli degisim orani olc")
    lywt.add_argument("--history", action="store_true", help="Son izleme gecmisini don")
    lywt.add_argument("--limit", type=int, default=10)
    lyp.set_defaults(fn=h_layout)

    lrp = sub.add_parser(
        "link-registry",
        help="Merkezi Link Kayit Defteri (lists/link-kayit-defteri.csv) cift-tiklama engeli (Round 9)",
    )
    lrsub = lrp.add_subparsers(dest="lr_cmd", required=True)
    lrsub.add_parser("stats", help="Link Kayit Defteri ozet istatistikleri")
    lrchk = lrsub.add_parser("check", help="Verilen kodlarin daha once denenip denenmedigini kontrol et")
    lrchk.add_argument("codes", nargs="+")
    lrp.set_defaults(fn=h_link_registry)

    cmp_p = sub.add_parser("campaign", help="Kategori bazli guvenli kampanya gonderim motoru (Round 10 Y2)")
    cmps = cmp_p.add_subparsers(dest="camp_cmd", required=True)
    cmpl = cmps.add_parser("plan", help="Pacing, opt-out ve mukerrer korumali kampanya onizleme plani")
    cmpl.add_argument("campaign_id")
    cmpl.add_argument("--template", required=True)
    cmpl.add_argument("--topic", default=None)
    cmpl.add_argument("--lang", default=None)
    cmpl.add_argument("--interval", type=int, default=180)
    cmpl.add_argument("--cap", type=int, default=20)
    cmpoa = cmps.add_parser("optout-add", help="Grup kodu/adini kalici opt-out listesine ekle")
    cmpoa.add_argument("identifier")
    cmpoa.add_argument("--reason", default="user_optout")
    cmpor = cmps.add_parser("optout-rm", help="Opt-out kaydini kaldir")
    cmpor.add_argument("identifier")
    cmps.add_parser("optout-list", help="Tum opt-out kayitlarini listele")
    cmpr = cmps.add_parser("receipt", help="Kampanya gonderim makbuzunu ledger'a kaydet")
    cmpr.add_argument("campaign_id")
    cmpr.add_argument("code")
    cmpr.add_argument("--name", default="")
    cmpr.add_argument("--outcome", default="sent")
    cmp_p.set_defaults(fn=h_campaign)

    lhp = sub.add_parser("link-health", help="Pending kodlar icin HTTP expiry on-eleme saglik probu (Round 10 Y3)")
    lhp.add_argument("--limit", type=int, default=20)
    lhp.add_argument("--min-age-days", type=float, default=0.0)
    lhp.add_argument("--topic", default=None)
    lhp.add_argument("--apply", action="store_true", help="Kesin expired linkleri status=expired isaretle")
    lhp.set_defaults(fn=h_link_health)

    snp = sub.add_parser("snap", help="Komutla aninda dogrulamali ekran goruntusu (<30sn SLA, Round 10 Y5)")
    snp.add_argument("target", nargs="?", default="desktop", help="desktop|antigravity|opencode|chrome|<short_id>")
    snp.add_argument("--out", default=None)
    snp.set_defaults(fn=h_snap)

    ddp = sub.add_parser("daily-digest", help="Sabit saatli gunluk tek-sayfa yonetici ozeti (Round 10 Y6)")
    ddp.add_argument("--queue", action="store_true", help="status kanalina idempotent olarak kuyrukla")
    ddp.add_argument("--force", action="store_true")
    ddp.add_argument("--hour", type=int, default=21)
    ddp.set_defaults(fn=h_daily_digest)

    ldp = sub.add_parser("linked-devices", help="WhatsApp bagli cihaz envanteri ve bilinmeyen cihaz P0 alarmi (Round 10 Y7)")
    ldsub = ldp.add_subparsers(dest="ld_cmd", required=True)
    ldsub.add_parser("status", help="Onayli bagli cihaz envanterini goster")
    lda = ldsub.add_parser("approve", help="Cihazi onayli envantere ekle")
    lda.add_argument("name")
    lda.add_argument("--platform", default="")
    lda.add_argument("--label", default="")
    ldc = ldsub.add_parser("check", help="'|' ile ayrilmis gozlemlenen cihazlari baz cizgisiyle karsilastir")
    ldc.add_argument("devices")
    ldc.add_argument("--no-alarm", action="store_true")
    ldp.set_defaults(fn=h_linked_devices)

    cdp = sub.add_parser("cadence", help="Kuyruk baskisina gore dinamik otomasyon kadansi olcekleyici (Round 10 Y8)")
    cdp.add_argument("--apply", action="store_true", help="Onerilen araliklari config.json'a uygula")
    cdp.set_defaults(fn=h_cadence)

    rdp = sub.add_parser("restore-drill", help="Canli DB'ye dokunmadan izole yedek geri-yukleme provasi (Round 10 O8)")
    rdp.add_argument("--file", default=None)
    rdp.set_defaults(fn=h_restore_drill)

    lret = sub.add_parser("log-retention", help="Eski rotasyonlu loglar ve watcher PNG saklama politikasi (Round 10 O7)")
    lret.add_argument("--days", type=float, default=14.0)
    lret.add_argument("--png-days", type=float, default=7.0)
    lret.add_argument("--apply", action="store_true")
    lret.set_defaults(fn=h_log_retention)

    clp = sub.add_parser("clean-pending", help="pending_check icindeki spam ve tekrarli ad kumelerini temizle (Round 10 K2)")
    clp.add_argument("--apply", action="store_true")
    clp.set_defaults(fn=h_clean_pending)

    def _h_coord_brief(args):
        from .agents_r11 import koordinator as r11_kor

        conn = _conn()
        try:
            out(r11_kor.coordinator_brief(conn))
        finally:
            conn.close()

    def _h_pre_resume(args):
        from .agents_r11 import koordinator as r11_kor

        conn = _conn()
        try:
            out(r11_kor.pre_resume_readiness_check(conn))
        finally:
            conn.close()

    sub.add_parser("coord-brief", help="14 ajanlik tek-cagri <1.8 KB koordinator brifingi (Round 11)").set_defaults(fn=_h_coord_brief)
    sub.add_parser("pre-resume", help="Uretim baslatma 10-kapili on-ucus hazirlik karnesi (Round 11)").set_defaults(fn=_h_pre_resume)

    def _h_sla_scorecard(args):
        from . import fleet_intel

        conn = _conn()
        try:
            out(fleet_intel.fleet_sla_scorecard(conn))
        finally:
            conn.close()

    def _h_savings_sim(args):
        from . import fleet_intel

        conn = _conn()
        try:
            out(fleet_intel.token_savings_simulator(conn, hours=float(getattr(args, "hours", 24) or 24)))
        finally:
            conn.close()

    def _h_migration_bundle(args):
        from . import fleet_intel

        out(fleet_intel.automation_migration_bundle(write_plan=bool(getattr(args, "write", False))))

    def _h_fleet_timeline(args):
        from . import fleet_intel

        conn = _conn()
        try:
            out(fleet_intel.cross_agent_event_timeline(conn, limit=int(getattr(args, "limit", 40) or 40)))
        finally:
            conn.close()

    def _h_backup_retention(args):
        from . import fleet_intel

        out(fleet_intel.backup_smart_retention(keep_recent=int(getattr(args, "keep", 15) or 15), dry_run=not bool(getattr(args, "apply", False))))

    sub.add_parser("sla-scorecard", help="14-ajan A+/A/B/C/D SLA karnesi (Round 12)").set_defaults(fn=_h_sla_scorecard)
    ssp = sub.add_parser("savings-sim", help="Canli 24s token bazli Round-11/12 tasarruf simulasyonu (Round 12)")
    ssp.add_argument("--hours", type=float, default=24.0)
    ssp.set_defaults(fn=_h_savings_sim)
    mbp = sub.add_parser("migration-bundle", help="Suruklenmis/eski otomasyonlar icin salt-okunur v2.23 migrasyon paketi (Round 12)")
    mbp.add_argument("--write", action="store_true")
    mbp.set_defaults(fn=_h_migration_bundle)
    ftp = sub.add_parser("fleet-timeline", help="Capraz-ajan olay/bus/run zaman cizelgesi (Round 12)")
    ftp.add_argument("--limit", type=int, default=40)
    ftp.set_defaults(fn=_h_fleet_timeline)
    brp = sub.add_parser("backup-retention", help="Kilometre-tasi korumali akilli yedek saklama politikasi (Round 12)")
    brp.add_argument("--keep", type=int, default=15)
    brp.add_argument("--apply", action="store_true")
    brp.set_defaults(fn=_h_backup_retention)

    def _h_data_quality(args):
        from . import data_quality

        conn = _conn()
        try:
            if getattr(args, "apply", False):
                out(data_quality.heal_data_quality(conn, apply=True))
            else:
                out(data_quality.audit_data_quality(conn))
        finally:
            conn.close()

    def _h_fleet_simulate(args):
        from . import fleet_simulator

        conn = _conn()
        try:
            out(fleet_simulator.run_e2e_fleet_simulation(conn, include_restore_drill=not bool(getattr(args, "no_drill", False))))
        finally:
            conn.close()

    def _h_fleet_predict(args):
        from . import anomaly_predictor

        conn = _conn()
        try:
            out(anomaly_predictor.predict_fleet_anomalies(conn))
        finally:
            conn.close()

    dqp = sub.add_parser("data-quality", help="SQLite veri kalitesi rontgeni ve kaymis lang/region onarimi (Round 13)")
    dqp.add_argument("--apply", action="store_true")
    dqp.set_defaults(fn=_h_data_quality)
    fsp = sub.add_parser("fleet-simulate", help="8-asamali uctan-uca filo kuru-kosu simulatoru (Round 13)")
    fsp.add_argument("--no-drill", action="store_true")
    fsp.set_defaults(fn=_h_fleet_simulate)
    sub.add_parser("fleet-predict", help="Ongorucu anomali, kuyruk yaslanma, disk ve token pisti raporu (Round 13)").set_defaults(fn=_h_fleet_predict)

    def _h_r14_telemetry(args):
        from .agents_r14 import a14_koordinator

        conn = _conn()
        try:
            out(a14_koordinator.fleet_r14_telemetry_summary(conn))
        finally:
            conn.close()

    def _h_r14_presence(args):
        from . import comm_v2

        out(comm_v2.presence_audit())

    def _h_r14_decisions(args):
        from . import autonomy_core

        out(autonomy_core.list_decisions(role=getattr(args, "role", None) or None, limit=int(getattr(args, "limit", 50) or 50)))

    def _h_r14_m5_queue(args):
        from . import autonomy_core

        out(autonomy_core.list_m5_approval_cards())

    sub.add_parser("r14-telemetry", help="14x13 tam-mesh, presence, otonomi ve M5 ozet telemetrisi (Round 14)").set_defaults(fn=_h_r14_telemetry)
    sub.add_parser("r14-presence", help="14 ajan canli presence/nabiz denetimi (Round 14)").set_defaults(fn=_h_r14_presence)
    r14d = sub.add_parser("r14-decisions", help="Gerekceli otonomi karar gunlugu (Round 14)")
    r14d.add_argument("--role", default=None)
    r14d.add_argument("--limit", type=int, default=50)
    r14d.set_defaults(fn=_h_r14_decisions)
    sub.add_parser("r14-m5-queue", help="M5/V2 onay karti kuyrugu (Round 14)").set_defaults(fn=_h_r14_m5_queue)

    def _exec_control_plane(args):
        from . import execution_plane, opencode_control

        sc = getattr(args, "cp_cmd", None) or "status"
        if sc == "surfaces":
            return execution_plane.audit_direct_execution_surfaces(), True
        if sc == "audit":
            return {
                "summary": execution_plane.audit_summary(hours=float(getattr(args, "hours", 24.0) or 24.0)),
                "tail": execution_plane.read_audit_tail(limit=int(getattr(args, "limit", 25) or 25)),
            }, True
        if sc == "stop-momentum":
            return opencode_control.detect_stop_momentum_sessions(
                include_context=bool(getattr(args, "context", False))
            ), True
        if sc == "verify-guard":
            pl = execution_plane.detect_caller_plane(allow_web_ui=True)
            surf = execution_plane.audit_direct_execution_surfaces()
            return {
                "ok": bool(surf.get("ok")),
                "policy_version": execution_plane.POLICY_VERSION,
                "caller_plane": pl,
                "would_block_direct_agent_exec": not bool(pl.get("allowed_execution")),
                "surfaces_protected": f"{surf['protected_count']}/{surf['total_surfaces']}",
            }, True
        if sc == "observe":
            return opencode_control.observe_opencode_execution(
                args.target,
                since_iso=getattr(args, "since", None) or None,
                include_context=not bool(getattr(args, "no_context", False)),
            ), True
        if sc == "dispatch":
            return opencode_control.dispatch_session_prompt(
                args.target,
                args.text,
                delivery=getattr(args, "delivery", "steer") or "steer",
                resume=not bool(getattr(args, "no_resume", False)),
                force_quota=bool(getattr(args, "force_quota", False)),
                caller_note="cli control-plane dispatch",
            ), True
        if sc == "compact":
            return opencode_control.compact_agent_session(
                args.target,
                delivery=getattr(args, "delivery", "queue") or "queue",
            ), True
        if sc == "automation":
            return opencode_control.automation_action(
                args.target,
                action=getattr(args, "action", "resume") or "resume",
                dry_run=bool(getattr(args, "dry_run", False)),
            ), True
        if sc == "permissions-matrix":
            return identities.render_fleet_permissions_matrix(), True
        if sc == "cleanup-fossils":
            return opencode_control.cleanup_fossil_onedrive_automations(
                dry_run=not bool(getattr(args, "apply", False))
            ), True
        if sc == "auto-compact":
            return opencode_control.auto_compact_bloated_sessions(
                threshold_tokens=int(getattr(args, "threshold", 220000) or 220000),
                dry_run=not bool(getattr(args, "apply", False)),
            ), True
        if sc == "r18-evals":
            from . import r18_task_bench

            return r18_task_bench.evals_summary(), True
        conn = _conn()
        try:
            if sc == "sync-automations":
                return opencode_control.sync_split_brain_automations(
                    conn, dry_run=not bool(getattr(args, "apply", False))
                ), True
            if sc == "upgrade-fleet":
                return opencode_control.upgrade_entire_17_agent_fleet(
                    conn,
                    dry_run=not bool(getattr(args, "apply", False)),
                    include_automations=not bool(getattr(args, "no_automations", False)),
                    activate=not bool(getattr(args, "no_activate", False)),
                ), True
            if sc == "upgrade-fleet-20":
                return opencode_control.upgrade_entire_20_agent_fleet(
                    conn,
                    dry_run=not bool(getattr(args, "apply", False)),
                    include_automations=not bool(getattr(args, "no_automations", False)),
                    activate=not bool(getattr(args, "no_activate", False)),
                ), True
            if sc in ("verify-fleet-17", "verify-fleet-20"):
                return opencode_control.verify_all_20_agents_live(
                    conn=conn, include_context=bool(getattr(args, "context", False))
                ), True
            return opencode_control.fleet_control_plane_status(
                conn, include_context=bool(getattr(args, "context", False))
            ), True
        finally:
            conn.close()

    def _h_control_plane(args):
        obj, pretty = _exec_control_plane(args)
        out(obj, pretty=pretty)

    _h_control_plane._exec_fn = _exec_control_plane
    cpp = sub.add_parser("control-plane", help="Round-16 OpenCode Kontrol Duzlemi & Yurutme Kalkani")
    cps = cpp.add_subparsers(dest="cp_cmd")
    cp_st = cps.add_parser("status", help="Kontrol duzlemi saglik, 10 yuzey ve STOP-momentum ozeti")
    cp_st.add_argument("--context", action="store_true")
    cp_au = cps.add_parser("audit", help="APPEND-ONLY control-plane-audit.jsonl ozeti ve son kayitlar")
    cp_au.add_argument("--hours", type=float, default=24.0)
    cp_au.add_argument("--limit", type=int, default=25)
    cps.add_parser("surfaces", help="S1..S10 dogrudan calistirma yuzeyi kalkan denetimi")
    cp_sm = cps.add_parser("stop-momentum", help="0-aracli STOP halucinasyonu ureten oturumlari tespit et")
    cp_sm.add_argument("--context", action="store_true")
    cps.add_parser("verify-guard", help="Mevcut cagiran duzlemin ajan yurutme kalkanini dogrula")
    cp_ob = cps.add_parser("observe", help="OpenCode oturum calismasini salt-okunur dogrula")
    cp_ob.add_argument("target")
    cp_ob.add_argument("--since", default=None)
    cp_ob.add_argument("--no-context", action="store_true")
    cp_dp = cps.add_parser("dispatch", help="Resmi OpenCode API ile oturuma gorev/uyandirma gonder")
    cp_dp.add_argument("target")
    cp_dp.add_argument("text")
    cp_dp.add_argument("--delivery", choices=["steer", "queue"], default="steer")
    cp_dp.add_argument("--no-resume", action="store_true")
    cp_dp.add_argument("--force-quota", action="store_true")
    cp_cm = cps.add_parser("compact", help="Resmi OpenCode API ile oturumu sikistir (/compact)")
    cp_cm.add_argument("target")
    cp_cm.add_argument("--delivery", choices=["queue", "steer"], default="queue")
    cp_at = cps.add_parser("automation", help="Resmi OpenCode API ile otomasyon resume/pause/run")
    cp_at.add_argument("target")
    cp_at.add_argument("--action", choices=["resume", "pause", "run"], default="resume")
    cp_at.add_argument("--dry-run", action="store_true")
    cp_sy = cps.add_parser("sync-automations", help="Split-brain paused otomasyonlari resmi API ile hizala")
    cp_sy.add_argument("--apply", action="store_true")
    cps.add_parser("permissions-matrix", help="R17 17-ajan katman, kod adi ve yetki matrisi")
    cp_cf = cps.add_parser("cleanup-fossils", help="R17 eski OneDrive/TEST fosil otomasyonlarini resmi API ile temizle")
    cp_cf.add_argument("--apply", action="store_true")
    cp_uf = cps.add_parser("upgrade-fleet", help="R17 17-ajan filosu yeniden isimlendirme, yetki artisi, 3 yeni uzman ve 16 otomasyon senkronu")
    cp_uf.add_argument("--apply", action="store_true")
    cp_uf.add_argument("--no-automations", action="store_true")
    cp_uf.add_argument("--no-activate", action="store_true")
    cp_vf = cps.add_parser("verify-fleet-17", help="R17/R18 tum ajanlarin OpenCode oturumu, ismi, PIN ve otomasyonunu salt-okunur dogrula")
    cp_vf.add_argument("--context", action="store_true")
    cp_vf20 = cps.add_parser("verify-fleet-20", help="R18 20-ajan filosu ve Code-Mode otomasyonlarini salt-okunur dogrula")
    cp_vf20.add_argument("--context", action="store_true")
    cp_uf20 = cps.add_parser("upgrade-fleet-20", help="R18 20-ajan filosu + Native Code-Mode (0-token) hibrit senkronu")
    cp_uf20.add_argument("--apply", action="store_true")
    cp_uf20.add_argument("--no-automations", action="store_true")
    cp_uf20.add_argument("--no-activate", action="store_true")
    cp_ac = cps.add_parser("auto-compact", help="R18 >220K sismis oturumlari resmi /compact ile otomatik daralt")
    cp_ac.add_argument("--threshold", type=int, default=220000)
    cp_ac.add_argument("--apply", action="store_true")
    cps.add_parser("r18-evals", help="R18 20-ajan gercek/zor gorev canli karnesi")
    cpp.set_defaults(fn=_h_control_plane)

    def _exec_machines(args):
        from . import fleet_machines

        mc = getattr(args, "mach_cmd", None) or "list"
        if mc == "probe":
            return fleet_machines.probe_all_machines(), True
        if mc == "add":
            return fleet_machines.register_opencode_machine(
                args.name,
                url=getattr(args, "url", None) or None,
                replace=bool(getattr(args, "replace", False)),
                dry_run=bool(getattr(args, "dry_run", False)),
            ), True
        return fleet_machines.machines_inventory(), True

    def _h_machines(args):
        obj, pretty = _exec_machines(args)
        out(obj, pretty=pretty)

    _h_machines._exec_fn = _exec_machines
    mp = sub.add_parser("machines", help="R17/R18 Filo makineleri & OpenCode uzak makine yonetimi")
    ms = mp.add_subparsers(dest="mach_cmd")
    ms.add_parser("list", help="Tum filo makineleri (Tailscale + OpenCode + ajan-agentd)")
    ms.add_parser("probe", help="R18 canli cok-makineli saglik ve yuk-devri sondaji")
    ma = ms.add_parser("add", help="Resmi opencode machine add ile yeni uzak makine ekle")
    ma.add_argument("name")
    ma.add_argument("--url", default=None)
    ma.add_argument("--replace", action="store_true")
    ma.add_argument("--dry-run", action="store_true")
    mp.set_defaults(fn=_h_machines)

    def _exec_fast_win(args):
        from . import fast_win32

        act = getattr(args, "fw_cmd", None) or "status"
        if act == "chrome-wa-audit":
            return fast_win32.chrome_wa_attachment_audit(), True
        if act == "ergonomics":
            return fast_win32.audit_ergonomics(), True
        if act == "snap":
            return fast_win32.snap_window(getattr(args, "app", "opencode"), preset=getattr(args, "preset", "oc-left-56")), True
        if act == "save-ws":
            return fast_win32.save_workspace_layout(name=getattr(args, "profile", "default")), True
        if act == "restore-ws":
            return fast_win32.restore_workspace_layout(name=getattr(args, "profile", "default")), True
        if act == "scroll-smooth":
            return fast_win32.scroll_smooth(
                getattr(args, "app", "opencode"),
                direction=getattr(args, "direction", "down") or "down",
                ticks=int(getattr(args, "ticks", 5) or 5),
                background=bool(getattr(args, "background", False)),
            ), True
        if act == "printwindow":
            r_pw = fast_win32.capture_window_printwindow(
                app=getattr(args, "app", "opencode"),
                out_path=getattr(args, "out", None) or str(config.ROOT / "logs" / "pw-shot.jpg"),
                fmt=getattr(args, "fmt", "jpg"),
                quality=int(getattr(args, "quality", 82) or 82),
            )
            r_pw.pop("jpeg_bytes", None)
            return r_pw, True
        if act == "layout":
            return fast_win32.apply_ergonomic_layout(
                profile=getattr(args, "profile", "dual-chrome-ergonomic"),
                hide_opencode=bool(getattr(args, "hide_opencode", False)),
                hide_antigravity=bool(getattr(args, "hide_antigravity", False)),
            ), True
        if act == "shot":
            return fast_win32.capture_screen_fast(
                out_path=getattr(args, "out", None) or str(config.ROOT / "logs" / "fast-shot.webp"),
                fmt=getattr(args, "fmt", "auto"),
                window_app=getattr(args, "app", None) or None,
                quality=int(getattr(args, "quality", 85) or 85),
            ), True
        return fast_win32.window_control(
            app=getattr(args, "app", "") or "",
            action=act,
            x=getattr(args, "x", None),
            y=getattr(args, "y", None),
            width=getattr(args, "width", None),
            height=getattr(args, "height", None),
            direction=getattr(args, "direction", "down") or "down",
            step=int(getattr(args, "step", 120) or 120),
            delta_pct=int(getattr(args, "delta_pct", 0) or 0),
            ticks=int(getattr(args, "ticks", 5) or 5),
        ), True

    def _h_fast_win(args):
        obj, pretty = _exec_fast_win(args)
        out(obj, pretty=pretty)

    _h_fast_win._exec_fn = _exec_fast_win
    fwp = sub.add_parser("fast-win", help="R19/R20 Pure-ctypes Win32 hizli pencere kontrolu, 4-yonlu kaydirma & BitBlt/PrintWindow (<10ms)")
    fwp.add_argument("fw_cmd", nargs="?", default="status", choices=["status", "list", "focus", "move", "resize", "slide", "scale", "maximize", "minimize", "restore", "hide", "show", "scroll", "scroll-smooth", "snap", "save-ws", "restore-ws", "ergonomics", "printwindow", "layout", "shot", "chrome-wa-audit"])
    fwp.add_argument("--app", default="opencode")
    fwp.add_argument("--preset", default="oc-left-56")
    fwp.add_argument("--background", action="store_true")
    fwp.add_argument("--x", type=int, default=None)
    fwp.add_argument("--y", type=int, default=None)
    fwp.add_argument("--width", type=int, default=None)
    fwp.add_argument("--height", type=int, default=None)
    fwp.add_argument("--direction", default="down", choices=["left", "right", "up", "down"])
    fwp.add_argument("--step", type=int, default=120)
    fwp.add_argument("--delta-pct", type=int, default=0)
    fwp.add_argument("--ticks", type=int, default=5)
    fwp.add_argument("--profile", default="dual-chrome-ergonomic")
    fwp.add_argument("--hide-opencode", action="store_true")
    fwp.add_argument("--hide-antigravity", action="store_true")
    fwp.add_argument("--out", default=None)
    fwp.add_argument("--fmt", default="auto", choices=["auto", "png", "webp", "jpg"])
    fwp.add_argument("--quality", type=int, default=85)
    fwp.set_defaults(fn=_h_fast_win)

    def _exec_search_accel(args):
        from . import search_accelerator

        sc = getattr(args, "sa_cmd", None) or "status"
        if sc == "urls":
            return {"ok": True, "query": args.query, "urls": search_accelerator.build_multi_engine_urls(args.query, lang=getattr(args, "lang", "tr"))}, True
        if sc == "engines":
            return search_accelerator.pick_best_engines(limit=int(getattr(args, "limit", 4) or 4)), True
        if sc == "cache-get":
            return search_accelerator.cache_get(args.query, engine=getattr(args, "engine", "any"), topic=getattr(args, "topic", "hac-umre")), True
        if sc == "extract":
            conn = _conn()
            try:
                return search_accelerator.extract_and_filter_invites(conn, args.text or ""), True
            finally:
                conn.close()
        return search_accelerator.accelerator_status(), True

    def _h_search_accel(args):
        obj, pretty = _exec_search_accel(args)
        out(obj, pretty=pretty)

    _h_search_accel._exec_fn = _exec_search_accel
    sap = sub.add_parser("search-accel", help="R19 Cok-motorlu web arama hizlandiricisi (L1/L2 onbellek, 429 kalkani, invite on-eleme)")
    sas = sap.add_subparsers(dest="sa_cmd")
    sas.add_parser("status", help="Onbellek ve motor saglik durumu")
    sae = sas.add_parser("engines", help="429/captcha olmayan en saglikli motorlari sec")
    sae.add_argument("--limit", type=int, default=4)
    sau = sas.add_parser("urls", help="Sorgu icin cok-motorlu Chrome arama URL seti uret")
    sau.add_argument("query")
    sau.add_argument("--lang", default="tr")
    sag = sas.add_parser("cache-get", help="Kanonik L1/L2 arama onbelleginden sorgula")
    sag.add_argument("query")
    sag.add_argument("--engine", default="any")
    sag.add_argument("--topic", default="hac-umre")
    sax = sas.add_parser("extract", help="Metinden davet kodu cikar ve SQLite bilinenleri ele")
    sax.add_argument("text")
    sap.set_defaults(fn=_h_search_accel)

    def _exec_r19_bench(args):
        from . import r19_4x_benchmark

        bc = getattr(args, "b_cmd", None) or "show"
        if bc == "show":
            return r19_4x_benchmark.load_benchmarks(), True
        if bc == "realwork":
            return r19_4x_benchmark.load_20agent_realwork(), True
        conn = _conn()
        try:
            if bc == "live":
                return r19_4x_benchmark.live_4x_cockpit(conn), True
            return r19_4x_benchmark.run_4x_benchmarks(conn, run_ps_uia=bool(getattr(args, "uia", False))), True
        finally:
            conn.close()

    def _h_r19_bench(args):
        obj, pretty = _exec_r19_bench(args)
        out(obj, pretty=pretty)

    _h_r19_bench._exec_fn = _exec_r19_bench
    rbp = sub.add_parser("r19-bench", help="R19 4x gercek olcum motoru, /api/live/4x kokpiti ve 20-ajan gercek is teyidi")
    rbs = rbp.add_subparsers(dest="b_cmd")
    rbr = rbs.add_parser("run", help="Gercek Once->Sonra->Carpan 4x olcumlerini calistir ve kaydet")
    rbr.add_argument("--uia", action="store_true")
    rbs.add_parser("show", help="Kayitli 4x olcum tablosunu goster")
    rbs.add_parser("live", help="Birlesik <30ms canli 4x kokpit ozeti")
    rbs.add_parser("realwork", help="20 ajan gercek calisma teyit karnesi")
    rbp.set_defaults(fn=_h_r19_bench)

    def _exec_fast_uia(args):
        from . import fast_uia

        uc = getattr(args, "u_cmd", None) or "verify"
        if uc == "inspect":
            return fast_uia.inspect_opencode_surfaces(max_nodes=int(getattr(args, "limit", 80) or 80)), True
        if uc == "open":
            return fast_uia.open_surface_fast(getattr(args, "query", "")), True
        if uc == "select":
            return fast_uia.select_session_fast(getattr(args, "query", "")), True
        if uc == "send":
            return fast_uia.send_prompt_fast(getattr(args, "text", ""), session_query=getattr(args, "session", None)), True
        return fast_uia.verify_opencode_fast(include_header=True), True

    def _h_fast_uia(args):
        obj, pretty = _exec_fast_uia(args)
        out(obj, pretty=pretty)

    _h_fast_uia._exec_fn = _exec_fast_uia
    uip = sub.add_parser("fast-uia", help="R20 In-process Python IUIAutomation (comtypes) OpenCode surucusu (~20-55 ms!)")
    uis = uip.add_subparsers(dest="u_cmd")
    uis.add_parser("verify", help="OpenCode prompt/submit/agent/model UIA dogrulama")
    uii = uis.add_parser("inspect", help="OpenCode aktif UIA yuzey haritasi")
    uii.add_argument("--limit", type=int, default=80)
    uio = uis.add_parser("open", help="OpenCode sol panel yuzeyini (Otomasyonlar/Oturum ara) ac")
    uio.add_argument("query")
    uisl = uis.add_parser("select", help="OpenCode oturumunu sec ve dogrula")
    uisl.add_argument("query")
    uisn = uis.add_parser("send", help="OpenCode oturumuna sifir-kayip pano+UIA istem gonder")
    uisn.add_argument("text")
    uisn.add_argument("--session", default=None)
    uip.set_defaults(fn=_h_fast_uia)

    def _exec_r20_bench(args):
        from . import r20_4x_suite

        bc = getattr(args, "b20_cmd", None) or "show"
        if bc == "show":
            return r20_4x_suite.load_r20_benchmarks(), True
        if bc == "realwork":
            return r20_4x_suite.load_r20_agent_realwork(), True
        conn = _conn()
        try:
            return r20_4x_suite.run_r20_benchmarks(conn), True
        finally:
            conn.close()

    def _h_r20_bench(args):
        obj, pretty = _exec_r20_bench(args)
        out(obj, pretty=pretty)

    _h_r20_bench._exec_fn = _exec_r20_bench
    r20p = sub.add_parser("r20-bench", help="R20 (v2.31.0) R19 yeni bazlarindan 4x olcum motoru ve 20-ajan gercek is karnesi")
    r20s = r20p.add_subparsers(dest="b20_cmd")
    r20s.add_parser("run", help="R20 gercek 4x olcumlerini calistir ve kaydet")
    r20s.add_parser("show", help="Kayitli R20 4x tablosunu goster")
    r20s.add_parser("realwork", help="R20 20-ajan gercek uretim teyit karnesi")
    r20p.set_defaults(fn=_h_r20_bench)

    def _exec_live_ops(args):
        from . import comptia, live_telemetry, priority

        lc = getattr(args, "lo_cmd", None) or "telemetry"
        if lc == "telemetry":
            return live_telemetry.telemetry_snapshot(), True
        if lc == "visual":
            return live_telemetry.live_visual_watch(window_app=getattr(args, "app", None) or None), True
        if lc == "channels-matrix":
            return comptia.channels_health_matrix(), True
        conn = _conn()
        try:
            if lc == "diagnose":
                return live_telemetry.diagnose_live_bottlenecks(conn), True
            if lc == "app-panel":
                return live_telemetry.opencode_app_control_panel(conn, include_uia=bool(getattr(args, "uia", False))), True
            if lc == "group-inv":
                return priority.group_inventory_fast(conn), True
            if lc == "join-eta":
                return priority.join_eta_forecast(conn), True
            if lc == "fuzzy-search":
                return priority.fuzzy_group_search(conn, getattr(args, "query", "")), True
            return live_telemetry.telemetry_snapshot(), True
        finally:
            conn.close()

    def _h_live_ops(args):
        obj, pretty = _exec_live_ops(args)
        out(obj, pretty=pretty)

    _h_live_ops._exec_fn = _exec_live_ops
    lop = sub.add_parser("live-ops", help="R20 Canli izleme M1..M6 (p50/p95/p99, oto-tani, gorsel-izleme, uygulama kokpiti)")
    los = lop.add_subparsers(dest="lo_cmd")
    los.add_parser("telemetry", help="M1: p50/p95/p99 gecikme ve Z-skoru anomalileri")
    los.add_parser("diagnose", help="M5: Otomatik kok-neden tani ve aksiyon listesi")
    lov = los.add_parser("visual", help="M2: Zero-copy gorsel degisim izleyici")
    lov.add_argument("--app", default=None)
    loa = los.add_parser("app-panel", help="M6: Birlesik OpenCode uygulama kontrol kokpiti")
    loa.add_argument("--uia", action="store_true")
    los.add_parser("channels-matrix", help="8-kanal SLA ve oncelik matrisi")
    los.add_parser("group-inv", help="1,928 kayit hizli durum/dil/konu ozeti")
    los.add_parser("join-eta", help="300sn/100-cap TR kuyruk tuketim tahmini")
    lof = los.add_parser("fuzzy-search", help="Turkce karakter duyarsiz hizli grup aramasi")
    lof.add_argument("query")
    lop.set_defaults(fn=_h_live_ops)

    # Round-22 F1/F3/F4/F12/F13/F14: tr-discovery ve funnel komutlari
    def _exec_tr_discovery(args):
        from . import tr_discovery

        tc = getattr(args, "trd_cmd", None) or "queries"
        conn = _conn()
        try:
            if tc == "browse-plan":
                return tr_discovery.build_browse_engine_plan(conn, limit=int(getattr(args, "limit", 8) or 8)), True
            if tc == "run":
                arms = tuple(x.strip() for x in str(getattr(args, "arms", "directories,tme_web,serp_html") or "").split(",") if x.strip())
                return (
                    tr_discovery.run_tr_discovery_wave(
                        conn,
                        arms=arms,
                        max_dir_urls=int(getattr(args, "max_dirs", 10) or 10),
                        max_tme_urls=int(getattr(args, "max_tme", 6) or 6),
                        max_serp_queries=int(getattr(args, "max_serp", 6) or 6),
                        follow_result_pages=int(getattr(args, "follow", 4) or 4),
                        write_outbox=bool(getattr(args, "write_outbox", False)),
                    ),
                    True,
                )
            return (
                tr_discovery.build_tr_discovery_queries(
                    conn,
                    limit=int(getattr(args, "limit", 18) or 18),
                    apply_guard=bool(getattr(args, "guard", False)),
                ),
                True,
            )
        finally:
            conn.close()

    def _h_tr_discovery(args):
        obj, pretty = _exec_tr_discovery(args)
        out(obj, pretty=pretty)

    _h_tr_discovery._exec_fn = _exec_tr_discovery
    trdp = sub.add_parser("tr-discovery", help="R22 F3/F4/F13 Cok-kollu TR Islami/Umre/Hac kesif motoru (queries/browse-plan/run)")
    trds = trdp.add_subparsers(dest="trd_cmd")
    trdq = trds.add_parser("queries", help="81-il + diaspora + Islami/Umre/Hac taze sorgularini uret")
    trdq.add_argument("--limit", type=int, default=18)
    trdq.add_argument("--guard", action="store_true")
    trdb = trds.add_parser("browse-plan", help="Chrome browse (non-WA) 429'suz motor+sosyal arama tarifi")
    trdb.add_argument("--limit", type=int, default=8)
    trdr = trds.add_parser("run", help="Deterministik 0-token dizin/t.me/SERP kesif dalgasi (write-outbox yalniz OpenCode!)")
    trdr.add_argument("--arms", default="directories,tme_web,serp_html")
    trdr.add_argument("--max-dirs", type=int, default=10)
    trdr.add_argument("--max-tme", type=int, default=6)
    trdr.add_argument("--max-serp", type=int, default=6)
    trdr.add_argument("--follow", type=int, default=4)
    trdr.add_argument("--write-outbox", action="store_true")
    trdp.set_defaults(fn=_h_tr_discovery)

    def _exec_funnel(args):
        from . import browse_health, efficiency, priority

        conn = _conn()
        try:
            if getattr(args, "refresh_tr", False):
                return priority.refresh_tr_eligible_pool(conn, limit=int(getattr(args, "limit", 30) or 30)), True
            if getattr(args, "lang_edges", False):
                return priority.diagnose_tr_lang_edges(conn), True
            if getattr(args, "unified_wa", False):
                return browse_health.unified_chrome_wa_health(run_cli_status=bool(getattr(args, "cli_status", False))), True
            return efficiency.live_funnel_snapshot(conn), True
        finally:
            conn.close()

    def _h_funnel(args):
        obj, pretty = _exec_funnel(args)
        out(obj, pretty=pretty)

    _h_funnel._exec_fn = _exec_funnel
    fnp = sub.add_parser("funnel", help="R22 F1/F9/F12/F14 Canli Katilim & Arastirma Hunisi kokpiti")
    fnp.add_argument("--refresh-tr", action="store_true")
    fnp.add_argument("--lang-edges", action="store_true")
    fnp.add_argument("--unified-wa", action="store_true")
    fnp.add_argument("--cli-status", action="store_true")
    fnp.add_argument("--limit", type=int, default=30)
    fnp.set_defaults(fn=_h_funnel)

    sub.add_parser("selftest", help="Ic tutarlilik testleri").set_defaults(
        fn=h_selftest
    )
    wb = sub.add_parser(
        "web", help="Yerel web panelini baslat (varsayilan 127.0.0.1:8765)"
    )
    wb.add_argument("--host", default=None)
    wb.add_argument("--port", type=int, default=None)
    wb.set_defaults(fn=h_web)
    return p


def execute_fast(argv):
    """Thread-safe hizli JSON CLI calistirici (POST /api/cli icin).
    Dondurur: (handled: bool, payload: Any, pretty: bool).
    Desteklenmeyen veya hatali argumanlarda (False, None, True) dondurur -> wa.ps1 Python'a duser.
    """
    if not isinstance(argv, list) or not argv:
        return False, None, True
    if any(a in ("-h", "--help") for a in argv):
        return False, None, True
    if str(argv[0]) not in FAST_COMMANDS:
        return False, None, True
    parser = build_parser()
    try:
        args = parser.parse_args([str(a) for a in argv])
    except SystemExit:
        return False, None, True
    fn = getattr(args, "fn", None)
    exec_fn = getattr(fn, "_exec_fn", None)
    if exec_fn is None:
        return False, None, True
    obj, pretty = exec_fn(args)
    return True, obj, pretty


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except SystemExit:
        raise
    except Exception as e:
        from . import execution_plane

        if isinstance(e, execution_plane.ExecutionPlaneViolationError):
            out(e.to_dict(), pretty=True)
            sys.exit(e.exit_code)
        print("HATA: " + str(e), file=sys.stderr)
        sys.exit(2)
