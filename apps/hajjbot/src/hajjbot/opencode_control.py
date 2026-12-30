# -*- coding: utf-8 -*-
"""Round-16 OpenCode Kontrol Duzlemi Orkestratoru & Salt-Okunur Dogrulama Motoru (v2.27.0).

Antigravity'nin ajanlari dogrudan calistirmadan YALNIZCA OpenCode uzerinden yonetmesi,
izlemesi ve dogrulamasi icin resmi `opencode-cli.exe api` uzerine kurulu kontrol duzlemi:
- dispatch_session_prompt(): Go kota freni + idempotent retry-once + audit kayitli oturum tetikleme
- compact_agent_session(): Resmi POST /api/session/{id}/compact (STOP-momentum & baglam sisirme kirici)
- automation_action(): Resmi POST /api/experimental/automation/{id}/{resume|pause|run} (opencode.db'ye 0 yazim!)
- sync_split_brain_automations(): DB aktifken OpenCode'da paused kalmis kanonik otomasyonlari hizalar
- detect_stop_momentum_sessions(): STOP dosyasi yokken 0-aracla STOP halucinasyonu ureten oturumlari yakalar
- observe_opencode_execution(): %100 salt-okunur OpenCode calisma kaniti (oturum + context + bus + ledger)
- fleet_control_plane_status(): Tek cagrida tum kontrol duzlemi, yuzey kalkani ve 14-ajan ozeti
"""

import hashlib
import json
import time
from pathlib import Path

from . import (
    agent_bus,
    comptia,
    config,
    db,
    execution_plane,
    identities,
    opencode_client,
    zero_llm,
)

# Go haftalik kota >=%75 iken force_quota olmadan duraklatilacak yuksek-yakitli roller
QUOTA_SENSITIVE_ROLES = frozenset({"ARASTIRMA", "TR-HAC"})
CRITICAL_CONTROL_ROLES = frozenset({"KOORDINATOR", "KOPRU", "SUPERVIZOR", "DENETCI", "KOMUT", "IZLEME"})


def resolve_agent_session(role_or_sid):
    """Rol adindan (orn. KOPRU, JOIN) veya session_id'den kanonik oturum metasini cozer."""
    raw = str(role_or_sid or "").strip()
    if not raw:
        return None
    reg = identities.load_registry()
    agents_map = reg.get("agents") or {}
    if raw.startswith("ses_"):
        for meta in agents_map.values():
            if meta.get("session_id") == raw:
                return dict(meta)
        return {"role": "UNKNOWN", "session_id": raw, "short_id": raw[-6:], "title": raw}
    norm = identities.normalize_role(raw)
    for meta in agents_map.values():
        if str(meta.get("role") or "").upper() == norm:
            return dict(meta)
    # Fallback: config.json -> agent_schedules
    scheds = (config.CONFIG.get("agent_schedules") or {})
    low = raw.lower()
    if low in scheds and scheds[low].get("session"):
        sid = scheds[low]["session"]
        return {"role": norm, "session_id": sid, "short_id": sid[-6:], "title": scheds[low].get("label") or low}
    return None


def resolve_automation(key_or_id):
    """config.json -> agent_schedules anahtarindan veya aut_* ID'sinden otomasyon bilgisini cozer."""
    raw = str(key_or_id or "").strip()
    if not raw:
        return None
    scheds = (config.CONFIG.get("agent_schedules") or {})
    if raw in scheds:
        s = dict(scheds[raw])
        return {"key": raw, "automation_id": s.get("automation_id"), "session": s.get("session"), "label": s.get("label") or raw}
    if raw.startswith("aut_"):
        for k, s in scheds.items():
            if s.get("automation_id") == raw:
                return {"key": k, "automation_id": raw, "session": s.get("session"), "label": s.get("label") or k}
        return {"key": raw, "automation_id": raw, "session": None, "label": raw}
    return None


def _build_idempotent_msg_id(session_id, text, idempotency_key=None):
    basis = idempotency_key or f"{session_id}:{text}:{int(time.time() // 30)}"
    h = hashlib.sha256(str(basis).encode("utf-8", errors="ignore")).hexdigest()[:20]
    return f"msg_r16_{h}"


def dispatch_session_prompt(
    role_or_sid,
    text,
    delivery="steer",
    resume=True,
    idempotency_key=None,
    respect_quota=True,
    force_quota=False,
    retry_once=True,
    caller_note="",
):
    """Resmi OpenCode API (POST /api/session/{id}/prompt) ile OpenCode oturumuna gorev/uyandirma iletir.

    - Ajan isini Antigravity degil, OpenCode yurutur.
    - Go kota freni (weekly_pct >= 75%) + idempotent retry-once + audit.jsonl kaydi zorunludur.
    """
    meta = resolve_agent_session(role_or_sid)
    if not meta or not meta.get("session_id"):
        return {"ok": False, "error": f"Oturum bulunamadi: {role_or_sid}"}
    role = str(meta.get("role") or "UNKNOWN").upper()
    sid = str(meta["session_id"])
    msg_text = str(text or "").strip()
    if not msg_text:
        return {"ok": False, "role": role, "session_id": sid, "error": "prompt metni bos olamaz"}

    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    quota = zero_llm.read_go_quota_brake()
    if respect_quota and (not force_quota) and quota.get("active") and role in QUOTA_SENSITIVE_ROLES:
        execution_plane.record_audit_event(
            event_type="opencode_dispatch_quota_blocked",
            action=f"dispatch:{role}",
            decision="quota_blocked",
            caller_plane=caller["plane"],
            role=role,
            detail={"go_weekly_pct": quota.get("go_weekly_pct"), "threshold": quota.get("threshold_weekly_pct")},
        )
        return {
            "ok": False,
            "blocked": True,
            "reason": "go_quota_brake_active",
            "role": role,
            "session_id": sid,
            "quota": quota,
        }

    mid = _build_idempotent_msg_id(sid, msg_text, idempotency_key=idempotency_key)
    attempts = 0
    res = None
    max_tries = 2 if retry_once else 1
    for attempt in range(1, max_tries + 1):
        attempts = attempt
        res = opencode_client.prompt_session(
            session_id=sid,
            text=msg_text,
            delivery=delivery,
            resume=resume,
            msg_id=mid,
            metadata={
                "source": "hajjbot_opencode_control_r16",
                "caller_plane": caller["plane"],
                "role": role,
                "note": str(caller_note or "")[:120],
            },
        )
        if res.get("ok"):
            break
        if attempt < max_tries:
            time.sleep(0.4)

    ok = bool(res and res.get("ok"))
    execution_plane.record_audit_event(
        event_type="opencode_dispatch",
        action=f"dispatch_prompt:{role}",
        decision="dispatched" if ok else "dispatch_failed",
        caller_plane=caller["plane"],
        role=role,
        detail={
            "session_id": sid,
            "inbox_id": (res or {}).get("inbox_id"),
            "delivery": delivery,
            "attempts": attempts,
            "elapsed_ms": (res or {}).get("elapsed_ms"),
            "error": (res or {}).get("error"),
            "quota_weekly_pct": quota.get("go_weekly_pct"),
        },
    )
    return {
        "ok": ok,
        "role": role,
        "short_id": meta.get("short_id") or sid[-6:],
        "session_id": sid,
        "via": "opencode_http_api",
        "msg_id": mid,
        "inbox_id": (res or {}).get("inbox_id"),
        "delivery": delivery,
        "attempts": attempts,
        "elapsed_ms": (res or {}).get("elapsed_ms"),
        "quota": quota,
        "error": (res or {}).get("error"),
    }


def compact_agent_session(role_or_sid, delivery="queue", retry_once=True):
    """Resmi OpenCode API (POST /api/session/{id}/compact) ile sismis/STOP-momentumlu oturumu sikistirir (R16-B2)."""
    meta = resolve_agent_session(role_or_sid)
    if not meta or not meta.get("session_id"):
        return {"ok": False, "error": f"Oturum bulunamadi: {role_or_sid}"}
    role = str(meta.get("role") or "UNKNOWN").upper()
    sid = str(meta["session_id"])
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    attempts = 0
    res = None
    max_tries = 2 if retry_once else 1
    for attempt in range(1, max_tries + 1):
        attempts = attempt
        res = opencode_client.compact_session(sid, delivery=delivery)
        if res.get("ok"):
            break
        if attempt < max_tries:
            time.sleep(0.4)
    ok = bool(res and res.get("ok"))
    execution_plane.record_audit_event(
        event_type="opencode_compact",
        action=f"compact_session:{role}",
        decision="compacted" if ok else "compact_failed",
        caller_plane=caller["plane"],
        role=role,
        detail={
            "session_id": sid,
            "compaction_id": (res or {}).get("compaction_id"),
            "attempts": attempts,
            "elapsed_ms": (res or {}).get("elapsed_ms"),
            "error": (res or {}).get("error"),
        },
    )
    return {
        "ok": ok,
        "role": role,
        "short_id": meta.get("short_id") or sid[-6:],
        "session_id": sid,
        "via": "opencode_http_api",
        "compaction_id": (res or {}).get("compaction_id"),
        "delivery": delivery,
        "attempts": attempts,
        "elapsed_ms": (res or {}).get("elapsed_ms"),
        "error": (res or {}).get("error"),
    }


def automation_action(key_or_id, action="resume", dry_run=False):
    """Resmi OpenCode API ile otomasyon pause / resume / run (opencode.db'ye SIFIR yazim, R16-B3)."""
    act = str(action or "resume").strip().lower()
    if act not in ("resume", "pause", "run"):
        return {"ok": False, "error": f"Gecersiz otomasyon eylemi: {act} (resume|pause|run)"}
    meta = resolve_automation(key_or_id)
    if not meta or not meta.get("automation_id"):
        return {"ok": False, "error": f"Otomasyon bulunamadi: {key_or_id}"}
    aut_id = meta["automation_id"]
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "key": meta["key"],
            "automation_id": aut_id,
            "action": act,
            "would_call": f"POST /api/experimental/automation/{aut_id}/{act}",
        }
    fn = {
        "resume": opencode_client.automation_resume,
        "pause": opencode_client.automation_pause,
        "run": opencode_client.automation_run,
    }[act]
    res = fn(aut_id)
    ok = bool(res.get("ok"))
    d = res.get("data") if isinstance(res.get("data"), dict) else {}
    execution_plane.record_audit_event(
        event_type="opencode_automation",
        action=f"automation_{act}:{meta['key']}",
        decision="applied" if ok else "failed",
        caller_plane=caller["plane"],
        role=meta["key"].upper(),
        detail={
            "automation_id": aut_id,
            "new_status": d.get("status"),
            "elapsed_ms": res.get("elapsed_ms"),
            "error": res.get("error"),
        },
    )
    return {
        "ok": ok,
        "dry_run": False,
        "key": meta["key"],
        "automation_id": aut_id,
        "action": act,
        "status": d.get("status"),
        "elapsed_ms": res.get("elapsed_ms"),
        "error": res.get("error"),
    }


def sync_split_brain_automations(conn, keys=None, dry_run=True):
    """DB paused=False iken OpenCode'da 'paused' kalmis kanonik otomasyonlari tespit eder ve (dry_run=False ise) resmi API ile unpause eder."""
    is_paused = bool(db.get_state(conn, "paused", False))
    stop_present = (config.ROOT / "STOP-COORDINATOR.txt").exists()
    scheds = (config.CONFIG.get("agent_schedules") or {})
    aut_ids = [s.get("automation_id") for s in scheds.values() if isinstance(s, dict) and s.get("automation_id")]
    insp = opencode_client.inspect_automations(aut_ids, expected_root=config.ROOT)
    items = insp.get("items") or {}
    wanted = set(keys) if keys else None

    paused_targets = []
    for k, s in scheds.items():
        if wanted and k not in wanted:
            continue
        aid = s.get("automation_id")
        aut = items.get(aid) if aid else None
        if aut and aut.get("status") == "paused":
            paused_targets.append({"key": k, "automation_id": aid, "name": aut.get("name"), "session": s.get("session")})

    if is_paused or stop_present:
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "db_paused": is_paused,
            "stop_present": stop_present,
            "split_brain_count": 0,
            "targets": paused_targets,
            "results": [],
            "note": "DB paused veya STOP dosyasi mevcut; otomasyon resume atlandi.",
        }

    results = []
    for t in paused_targets:
        results.append(automation_action(t["automation_id"], action="resume", dry_run=dry_run))
    return {
        "ok": all(r.get("ok") for r in results) if results else True,
        "dry_run": bool(dry_run),
        "db_paused": is_paused,
        "stop_present": stop_present,
        "split_brain_count": len(paused_targets),
        "targets": paused_targets,
        "results": results,
    }


def detect_stop_momentum_sessions(max_steps=6, include_context=False):
    """R16-B4: STOP-COORDINATOR.txt YOKKEN son adimlarinda 0 arac cagirip STOP halucinasyonu ureten oturumlari yakalar."""
    stop_present = (config.ROOT / "STOP-COORDINATOR.txt").exists()
    reg = identities.load_registry()
    agents_map = reg.get("agents") or {}
    rows = []
    hallucinating = []
    ordered_metas = [(slug, meta) for slug, meta in sorted(agents_map.items()) if meta.get("session_id")]
    batch_acts = opencode_client.read_sessions_batch(
        [m["session_id"] for _, m in ordered_metas], max_steps=max_steps
    )
    for _slug, meta in ordered_metas:
        role = str(meta.get("role") or "").upper()
        sid = meta.get("session_id")
        act = batch_acts.get(sid) or opencode_client.read_session_activity(sid, max_steps=max_steps)
        steps = act.get("steps") or []
        texts = [str(s.get("text") or "") for s in steps if s.get("kind") == "text"]
        tool_cnt = sum(1 for s in steps if s.get("kind") == "tool")
        stop_hits = sum(1 for t in texts if "STOP" in t.upper())
        is_hallucinating = bool((not stop_present) and stop_hits >= 2 and tool_cnt == 0)
        ctx = opencode_client.session_context_usage(sid) if include_context else {}
        rec = {
            "role": role,
            "short_id": meta.get("short_id") or sid[-6:],
            "session_id": sid,
            "updated_iso": act.get("updated_iso"),
            "busy": bool(act.get("busy")),
            "stop_msgs": stop_hits,
            "text_msgs": len(texts),
            "recent_tools": tool_cnt,
            "stop_momentum_hallucination": is_hallucinating,
            "measured_tokens": ctx.get("measured_tokens") if include_context else None,
            "limit_tokens": ctx.get("limit_tokens") if include_context else None,
        }
        rows.append(rec)
        if is_hallucinating:
            hallucinating.append(rec)
    return {
        "ok": len(hallucinating) == 0,
        "stop_file_present": stop_present,
        "total_scanned": len(rows),
        "hallucinating_count": len(hallucinating),
        "hallucinating_roles": [x["role"] for x in hallucinating],
        "hallucinating": hallucinating,
        "sessions": rows,
    }


def observe_opencode_execution(role_or_sid, since_iso=None, include_context=True, include_bus=True):
    """%100 salt-okunur OpenCode calisma dogrulamasi (oturum adimlari + API mesaj + context + bus + ledger)."""
    meta = resolve_agent_session(role_or_sid)
    if not meta or not meta.get("session_id"):
        return {"ok": False, "error": f"Oturum bulunamadi: {role_or_sid}"}
    role = str(meta.get("role") or "UNKNOWN").upper()
    sid = str(meta["session_id"])

    act = opencode_client.read_session_activity(sid, max_steps=10)
    steps = act.get("steps") or []
    tool_steps = [s for s in steps if s.get("kind") == "tool"]
    text_steps = [s for s in steps if s.get("kind") == "text"]
    ctx = opencode_client.session_context_usage(sid) if include_context else None

    since_dt = config.parse_iso(since_iso) if since_iso else None
    upd_dt = config.parse_iso(act.get("updated_iso")) if act.get("updated_iso") else None
    updated_after_since = bool(since_dt and upd_dt and upd_dt > since_dt)

    bus_recent = []
    if include_bus:
        tail = agent_bus.tail_messages(limit=30, compact=True)
        for m in tail.get("messages") or []:
            sender = str(m.get("sender_role") or m.get("from") or "").upper()
            if sender == role:
                bus_recent.append(m)
        bus_recent = bus_recent[-5:]

    outbox_audit = comptia.outbox_integrity_audit(window_hours=24)
    return {
        "ok": bool(act.get("ok")),
        "mode": "readonly_opencode_observation",
        "observed_at": config.now_iso(),
        "role": role,
        "short_id": meta.get("short_id") or sid[-6:],
        "session_id": sid,
        "busy": bool(act.get("busy")),
        "updated_iso": act.get("updated_iso"),
        "updated_after_since": updated_after_since if since_iso else None,
        "recent_steps_count": len(steps),
        "recent_tool_calls_count": len(tool_steps),
        "recent_tools": [s.get("text") for s in tool_steps[-5:]],
        "recent_texts": [s.get("text") for s in text_steps[-3:]],
        "context": ctx,
        "recent_bus_messages": bus_recent,
        "outbox_integrity": {
            "ok": outbox_audit.get("ok"),
            "lost": outbox_audit.get("lost_messages_count"),
            "pending_now": outbox_audit.get("pending_now"),
            "acked_24h": outbox_audit.get("acked_24h"),
        },
    }


def fleet_control_plane_status(conn, include_context=False):
    """Tek cagrida kontrol duzlemi sagligi, 10 yuzey kalkan matrisi, STOP-momentum ve OpenCode servis ozeti."""
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    svc = opencode_client.service_status()
    surfaces = execution_plane.audit_direct_execution_surfaces()
    audit_sum = execution_plane.audit_summary(hours=24.0)
    stop_mom = detect_stop_momentum_sessions(max_steps=6, include_context=include_context)
    split_plan = sync_split_brain_automations(conn, dry_run=True)
    quota = zero_llm.read_go_quota_brake()
    return {
        "ok": bool(surfaces.get("ok") and svc.get("ok")),
        "policy_version": execution_plane.POLICY_VERSION,
        "at": config.now_iso(),
        "rule_summary": "Antigravity=Altyapi/Gozlem ONLY; OpenCode=Tek Yurutme Duzlemi (kodla zorunlu)",
        "caller_plane": caller,
        "opencode_service": svc,
        "surfaces": {
            "ok": surfaces["ok"],
            "protected_count": surfaces["protected_count"],
            "total_surfaces": surfaces["total_surfaces"],
            "items": surfaces["surfaces"],
        },
        "stop_momentum": {
            "ok": stop_mom["ok"],
            "stop_file_present": stop_mom["stop_file_present"],
            "hallucinating_count": stop_mom["hallucinating_count"],
            "hallucinating_roles": stop_mom["hallucinating_roles"],
            "hallucinating": stop_mom["hallucinating"],
        },
        "split_brain_automations": {
            "db_paused": split_plan["db_paused"],
            "stop_present": split_plan["stop_present"],
            "paused_count": split_plan["split_brain_count"],
            "targets": [t["key"] for t in split_plan["targets"]],
        },
        "go_quota_brake": quota,
        "audit_24h": audit_sum,
    }


# ---------------------------------------------------------------------------
# Round-17 (v2.28.0): 17-Ajan Filo Genisleme, Yeniden Isimlendirme, Yetki Artisi,
# Fosil Otomasyon Temizligi & Canli Aktivasyon Orkestratoru (RESMI OpenCode API)
# ---------------------------------------------------------------------------

# Silinmesine izin verilen 7 eski/olu OneDrive + TEST fosil otomasyon beyaz-listesi (R17-B2)
FOSSIL_ONEDRIVE_AUTOMATION_IDS = frozenset({
    "aut_27fafe7d9001KC0B2LrQ8l8cH4",  # done TEST
    "aut_29850e3af001b8X9dCCC5TwW9y",  # OneDrive CompTIA eski
    "aut_29850e3b5001WLEx5VfWUz75Dg",  # OneDrive eski
    "aut_29850e3ba001dH6JTNIyCiJ6ir",  # OneDrive eski
    "aut_29850e3d5001RlWbKUgDPoTsOa",  # OneDrive eski
    "aut_29850e3dc001A7jwqJlyhZ3fGp",  # OneDrive eski
    "aut_29850e3ed0017s9f5KXBPXFvPX",  # OneDrive eski
})


def _is_verified_fossil(aut):
    """Yalniz kesinlesmis OneDrive veya done TEST fosil otomasyonlarini hedef alir (aktifleri ASLA silmez)."""
    if not isinstance(aut, dict):
        return False
    aid = str(aut.get("id") or "")
    directory = str(aut.get("directory") or "").lower()
    status = str(aut.get("status") or "").lower()
    name = str(aut.get("name") or "").lower()
    if aid in FOSSIL_ONEDRIVE_AUTOMATION_IDS:
        return True
    if "onedrive" in directory and status in ("paused", "done", "expired"):
        return True
    if status == "done" and "test" in name:
        return True
    return False


def cleanup_fossil_onedrive_automations(dry_run=True):
    """R17-B2: Eski OneDrive & done TEST fosil otomasyonlarini resmi DELETE API ile temizler (once yedek alir)."""
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    listed = opencode_client.list_automations_api()
    if not listed.get("ok"):
        return {"ok": False, "error": listed.get("error") or "otomasyon listesi okunamadi"}
    items = listed.get("items") or []
    fossils = [it for it in items if _is_verified_fossil(it)]
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "total_automations": len(items),
            "fossil_count": len(fossils),
            "fossils": [
                {
                    "id": f.get("id"),
                    "name": f.get("name"),
                    "status": f.get("status"),
                    "directory": f.get("directory"),
                }
                for f in fossils
            ],
        }
    if fossils:
        bak_path = config.ROOT / "data" / "backups" / "opencode-automations-before-fossil-cleanup.json"
        db.write_json_atomic(bak_path, {"captured_at": config.now_iso(), "items": items})
    deleted = []
    errors = []
    for f in fossils:
        aid = f.get("id")
        r = opencode_client.automation_delete(aid)
        if r.get("ok"):
            deleted.append({"id": aid, "name": f.get("name"), "directory": f.get("directory")})
        else:
            errors.append({"id": aid, "error": r.get("error")})
    execution_plane.record_audit_event(
        event_type="opencode_fossil_cleanup",
        action="cleanup_fossil_onedrive_automations",
        decision="applied" if not errors else "partial",
        caller_plane=caller["plane"],
        role="FLEET",
        detail={"deleted_count": len(deleted), "error_count": len(errors), "deleted_ids": [d["id"] for d in deleted]},
    )
    return {
        "ok": len(errors) == 0,
        "dry_run": False,
        "total_before": len(items),
        "deleted_count": len(deleted),
        "deleted": deleted,
        "errors": errors,
    }


def rename_and_upgrade_session(role_or_sid, new_title=None, permissions=None, custom_agent=None, dry_run=False):
    """R17-B4/B7: Resmi PATCH /api/session/{id} + /agent ile oturumu [T3/T2/T1] standartina tasir ve yetkilerini arttirir."""
    meta = resolve_agent_session(role_or_sid)
    if not meta or not meta.get("session_id"):
        return {"ok": False, "error": f"Oturum bulunamadi: {role_or_sid}"}
    sid = str(meta["session_id"])
    role = identities.normalize_role(meta.get("role") or role_or_sid)
    prof = identities.get_fleet_tier_profile(role)
    target_title = new_title or identities.canonical_session_title(
        prof.get("display_base") or meta.get("title") or role, sid
    )
    target_perms = permissions if permissions is not None else prof.get("session_permissions")
    target_agent = custom_agent if custom_agent is not None else prof.get("custom_agent")
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "role": role,
            "session_id": sid,
            "target_title": target_title,
            "permissions_count": len(target_perms or []),
            "target_agent": target_agent,
        }

    upd = opencode_client.session_update(
        sid,
        title=target_title,
        permissions=target_perms if isinstance(target_perms, list) else None,
        metadata={
            "hajjbot_role": role,
            "hajjbot_tier": prof.get("tier") or "T2",
            "hajjbot_codename": prof.get("codename") or role,
            "upgraded_v": "2.28.0",
        },
    )
    agent_res = None
    if upd.get("ok") and target_agent:
        agent_res = opencode_client.session_switch_agent(sid, target_agent)

    if upd.get("ok"):
        identities.register_agent(
            role=role,
            session_id=sid,
            purpose=prof.get("purpose") or meta.get("purpose") or "",
            title=prof.get("display_base") or target_title,
            protected=True,
            sync_markdown=True,
        )

    execution_plane.record_audit_event(
        event_type="opencode_session_upgrade",
        action=f"rename_upgrade:{role}",
        decision="applied" if upd.get("ok") else "failed",
        caller_plane=caller["plane"],
        role=role,
        detail={
            "session_id": sid,
            "title": target_title,
            "permissions_count": len(target_perms or []),
            "custom_agent": target_agent,
            "agent_switched": bool(agent_res and agent_res.get("ok")),
            "error": upd.get("error"),
        },
    )
    return {
        "ok": bool(upd.get("ok")),
        "role": role,
        "session_id": sid,
        "short_id": sid[-6:],
        "title": target_title,
        "permissions_count": len(target_perms or []),
        "custom_agent": target_agent,
        "agent_switched": bool(agent_res and agent_res.get("ok")),
        "agent_switch_error": None if (not agent_res or agent_res.get("ok")) else agent_res.get("error"),
        "error": upd.get("error"),
    }


def create_specialist_agent_session(role, purpose="", custom_agent=None, permissions=None, dry_run=False):
    """R17-B5: Eksik uzman ajani (GUVENLIK/STRATEJI/TARAYICI vb.) resmi POST /api/session ile idempotent olusturur & PIN korur."""
    norm_r = identities.normalize_role(role)
    prof = identities.get_fleet_tier_profile(norm_r)
    existing = resolve_agent_session(norm_r)
    if existing and existing.get("session_id"):
        chk = opencode_client.session_get(existing["session_id"])
        if chk.get("ok"):
            return {
                "ok": True,
                "created": False,
                "already_exists": True,
                "role": norm_r,
                "session_id": existing["session_id"],
                "short_id": existing["session_id"][-6:],
                "title": existing.get("canonical_title") or existing.get("title"),
            }

    base_title = prof.get("display_base") or f"🤖 [T2] {norm_r}"
    target_purpose = purpose or prof.get("purpose") or f"HajjBot {norm_r} uzman ajanı"
    target_agent = custom_agent or prof.get("custom_agent")
    target_perms = permissions if permissions is not None else prof.get("session_permissions")

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "would_create": True,
            "role": norm_r,
            "base_title": base_title,
            "custom_agent": target_agent,
            "permissions_count": len(target_perms or []),
        }

    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    cr = opencode_client.session_create(
        title=base_title,
        directory=str(config.ROOT.parent),  # C:\COMPUTERUSEAGENT
        agent=target_agent,
        permissions=target_perms if isinstance(target_perms, list) else None,
        metadata={
            "hajjbot_role": norm_r,
            "hajjbot_tier": prof.get("tier") or "T2",
            "hajjbot_codename": prof.get("codename") or norm_r,
            "created_by": "round17_v228",
        },
    )
    if not cr.get("ok") or not cr.get("session_id"):
        # Fallback: custom agent henuz yuklu degilse agentsiz olusturup sonra bagla
        if target_agent:
            cr = opencode_client.session_create(
                title=base_title,
                directory=str(config.ROOT.parent),
                permissions=target_perms if isinstance(target_perms, list) else None,
                metadata={"hajjbot_role": norm_r, "created_by": "round17_v228"},
            )
    if not cr.get("ok") or not cr.get("session_id"):
        return {"ok": False, "role": norm_r, "error": cr.get("error") or "session_create basarisiz"}

    sid = str(cr["session_id"])
    final_title = identities.canonical_session_title(base_title, sid)
    opencode_client.session_update(sid, title=final_title)
    if target_agent:
        opencode_client.session_switch_agent(sid, target_agent)

    identities.register_agent(
        role=norm_r,
        session_id=sid,
        purpose=target_purpose,
        title=base_title,
        protected=True,
        sync_markdown=True,
    )
    execution_plane.record_audit_event(
        event_type="opencode_session_create",
        action=f"create_specialist:{norm_r}",
        decision="created",
        caller_plane=caller["plane"],
        role=norm_r,
        detail={"session_id": sid, "title": final_title, "custom_agent": target_agent},
    )
    return {
        "ok": True,
        "created": True,
        "already_exists": False,
        "role": norm_r,
        "session_id": sid,
        "short_id": sid[-6:],
        "title": final_title,
        "custom_agent": target_agent,
    }


def build_r17_automation_catalog(reg_agents=None):
    """Round-17 (v2.28.0): 16 zamanlanmis OpenCode otomasyonunun kanonik katalogu (11 guncellenmis + 5 yeni/eksik)."""
    if reg_agents is None:
        reg_agents = (identities.load_registry(auto_seed=True).get("agents") or {})
    sid_by_role = {}
    for meta in reg_agents.values():
        r = identities.normalize_role(meta.get("role") or "")
        sid_by_role[r] = meta.get("session_id")
    scheds = config.CONFIG.get("agent_schedules") or {}

    def _aid(key):
        return (scheds.get(key) or {}).get("automation_id")

    return [
        {
            "key": "join",
            "role": "JOIN",
            "automation_id": _aid("join"),
            "session": sid_by_role.get("JOIN"),
            "name": "🤝 [T2] KATILIM · TR Akıllı Join (5 dk, staging)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "prompt": (
                "[v2.28 KATILIM] 1) hajjbot_cli(args=['claim','--note','auto']) cagir; claimed:false ise 1 satirla bitir. "
                "2) KALITE KAPISI: TR hac/umre sinyali yoksa release --defer <kod> --defer-seconds 3600 ile birak. "
                "wait_seconds<=45 ise bekle, >45 ise release edip bitir (guard 300s). "
                "3) browser\\join_flow.js dosyasini oku, yalniz MODE='staging' (LINK) calistir; YENI WA SEKMESI ACMA/YENILEME! "
                "4) result.json yaz + hajjbot_cli(args=['apply','result.json']). Hata olursa finally'de release --defer 900 cagir."
            ),
            "note": "R17: 4dk->5dk (=300s guard 0 garanti-skip) + TR-only uclu sinyal + staging-only",
        },
        {
            "key": "research",
            "role": "ARASTIRMA",
            "automation_id": _aid("research"),
            "session": sid_by_role.get("ARASTIRMA"),
            "name": "🧭 [T2] KAŞİF · 17-Paket & Çok-Konulu Araştırma (5 dk)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "prompt": (
                "[v2.28 KASIF] 1) hajjbot_cli(args=['zero-llm','research','--execute']) cagir; skipped:true veya go_quota_brake/sat_cap>=800 ise 1 satirla bitir. "
                "2) Aksi halde en fazla 2 pakette websearch 6 temiz platformda (429 rotasyonu + hajjbot_check_codes on-dedupe) calis. "
                "3) WA sekmesine ASLA dokunma; bitince agent finish cagir."
            ),
            "note": "R17: 5 dk · zero-LLM on-kapi + cok-konulu kesif + 24sa capraz dedupe",
        },
        {
            "key": "tr_research",
            "role": "TR-HAC",
            "automation_id": _aid("tr_research"),
            "session": sid_by_role.get("TR-HAC"),
            "name": "🕌 [T2] HİCAZ · TR Hac-Umre Uzmanı (6 dk, 429-duyarlı)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "prompt": (
                "[v2.28 HICAZ] 1) hajjbot_cli(args=['zero-llm','tr-research','--execute']) cagir; skipped:true ise 1 satirla bitir. "
                "2) Yalniz TR/AZ hac-umre gruplari icin 6 temiz platformda websearch + NFKC on-eleme + hajjbot_check_codes on-dedupe yap; yeni kodlari inbox'a yaz. "
                "3) WA sekmesine dokunma."
            ),
            "note": "R17: 2dk->6dk (-%66.7 429/token baskisi) + NFKC TR on-eleme",
        },
        {
            "key": "validate",
            "role": "VALIDATE",
            "automation_id": _aid("validate"),
            "session": sid_by_role.get("VALIDATE"),
            "name": "🧪 [T1] DOĞRULAMA · Zero-LLM Link Testi (6 dk)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "prompt": (
                "[v2.28 DOGRULAMA] Tek cagri: hajjbot_cli(args=['zero-llm','validate','--execute']) calistir. "
                "Yalniz 1 satirlik ozet (ingested/valid/invalid/429) yaz ve bitir. Tarayiciya dokunma."
            ),
            "note": "R17: 6 dk · %100 zero-LLM outbox ice alma + HTTP og:title dogrulama + pre-HTTP spam eleme",
        },
        {
            "key": "report",
            "role": "RAPOR",
            "automation_id": _aid("report"),
            "session": sid_by_role.get("RAPOR"),
            "name": "📊 [T1] RAPOR · Maskeli Özet & Standup (30 dk)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "prompt": (
                "[v2.28 RAPOR] Tek cagri: hajjbot_cli(args=['zero-llm','report','--execute']) calistir. "
                "Degismediyse 1 satirla bitir; degistiyse maskeli ozet + 17-ajan durumunu kisa yaz. Tarayiciya dokunma."
            ),
            "note": "R17: 30 dk · zero-LLM delta rapor + otomatik maskeleme + 30g arsiv",
        },
        {
            "key": "comptia_bridge",
            "role": "KOPRU",
            "automation_id": _aid("comptia_bridge"),
            "session": sid_by_role.get("KOPRU"),
            "name": "🌉 [T2] KÖPRÜ · Çok-Kanallı WA I/O (2 dk)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "prompt": (
                "[v2.28 KOPRU] 1) hajjbot_cli(args=['zero-llm','bridge']) cagir; pending==0 ise 1 satirla bitir. "
                "2) Bekleyen outbox varsa hajjbot_tab_lease(action='acquire', owner='kopru') + browser\\comptia_bridge_code.js ile 8-kanal adil sirayla gonder. "
                "3) KALICI KURAL: YENI WA SEKMESI ACMA / YENILEME; eksikse observe ile bildirip cik. finally'de lease birak."
            ),
            "note": "R17: 2 dk · 8-kanal adil oncelik + deadletter requeue + 0 yeni WA sekmesi",
        },
        {
            "key": "comptia_chat",
            "role": "KOMUT",
            "automation_id": _aid("comptia_chat"),
            "session": sid_by_role.get("KOMUT"),
            "name": "💬 [T1] KOMUT · Kullanıcı Sohbet & NFKC (2 dk)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "prompt": (
                "[v2.28 KOMUT] Tek cagri: hajjbot_cli(args=['zero-llm','chat','--execute']) calistir. "
                "Yeni kullanici komutu yoksa 1 satirla bitir; varsa NFKC guvenlik duvari + 7-komut yanitini outbox'a kuyrukla. Tarayiciya dokunma."
            ),
            "note": "R17: 2 dk · zero-LLM 7-komut + NFKC guvenlik duvari",
        },
        {
            "key": "auditor",
            "role": "DENETCI",
            "automation_id": _aid("auditor"),
            "session": sid_by_role.get("DENETCI"),
            "name": "🛡️ [T2] DENETÇİ · 7/24 Trend & Oto-Onarım (15 dk)",
            "every": "15 minutes",
            "interval_minutes": 15,
            "prompt": (
                "[v2.28 DENETCI] 1) hajjbot_cli(args=['zero-llm','auditor','--execute']) + hajjbot_watchdog(heal=true, compact=true) calistir. "
                "2) Kritik anomali/STOP-momentum varsa alerts kanalina ve agent_bus KOORDINATOR'a bildir. "
                "3) WA sekmesine ASLA dokunma (can_touch_wa_tab=False)."
            ),
            "note": "R17: 15 dk · trend + watchdog heal + peer compact + restore-drill",
        },
        {
            "key": "wa_scan",
            "role": "WA-TARAMA",
            "automation_id": _aid("wa_scan"),
            "session": sid_by_role.get("WA-TARAMA"),
            "name": "🔎 [T2] TARAYICI-WA · Salt-Okunur Link Avcısı (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "prompt": (
                "[v2.28 TARAYICI-WA] Salt-okunur 6 saatlik top-25 sohbet ici davet linki taramasi: "
                "browser\\wa_scan_readonly_expr.js ile topla, hajjbot_check_codes ile on-dedupe yap ve yeni linkleri inbox'a yaz. "
                "MESAJ GONDERME, GRUBA KATILMA, YENI WA SEKMESI ACMA/YENILEME!"
            ),
            "note": "R17: 6 sa · salt-okunur artimli top-25 WA link taramasi",
        },
        {
            "key": "supervisor",
            "role": "SUPERVIZOR",
            "automation_id": _aid("supervisor"),
            "session": sid_by_role.get("SUPERVIZOR"),
            "name": "💓 [T1] NABIZ · 3dk Canlılık Süpervizörü (3 dk)",
            "every": "3 minutes",
            "interval_minutes": 3,
            "prompt": (
                "[v2.28 NABIZ] Salt-okunur tek cagri: hajjbot_cli(args=['zero-llm','supervisor','--execute']). "
                "Heal/WA-tab YASAK; streak>=2 ise agent_bus ile DENETCI'ye eskale et ve 1 satirla bitir."
            ),
            "note": "R17: 3 dk · <50ms 17-ajan canlilik nabzi + STOP-momentum tespiti",
        },
        {
            "key": "opencode_usage",
            "role": "IZLEME",
            "automation_id": _aid("opencode_usage"),
            "session": sid_by_role.get("IZLEME"),
            "name": "⚡ [T1] KOTA · Token & Go Burn-Rate (20 dk)",
            "every": "20 minutes",
            "interval_minutes": 20,
            "prompt": (
                "[v2.28 KOTA] Tek cagri: hajjbot_cli(args=['zero-llm','usage','--execute']). "
                "Burn-rate/Go kota >=%75 veya >150M/sa sicrama varsa agent_bus + opencode kanalina 1 satir bildir, yoksa 1 satirla bitir."
            ),
            "note": "R17: 20 dk · zero-LLM burn-rate ETA + Go kota freni + top-3 butce koclugu",
        },
        # --- 5 YENI / EKSIK OTOMASYON (R17-B3 & R17-B5) ---
        {
            "key": "liste",
            "role": "LISTE",
            "automation_id": _aid("liste"),
            "session": sid_by_role.get("LISTE"),
            "name": "📋 [T1] ENVANTER · Liste & Drift Sıfır (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "prompt": (
                "[v2.28 ENVANTER] hajjbot_fleet(action='lists_audit') ve hajjbot_fleet(action='data_quality') cagir. "
                "Drift varsa raporla, degismediyse 1 satirla bitir. WA sekmesine dokunma."
            ),
            "note": "R17 YENI: 6 sa · LISTE ajani otomatik envanter & drift denetimi",
        },
        {
            "key": "cleanup",
            "role": "TEMIZLIK",
            "automation_id": _aid("cleanup"),
            "session": sid_by_role.get("TEMIZLIK"),
            "name": "🧹 [T1] HİJYEN · 17-PIN Korumalı Temizlik (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "prompt": (
                "[v2.28 HIJYEN] hajjbot_fleet(action='hygiene_audit') ve hajjbot_fleet(action='child_policy') cagir. "
                "17 korumali PIN oturuma ASLA dokunmadan yalniz esik ustu sahipsiz cocuk oturum/yedek rotasyonunu denetle; 1 satirla bitir."
            ),
            "note": "R17 YENI: 6 sa · TEMIZLIK ajani otomatik 17-PIN korumali hijyen",
        },
        {
            "key": "guvenlik",
            "role": "GUVENLIK",
            "automation_id": _aid("guvenlik"),
            "session": sid_by_role.get("GUVENLIK"),
            "name": "🔐 [T2] KALKAN · Güvenlik & R16 Kontrol Denetimi (30 dk)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "prompt": (
                "[v2.28 KALKAN] hajjbot_fleet(action='control_plane_surfaces') ve hajjbot_fleet(action='control_plane_audit', hours=6) cagir. "
                "S1..S10 acik yuzey, spoof denemesi veya ham davet kodu sizintisi varsa alerts + KOORDINATOR'a bildir; temizse 1 satirla bitir. WA sekmesine dokunma."
            ),
            "note": "R17 YENI UZMAN: 30 dk · R16 kontrol duzlemi + anti-spoof + sizinti + restore-drill",
        },
        {
            "key": "strateji",
            "role": "STRATEJI",
            "automation_id": _aid("strateji"),
            "session": sid_by_role.get("STRATEJI"),
            "name": "🚀 [T2] PUSULA · Çok-Konulu Strateji & Kampanya (2 sa)",
            "every": "2 hours",
            "interval_minutes": 120,
            "prompt": (
                "[v2.28 PUSULA] hajjbot_fleet(action='topics_dashboard') ve hajjbot_fleet(action='research_scorecard') cagir. "
                "En yuksek/en dusuk verimli konulari ve paket karantina onerisini agent_bus ile KOORDINATOR/ARASTIRMA'ya kisa ilet; WA sekmesine dokunma."
            ),
            "note": "R17 YENI UZMAN: 2 sa · cok-konulu ROI, kampanya takvimi & paket karantina",
        },
        {
            "key": "tarayici",
            "role": "TARAYICI",
            "automation_id": _aid("tarayici"),
            "session": sid_by_role.get("TARAYICI"),
            "name": "🖥️ [T2] RADAR · Chrome, Browse & Ekran Mühendisi (10 dk)",
            "every": "10 minutes",
            "interval_minutes": 10,
            "prompt": (
                "[v2.28 RADAR] hajjbot_fleet(action='browse_health') ve hajjbot_fleet(action='layout_watch') cagir. "
                "Relay kopuksa self_heal_browse(apply=true) uygula; WA sekmesi Agents grubundan dusmusse YENI SEKME ACMADAN/YENILEMEDEN "
                "hajjbot_tab_lease(action='observe') + DENETCI/KOORDINATOR'a bildir. Chrome'u asla kucultme!"
            ),
            "note": "R17 YENI UZMAN: 10 dk · Chrome/Browse MV3 + relay tier-1 heal + ekran duzeni",
        },
    ]


def upgrade_and_sync_fleet_automations(conn, dry_run=True, activate=True):
    """R17-B1/B3/B5: Tum 16 filo otomasyonunu resmi OpenCode API ile gunceller/olusturur, config.json'a baglar ve aktive eder."""
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    reg = identities.load_registry(auto_seed=True)
    catalog = build_r17_automation_catalog(reg.get("agents") or {})
    listed = opencode_client.list_automations_api()
    live_by_id = {it.get("id"): it for it in (listed.get("items") or []) if isinstance(it, dict) and it.get("id")}
    # Ayni oturum + ayni anahtar icin mevcut otomasyonu isim/session eslesmesiyle bul (idempotent!)
    live_by_sid = {}
    for it in (listed.get("items") or []):
        sid = it.get("sessionID") or ((it.get("action") or {}).get("to") or {}).get("session")
        if sid and not _is_verified_fossil(it):
            live_by_sid.setdefault(sid, []).append(it)

    is_paused = bool(db.get_state(conn, "paused", False)) if conn is not None else False
    stop_present = (config.ROOT / "STOP-COORDINATOR.txt").exists()
    can_activate = bool(activate and (not is_paused) and (not stop_present))

    actions = []
    cfg_path = config.ROOT / "config.json"
    cfg_data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    scheds = cfg_data.setdefault("agent_schedules", {})
    changed_cfg = False

    for spec in catalog:
        key = spec["key"]
        sid = spec.get("session")
        if not sid:
            if dry_run:
                actions.append(
                    {
                        "key": key,
                        "role": spec["role"],
                        "session": None,
                        "mode": "create_after_session",
                        "ok": True,
                        "name": spec["name"],
                        "every": spec["every"],
                        "would_activate": can_activate,
                    }
                )
            else:
                actions.append({"key": key, "role": spec["role"], "ok": False, "error": "oturum kayitli degil"})
            continue
        aid = spec.get("automation_id")
        if aid not in live_by_id:
            # Ayni session'a bagli mevcut aktif/paused otomasyon varsa onu kullan (duplicate olusturma!)
            cands = live_by_sid.get(sid) or []
            aid = cands[0].get("id") if cands else None

        trigger = {"type": "every", "every": spec["every"], "tz": "Europe/Istanbul"}
        action_obj = {"type": "prompt", "prompt": spec["prompt"], "to": {"session": sid}}

        if dry_run:
            actions.append(
                {
                    "key": key,
                    "role": spec["role"],
                    "session": sid,
                    "mode": "update" if aid else "create",
                    "automation_id": aid,
                    "name": spec["name"],
                    "every": spec["every"],
                    "would_activate": can_activate,
                }
            )
            continue

        if aid and aid in live_by_id:
            res = opencode_client.automation_update(
                aid, name=spec["name"], trigger=trigger, action=action_obj
            )
            mode = "updated"
        else:
            res = opencode_client.automation_create(
                name=spec["name"],
                trigger=trigger,
                action=action_obj,
                session_id=sid,
                directory=str(config.ROOT.parent),
            )
            aid = res.get("automation_id") or aid
            mode = "created"

        act_status = res.get("status")
        resumed = False
        if res.get("ok") and aid and can_activate:
            if act_status != "active":
                rr = opencode_client.automation_resume(aid)
                if rr.get("ok"):
                    resumed = True
                    act_status = (rr.get("data") or {}).get("status") or "active"

        if res.get("ok") and aid:
            scheds[key] = {
                "automation_id": aid,
                "session": sid,
                "label": spec["name"],
                "interval_minutes": spec["interval_minutes"],
                "role": spec["role"].lower(),
                "note": spec["note"],
            }
            changed_cfg = True

        actions.append(
            {
                "key": key,
                "role": spec["role"],
                "session": sid,
                "mode": mode,
                "ok": bool(res.get("ok")),
                "automation_id": aid,
                "status": act_status,
                "resumed": resumed,
                "every": spec["every"],
                "error": res.get("error"),
            }
        )

    if (not dry_run) and changed_cfg:
        db.write_json_atomic(cfg_path, cfg_data)
        config.reload_if_changed()

    if not dry_run:
        execution_plane.record_audit_event(
            event_type="opencode_fleet_automations_sync",
            action="upgrade_and_sync_fleet_automations",
            decision="applied" if all(a.get("ok") for a in actions) else "partial",
            caller_plane=caller["plane"],
            role="FLEET",
            detail={
                "total": len(actions),
                "ok_count": sum(1 for a in actions if a.get("ok")),
                "created": sum(1 for a in actions if a.get("mode") == "created"),
                "updated": sum(1 for a in actions if a.get("mode") == "updated"),
                "resumed": sum(1 for a in actions if a.get("resumed")),
            },
        )

    return {
        "ok": all(a.get("ok", True) for a in actions),
        "dry_run": bool(dry_run),
        "can_activate": can_activate,
        "total": len(actions),
        "ok_count": sum(1 for a in actions if a.get("ok", True)),
        "actions": actions,
    }


def upgrade_entire_17_agent_fleet(conn, dry_run=True, include_automations=True, activate=True):
    """Round-17 tek-komut orkestrasyonu: 3 yeni uzman olustur + 17 oturumu yeniden isimlendir/yetkilendir + 7 fosili sil + 16 otomasyonu senkronize & aktive et."""
    new_specialists = ["GUVENLIK", "STRATEJI", "TARAYICI"]
    created = []
    for role in new_specialists:
        created.append(create_specialist_agent_session(role, dry_run=dry_run))

    renamed = []
    for role in identities.FLEET_17_ROLES:
        if dry_run and not resolve_agent_session(role):
            prof = identities.get_fleet_tier_profile(role)
            renamed.append({"ok": True, "dry_run": True, "role": role, "target_title": prof.get("display_base"), "pending_creation": True})
            continue
        renamed.append(rename_and_upgrade_session(role, dry_run=dry_run))

    fossils = cleanup_fossil_onedrive_automations(dry_run=dry_run)
    autos = (
        upgrade_and_sync_fleet_automations(conn, dry_run=dry_run, activate=activate)
        if include_automations
        else {"ok": True, "skipped": True}
    )
    sync_map = identities.sync_registry_and_map() if not dry_run else {"dry_run": True}
    return {
        "ok": bool(
            all(c.get("ok") for c in created)
            and all(r.get("ok") for r in renamed)
            and fossils.get("ok")
            and autos.get("ok")
        ),
        "dry_run": bool(dry_run),
        "specialists": created,
        "sessions_upgraded": renamed,
        "fossil_cleanup": fossils,
        "automations": autos,
        "registry_sync": sync_map,
    }


def verify_all_20_agents_live(conn=None, include_context=False):
    """Round-18 (v2.29.0): Tum 20 ajanin OpenCode oturumu, [T3/T2/T1-CODE] ismi, PIN korumasi, Code-Mode otomasyonu ve canli sagligini salt-okunur dogrular."""
    matrix = identities.render_fleet_permissions_matrix()
    listed_aut = opencode_client.list_automations_api()
    aut_by_id = {a.get("id"): a for a in (listed_aut.get("items") or []) if isinstance(a, dict) and a.get("id")}
    fossils_remaining = sum(1 for a in (listed_aut.get("items") or []) if _is_verified_fossil(a))
    scheds = config.CONFIG.get("agent_schedules") or {}

    rows = []
    sids_all = [a.get("session_id") for a in matrix["agents"] if a.get("session_id")]
    batch_acts = opencode_client.read_sessions_batch(sids_all, max_steps=6) if sids_all else {}
    for a in matrix["agents"]:
        role = a["role"]
        sid = a.get("session_id")
        act = (batch_acts.get(sid) or opencode_client.read_session_activity(sid, max_steps=6)) if sid else {"ok": False}
        live_title = act.get("title") or ""
        skey = a.get("schedule_key")
        aid = (scheds.get(skey) or {}).get("automation_id") if skey else None
        aut = aut_by_id.get(aid) if aid else None
        ctx = opencode_client.session_context_usage(sid) if (include_context and sid) else None
        title_standardized = bool(live_title and f"[{a['tier']}" in live_title and sid and live_title.endswith("#" + sid[-6:]))
        act_type = ((aut.get("action") or {}).get("type")) if aut else None
        rows.append(
            {
                "role": role,
                "tier": a["tier"],
                "code_mode": bool(a.get("code_mode", False)),
                "codename": a["codename"],
                "session_id": sid,
                "short_id": a.get("short_id"),
                "protected": a["protected"],
                "session_live": bool(act.get("ok")),
                "live_title": live_title,
                "title_standardized": title_standardized,
                "updated_iso": act.get("updated_iso"),
                "busy": bool(act.get("busy")),
                "schedule_key": skey,
                "automation_id": aid,
                "automation_status": aut.get("status") if aut else ("on_demand" if not skey else "missing"),
                "automation_every": ((aut.get("trigger") or {}).get("every")) if aut else None,
                "automation_action_type": act_type,
                "custom_agent": a.get("custom_agent"),
                "capabilities_count": len(a.get("boosted_capabilities") or []),
                "context_tokens": (ctx or {}).get("measured_tokens") if ctx else None,
            }
        )

    live_count = sum(1 for r in rows if r["session_live"])
    std_count = sum(1 for r in rows if r["title_standardized"])
    active_auto_count = sum(1 for r in rows if r["automation_status"] == "active")
    code_mode_live = sum(1 for r in rows if r["automation_action_type"] == "code")
    return {
        "ok": bool(live_count == len(rows) and fossils_remaining == 0),
        "at": config.now_iso(),
        "fleet_size": len(rows),
        "sessions_live": live_count,
        "titles_standardized": std_count,
        "protected_pins": sum(1 for r in rows if r["protected"]),
        "active_automations": active_auto_count,
        "code_mode_automations": code_mode_live,
        "scheduled_roles": sum(1 for r in rows if r["schedule_key"]),
        "fossils_remaining": fossils_remaining,
        "agents": rows,
    }


def verify_all_17_agents_live(conn=None, include_context=False):
    """Geriye uyumlu sarmalayici -> verify_all_20_agents_live."""
    return verify_all_20_agents_live(conn=conn, include_context=include_context)


# ---------------------------------------------------------------------------
# Round-18 (v2.29.0): Auto-Compact Devre Kesicisi, OpenCode Native Code-Mode
# ([T1-CODE] 0-Token) 19-Otomasyon Katalogu ve 20-Ajan Filo Orkestrasyonu
# ---------------------------------------------------------------------------


def auto_compact_bloated_sessions(threshold_tokens=220_000, exclude_roles=None, dry_run=True):
    """R18-B1 devre kesici: Baglami esigi asan (>220K) tum aktif ajan oturumlarini resmi /compact ile otomatik daraltir."""
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    excl = {identities.normalize_role(r) for r in (exclude_roles or [])}
    reg = identities.load_registry(auto_seed=True)
    scanned = []
    bloated = []
    compacted = []
    for meta in (reg.get("agents") or {}).values():
        role = identities.normalize_role(meta.get("role") or "")
        sid = meta.get("session_id")
        if not sid or role in excl:
            continue
        ctx = opencode_client.session_context_usage(sid)
        tok = int(ctx.get("measured_tokens") or 0)
        rec = {"role": role, "session_id": sid, "short_id": sid[-6:], "measured_tokens": tok, "threshold": int(threshold_tokens)}
        scanned.append(rec)
        if tok >= int(threshold_tokens):
            bloated.append(rec)
            if not dry_run:
                cr = compact_agent_session(sid, delivery="queue")
                compacted.append(
                    {
                        "role": role,
                        "session_id": sid,
                        "before_tokens": tok,
                        "ok": bool(cr.get("ok")),
                        "compaction_id": cr.get("compaction_id"),
                        "error": cr.get("error"),
                    }
                )
    if not dry_run and compacted:
        execution_plane.record_audit_event(
            event_type="opencode_auto_compact",
            action="auto_compact_bloated_sessions",
            decision="applied" if all(c["ok"] for c in compacted) else "partial",
            caller_plane=caller["plane"],
            role="PERFORMANS",
            detail={"threshold": int(threshold_tokens), "compacted_count": len(compacted), "roles": [c["role"] for c in compacted]},
        )
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "threshold_tokens": int(threshold_tokens),
        "scanned_count": len(scanned),
        "bloated_count": len(bloated),
        "bloated": bloated,
        "compacted_count": len(compacted),
        "compacted": compacted,
    }


def _code_zero_llm_runner(role_cli_arg, wake_prompt_prefix=None):
    """OpenCode v2.6.6 Native Code Mode JS ureticisi: 0 model tokeni ile zero-llm calistirir; yalniz needs_llm==true ise oturumu uyandirir."""
    if wake_prompt_prefix:
        return (
            f"const raw = await tools.hajjbot.hajjbot_cli({{ args: ['zero-llm', '{role_cli_arg}', '--execute'] }}); "
            "const txt = typeof raw === 'string' ? raw : JSON.stringify(raw); "
            "let d = {}; try { d = JSON.parse(txt); } catch {} "
            "const st = { at: new Date().toISOString(), ok: true, needs_llm: !!d.needs_llm, action: d.action || 'done', bytes: txt.length }; "
            f"if (d.needs_llm) {{ return {{ state: st, send: {{ prompt: '{wake_prompt_prefix} ' + txt.slice(0, 700) }} }}; }} "
            "return { state: st };"
        )
    return (
        f"const raw = await tools.hajjbot.hajjbot_cli({{ args: ['zero-llm', '{role_cli_arg}', '--execute'] }}); "
        "const txt = typeof raw === 'string' ? raw : JSON.stringify(raw); "
        "let d = {}; try { d = JSON.parse(txt); } catch {} "
        "return { state: { at: new Date().toISOString(), ok: true, action: d.action || 'done', skipped: !!d.skipped, bytes: txt.length } };"
    )


def build_r18_automation_catalog(reg_agents=None):
    """Round-18 (v2.29.0): 19-otomasyonluk hibrit katalog (13 Native Code-Mode 0-token + 6 akilli LLM Prompt)."""
    if reg_agents is None:
        reg_agents = (identities.load_registry(auto_seed=True).get("agents") or {})
    sid_by_role = {}
    for meta in reg_agents.values():
        r = identities.normalize_role(meta.get("role") or "")
        sid_by_role[r] = meta.get("session_id")
    scheds = config.CONFIG.get("agent_schedules") or {}

    def _aid(key):
        return (scheds.get(key) or {}).get("automation_id")

    return [
        # --- 1) INTERAKTIF / ANALITIK UZMANLAR + CODE-GATE BROWSER AJANLARI ---
        {
            "key": "join",
            "role": "JOIN",
            "automation_id": _aid("join"),
            "session": sid_by_role.get("JOIN"),
            "name": "🤝 [T2] KATILIM · TR Akıllı Join (5 dk, Code-Gate)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "action_type": "code",
            "code": (
                "const z = await tools.hajjbot.hajjbot_cli({ args: ['zero-llm', 'join'] }); "
                "const b = await tools.hajjbot.hajjbot_fleet({ action: 'browse_health' }); "
                "const sz = typeof z === 'string' ? z : JSON.stringify(z); "
                "const sb = typeof b === 'string' ? b : JSON.stringify(b); "
                "let dz = {}, db = {}; try { dz = JSON.parse(sz); } catch {} try { db = JSON.parse(sb); } catch {} "
                "const targets = Number(db.active_targets || 0); "
                "const st = { at: new Date().toISOString(), ok: true, needs_llm: !!dz.needs_llm, targets, action: dz.action || 'skip' }; "
                "if (dz.needs_llm && targets > 0) { return { state: st, send: { prompt: '[v2.29 KATILIM CODE-GATE] WA aktif hedef hazir: 1) hajjbot_cli([\"claim\",\"--note\",\"auto\"]). 2) TR hac-umre sinyali yoksa defer 3600. 3) browser\\\\join_flow.js MODE=staging (LINK), YENI WA SEKMESI ACMA/YENILEME! 4) result.json + apply + finally release.' } }; } "
                "return { state: st };"
            ),
            "note": "R18 CODE-GATE: 5 dk (=300s guard) · WA sekmesi Agents disindayken 0 LLM token, baglaninca aninda KATILIM uyandirir",
        },
        {
            "key": "comptia_bridge",
            "role": "KOPRU",
            "automation_id": _aid("comptia_bridge"),
            "session": sid_by_role.get("KOPRU"),
            "name": "🌉 [T2] KÖPRÜ · Çok-Kanallı WA I/O (2 dk, Code-Gate)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "action_type": "code",
            "code": (
                "const z = await tools.hajjbot.hajjbot_cli({ args: ['zero-llm', 'bridge'] }); "
                "const b = await tools.hajjbot.hajjbot_fleet({ action: 'browse_health' }); "
                "const sz = typeof z === 'string' ? z : JSON.stringify(z); "
                "const sb = typeof b === 'string' ? b : JSON.stringify(b); "
                "let dz = {}, db = {}; try { dz = JSON.parse(sz); } catch {} try { db = JSON.parse(sb); } catch {} "
                "const targets = Number(db.active_targets || 0); "
                "const st = { at: new Date().toISOString(), ok: true, needs_llm: !!dz.needs_llm, targets, action: dz.action || 'skip' }; "
                "if (dz.needs_llm && targets > 0) { return { state: st, send: { prompt: '[v2.29 KOPRU CODE-GATE] Outbox ve WA sekmesi hazir: hajjbot_tab_lease(acquire, owner=kopru) + browser\\\\comptia_bridge_code.js ile 8-kanal adil teslimat yap; YENI WA SEKMESI ACMA/YENILEME, finally lease birak.' } }; } "
                "return { state: st };"
            ),
            "note": "R18 CODE-GATE (#1 token tuketicisi 399M->0 idle!): 2 dk · pending>0 VE active_targets>0 olunca KOPRU uyandirir",
        },
        {
            "key": "auditor",
            "role": "DENETCI",
            "automation_id": _aid("auditor"),
            "session": sid_by_role.get("DENETCI"),
            "name": "🛡️ [T2] DENETÇİ · 7/24 Trend & Oto-Onarım (15 dk)",
            "every": "15 minutes",
            "interval_minutes": 15,
            "action_type": "prompt",
            "prompt": (
                "[v2.29 DENETCI] 1) hajjbot_cli(args=['zero-llm','auditor','--execute']) + hajjbot_watchdog(heal=true, compact=true) calistir. "
                "2) Kritik anomali varsa alerts kanalina ve agent_bus KOORDINATOR'a bildir; yoksa 1 satirla bitir. WA sekmesine ASLA dokunma."
            ),
            "note": "R18: 15 dk · trend + watchdog heal + peer compact",
        },
        {
            "key": "wa_scan",
            "role": "WA-TARAMA",
            "automation_id": _aid("wa_scan"),
            "session": sid_by_role.get("WA-TARAMA"),
            "name": "🔎 [T2] TARAYICI-WA · Salt-Okunur Link Avcısı (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "action_type": "prompt",
            "prompt": (
                "[v2.29 TARAYICI-WA] Salt-okunur 6sa top-25 sohbet ici davet linki taramasi: browser\\wa_scan_readonly_expr.js + hajjbot_check_codes on-dedupe. "
                "MESAJ GONDERME, GRUBA KATILMA, YENI WA SEKMESI ACMA/YENILEME!"
            ),
            "note": "R18: 6 sa · salt-okunur artimli top-25 WA link taramasi",
        },
        {
            "key": "strateji",
            "role": "STRATEJI",
            "automation_id": _aid("strateji"),
            "session": sid_by_role.get("STRATEJI"),
            "name": "🚀 [T2] PUSULA · Çok-Konulu Strateji & Kampanya (2 sa)",
            "every": "2 hours",
            "interval_minutes": 120,
            "action_type": "prompt",
            "prompt": (
                "[v2.29 PUSULA] hajjbot_fleet(action='topics_dashboard') ve hajjbot_fleet(action='research_scorecard') cagir. "
                "Konu ROI/karantina onerisini agent_bus ile KOORDINATOR/ARASTIRMA'ya kisa ilet; WA sekmesine dokunma."
            ),
            "note": "R18: 2 sa · cok-konulu ROI & kampanya stratejisi",
        },
        {
            "key": "testci",
            "role": "TESTCI",
            "automation_id": _aid("testci"),
            "session": sid_by_role.get("TESTCI"),
            "name": "🧬 [T2] DENEY · Canlı Stres Testi & Kaos (2 sa)",
            "every": "2 hours",
            "interval_minutes": 120,
            "action_type": "prompt",
            "prompt": (
                "[v2.29 DENEY] hajjbot_fleet(action='fleet_simulate') ve hajjbot_fleet(action='control_plane_surfaces') cagir. "
                "E2E puani <100 veya acik yuzey varsa agent_bus ile KOORDINATOR ve KALKAN'a bildir; temizse 1 satirla bitir. WA sekmesine dokunma."
            ),
            "note": "R18 YENI UZMAN: 2 sa · 8-asama E2E + R16 kalkan regresyon QA",
        },
        # --- 2) OPENCODE NATIVE CODE-MODE (0 LLM TOKEN, AKILLI KOSULLU UYANDIRMA — 13 ADET!) ---
        {
            "key": "supervisor",
            "role": "SUPERVIZOR",
            "automation_id": _aid("supervisor"),
            "session": sid_by_role.get("SUPERVIZOR"),
            "name": "💓 [T1-CODE] NABIZ · 3dk Sıfır-Token Süpervizör",
            "every": "3 minutes",
            "interval_minutes": 3,
            "action_type": "code",
            "code": _code_zero_llm_runner("supervisor"),
            "note": "R18 CODE-MODE: 0 LLM token / 0 baglam sismesi (<250ms nabiz)",
        },
        {
            "key": "validate",
            "role": "VALIDATE",
            "automation_id": _aid("validate"),
            "session": sid_by_role.get("VALIDATE"),
            "name": "🧪 [T1-CODE] DOĞRULAMA · Sıfır-Token Link Testi (6 dk)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "action_type": "code",
            "code": _code_zero_llm_runner("validate"),
            "note": "R18 CODE-MODE: 0 LLM token · deterministik outbox+HTTP dogrulama",
        },
        {
            "key": "comptia_chat",
            "role": "KOMUT",
            "automation_id": _aid("comptia_chat"),
            "session": sid_by_role.get("KOMUT"),
            "name": "💬 [T1-CODE] KOMUT · Sıfır-Token Sohbet & NFKC (2 dk)",
            "every": "2 minutes",
            "interval_minutes": 2,
            "action_type": "code",
            "code": _code_zero_llm_runner("chat", "[CODE-MODE KOMUT] Deterministik disinda kullanici komutu var:"),
            "note": "R18 CODE-MODE: 0 LLM token (yalniz LLM gerektiren serbest soruda uyandirir)",
        },
        {
            "key": "report",
            "role": "RAPOR",
            "automation_id": _aid("report"),
            "session": sid_by_role.get("RAPOR"),
            "name": "📊 [T1-CODE] RAPOR · Sıfır-Token Özet & Standup (30 dk)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "action_type": "code",
            "code": _code_zero_llm_runner("report"),
            "note": "R18 CODE-MODE: 0 LLM token · delta rapor + maskeli ozet",
        },
        {
            "key": "opencode_usage",
            "role": "IZLEME",
            "automation_id": _aid("opencode_usage"),
            "session": sid_by_role.get("IZLEME"),
            "name": "⚡ [T1-CODE] KOTA · Sıfır-Token Burn-Rate (20 dk)",
            "every": "20 minutes",
            "interval_minutes": 20,
            "action_type": "code",
            "code": _code_zero_llm_runner("usage"),
            "note": "R18 CODE-MODE: 0 LLM token · burn-rate ETA + Go kota freni",
        },
        {
            "key": "liste",
            "role": "LISTE",
            "automation_id": _aid("liste"),
            "session": sid_by_role.get("LISTE"),
            "name": "📋 [T1-CODE] ENVANTER · Sıfır-Token Liste & Drift (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "action_type": "code",
            "code": (
                "const a = await tools.hajjbot.hajjbot_fleet({ action: 'lists_audit' }); "
                "const q = await tools.hajjbot.hajjbot_fleet({ action: 'data_quality' }); "
                "const sa = typeof a === 'string' ? a : JSON.stringify(a); "
                "const sq = typeof q === 'string' ? q : JSON.stringify(q); "
                "return { state: { at: new Date().toISOString(), ok: true, audit_len: sa.length, dq_len: sq.length } };"
            ),
            "note": "R18 CODE-MODE: 0 LLM token · 6sa envanter & drift denetimi",
        },
        {
            "key": "cleanup",
            "role": "TEMIZLIK",
            "automation_id": _aid("cleanup"),
            "session": sid_by_role.get("TEMIZLIK"),
            "name": "🧹 [T1-CODE] HİJYEN · 20-PIN Korumalı Temizlik (6 sa)",
            "every": "6 hours",
            "interval_minutes": 360,
            "action_type": "code",
            "code": (
                "const h = await tools.hajjbot.hajjbot_fleet({ action: 'hygiene_audit' }); "
                "const c = await tools.hajjbot.hajjbot_fleet({ action: 'child_policy' }); "
                "const sc = typeof c === 'string' ? c : JSON.stringify(c); "
                "let dc = {}; try { dc = JSON.parse(sc); } catch {} "
                "const st = { at: new Date().toISOString(), ok: true, child_count: dc.child_count || 0, sev: dc.severity || 'ok' }; "
                "if (dc.severity === 'critical') { return { state: st, send: { prompt: '[CODE-MODE HIJYEN] Cocuk oturum kritik esik: ' + sc.slice(0, 500) } }; } "
                "return { state: st };"
            ),
            "note": "R18 CODE-MODE: 0 LLM token · 20-PIN kalkanli hijyen & kritik esik uyandirma",
        },
        {
            "key": "research",
            "role": "ARASTIRMA",
            "automation_id": _aid("research"),
            "session": sid_by_role.get("ARASTIRMA"),
            "name": "🧭 [T2] KAŞİF · 17-Paket & Çok-Konulu Araştırma (5 dk, Code-Gate)",
            "every": "5 minutes",
            "interval_minutes": 5,
            "action_type": "code",
            "code": _code_zero_llm_runner(
                "research",
                "[CODE-MODE KASIF] Kuyruk uygun ve kota acik — en fazla 2 pakette websearch + hajjbot_check_codes on-dedupe calistir (WA sekmesine dokunma):",
            ),
            "note": "R18 CODE-GATE: Kuyruk>=800 veya Go>=%75 iken 0 LLM token; uygunsa KASIF'i uyandirir",
        },
        {
            "key": "tr_research",
            "role": "TR-HAC",
            "automation_id": _aid("tr_research"),
            "session": sid_by_role.get("TR-HAC"),
            "name": "🕌 [T2] HİCAZ · TR Hac-Umre Uzmanı (6 dk, Code-Gate)",
            "every": "6 minutes",
            "interval_minutes": 6,
            "action_type": "code",
            "code": _code_zero_llm_runner(
                "tr-research",
                "[CODE-MODE HICAZ] TR hac-umre kesfi icin kosullar acik — yalniz hizli hajjbot_* MCP + websearch kullan (ASLA powershell/wa.ps1 acma, WA sekmesine dokunma):",
            ),
            "note": "R18 CODE-GATE: 6 dk · kuyruk/kota kapaliysa 0 LLM token, aciksa HICAZ'i MCP-only uyandirir",
        },
        {
            "key": "guvenlik",
            "role": "GUVENLIK",
            "automation_id": _aid("guvenlik"),
            "session": sid_by_role.get("GUVENLIK"),
            "name": "🔐 [T2] KALKAN · Güvenlik & R16 Kontrol Denetimi (30 dk, Code-Mode)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "action_type": "code",
            "code": (
                "const s = await tools.hajjbot.hajjbot_fleet({ action: 'control_plane_surfaces' }); "
                "const a = await tools.hajjbot.hajjbot_fleet({ action: 'control_plane_audit', hours: 6 }); "
                "const ss = typeof s === 'string' ? s : JSON.stringify(s); "
                "let ds = {}; try { ds = JSON.parse(ss); } catch {} "
                "const st = { at: new Date().toISOString(), ok: !!ds.ok, protected: ds.protected_count || 0, total: ds.total_surfaces || 10 }; "
                "if (!ds.ok) { return { state: st, send: { prompt: '[CODE-MODE KALKAN P0] R16 yuzey kalkani acik: ' + ss.slice(0, 600) } }; } "
                "return { state: st };"
            ),
            "note": "R18 CODE-MODE: 30 dk · 0 LLM token S1..S10 + audit denetimi (acik varsa P0 uyandirma)",
        },
        {
            "key": "tarayici",
            "role": "TARAYICI",
            "automation_id": _aid("tarayici"),
            "session": sid_by_role.get("TARAYICI"),
            "name": "🖥️ [T2] RADAR · Chrome, Browse & Ekran (10 dk, Code-Mode)",
            "every": "10 minutes",
            "interval_minutes": 10,
            "action_type": "code",
            "code": (
                "const b = await tools.hajjbot.hajjbot_fleet({ action: 'browse_health' }); "
                "const sb = typeof b === 'string' ? b : JSON.stringify(b); "
                "let db = {}; try { db = JSON.parse(sb); } catch {} "
                "const st = { at: new Date().toISOString(), ok: !!db.ok, state: db.state || 'unknown', targets: db.active_targets || 0 }; "
                "if (!db.ok) { return { state: st, send: { prompt: '[CODE-MODE RADAR] Browse relay sagliksiz (0 yeni WA sekmesi!): ' + sb.slice(0, 500) } }; } "
                "return { state: st };"
            ),
            "note": "R18 CODE-MODE: 10 dk · 0 LLM token Chrome/Browse relay gozetimi (kopuksa RADAR uyandirir)",
        },
        {
            "key": "performans",
            "role": "PERFORMANS",
            "automation_id": _aid("performans"),
            "session": sid_by_role.get("PERFORMANS"),
            "name": "🏎️ [T2] TURBO · Oto-Compact Devre Kesici (30 dk, Code-Mode)",
            "every": "30 minutes",
            "interval_minutes": 30,
            "action_type": "code",
            "code": (
                "const r = await tools.hajjbot.hajjbot_fleet({ action: 'opencode_auto_compact', apply: true }); "
                "const sr = typeof r === 'string' ? r : JSON.stringify(r); "
                "let dr = {}; try { dr = JSON.parse(sr); } catch {} "
                "return { state: { at: new Date().toISOString(), ok: !!dr.ok, scanned: dr.scanned_count || 0, bloated: dr.bloated_count || 0, compacted: dr.compacted_count || 0 } };"
            ),
            "note": "R18 YENI UZMAN CODE-MODE: 30 dk · >220K sismis oturumlari 0 tokenla otomatik /compact eder!",
        },
        {
            "key": "filo_ag",
            "role": "FILO-AG",
            "automation_id": _aid("filo_ag"),
            "session": sid_by_role.get("FILO-AG"),
            "name": "🌐 [T2] AĞ-KÖPRÜ · Çok-Makineli Sondaj (1 sa, Code-Mode)",
            "every": "1 hour",
            "interval_minutes": 60,
            "action_type": "code",
            "code": (
                "const r = await tools.hajjbot.hajjbot_fleet({ action: 'machines_probe' }); "
                "const sr = typeof r === 'string' ? r : JSON.stringify(r); "
                "let dr = {}; try { dr = JSON.parse(sr); } catch {} "
                "const sum = dr.summary || {}; "
                "return { state: { at: new Date().toISOString(), ok: !!dr.ok, total: sum.total_machines || 0, oc_reg: sum.opencode_registered || 0, offload_ready: dr.offload_ready_count || 0 } };"
            ),
            "note": "R18 YENI UZMAN CODE-MODE: 1 sa · BASEMASKA/XBASEMX/IPHONE173 0-token saglik sondaji",
        },
    ]


def upgrade_and_sync_r18_automations(conn, dry_run=True, activate=True):
    """Round-18: 19 otomasyonu (13 Native Code-Mode + 6 LLM Prompt) resmi OpenCode API ile senkronize & aktive eder."""
    caller = execution_plane.detect_caller_plane(allow_web_ui=True)
    reg = identities.load_registry(auto_seed=True)
    catalog = build_r18_automation_catalog(reg.get("agents") or {})
    listed = opencode_client.list_automations_api()
    live_by_id = {it.get("id"): it for it in (listed.get("items") or []) if isinstance(it, dict) and it.get("id")}
    live_by_sid = {}
    for it in (listed.get("items") or []):
        sid = it.get("sessionID") or ((it.get("action") or {}).get("to") or {}).get("session")
        if sid and not _is_verified_fossil(it):
            live_by_sid.setdefault(sid, []).append(it)

    is_paused = bool(db.get_state(conn, "paused", False)) if conn is not None else False
    stop_present = (config.ROOT / "STOP-COORDINATOR.txt").exists()
    can_activate = bool(activate and (not is_paused) and (not stop_present))

    actions = []
    cfg_path = config.ROOT / "config.json"
    cfg_data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    scheds = cfg_data.setdefault("agent_schedules", {})
    changed_cfg = False

    for spec in catalog:
        key = spec["key"]
        sid = spec.get("session")
        if not sid:
            if dry_run:
                actions.append(
                    {
                        "key": key,
                        "role": spec["role"],
                        "session": None,
                        "mode": "create_after_session",
                        "action_type": spec.get("action_type", "prompt"),
                        "ok": True,
                        "name": spec["name"],
                        "every": spec["every"],
                        "would_activate": can_activate,
                    }
                )
            else:
                actions.append({"key": key, "role": spec["role"], "ok": False, "error": "oturum kayitli degil"})
            continue

        aid = spec.get("automation_id")
        if aid not in live_by_id:
            cands = live_by_sid.get(sid) or []
            aid = cands[0].get("id") if cands else None

        trigger = {"type": "every", "every": spec["every"], "tz": "Europe/Istanbul"}
        atype = spec.get("action_type") or "prompt"
        if atype == "code":
            action_obj = {"type": "code", "code": spec["code"]}
        else:
            action_obj = {"type": "prompt", "prompt": spec["prompt"], "to": {"session": sid}}

        if dry_run:
            actions.append(
                {
                    "key": key,
                    "role": spec["role"],
                    "session": sid,
                    "mode": "update" if aid else "create",
                    "action_type": atype,
                    "automation_id": aid,
                    "name": spec["name"],
                    "every": spec["every"],
                    "would_activate": can_activate,
                    "ok": True,
                }
            )
            continue

        if aid and aid in live_by_id:
            res = opencode_client.automation_update(
                aid, name=spec["name"], trigger=trigger, action=action_obj
            )
            mode = "updated"
        else:
            res = opencode_client.automation_create(
                name=spec["name"],
                trigger=trigger,
                action=action_obj,
                session_id=sid,
                directory=str(config.ROOT.parent),
            )
            aid = res.get("automation_id") or aid
            mode = "created"

        act_status = res.get("status")
        resumed = False
        if res.get("ok") and aid and can_activate:
            if act_status != "active":
                rr = opencode_client.automation_resume(aid)
                if rr.get("ok"):
                    resumed = True
                    act_status = (rr.get("data") or {}).get("status") or "active"

        if res.get("ok") and aid:
            scheds[key] = {
                "automation_id": aid,
                "session": sid,
                "label": spec["name"],
                "interval_minutes": spec["interval_minutes"],
                "action_type": atype,
                "role": spec["role"].lower(),
                "note": spec["note"],
            }
            changed_cfg = True

        actions.append(
            {
                "key": key,
                "role": spec["role"],
                "session": sid,
                "mode": mode,
                "action_type": atype,
                "ok": bool(res.get("ok")),
                "automation_id": aid,
                "status": act_status,
                "resumed": resumed,
                "every": spec["every"],
                "error": res.get("error"),
            }
        )

    if (not dry_run) and changed_cfg:
        db.write_json_atomic(cfg_path, cfg_data)
        config.reload_if_changed()

    if not dry_run:
        execution_plane.record_audit_event(
            event_type="opencode_r18_automations_sync",
            action="upgrade_and_sync_r18_automations",
            decision="applied" if all(a.get("ok") for a in actions) else "partial",
            caller_plane=caller["plane"],
            role="FLEET",
            detail={
                "total": len(actions),
                "ok_count": sum(1 for a in actions if a.get("ok")),
                "code_mode_count": sum(1 for a in actions if a.get("action_type") == "code" and a.get("ok")),
                "created": sum(1 for a in actions if a.get("mode") == "created"),
                "updated": sum(1 for a in actions if a.get("mode") == "updated"),
            },
        )

    return {
        "ok": all(a.get("ok", True) for a in actions),
        "dry_run": bool(dry_run),
        "can_activate": can_activate,
        "total": len(actions),
        "ok_count": sum(1 for a in actions if a.get("ok", True)),
        "code_mode_count": sum(1 for a in actions if a.get("action_type") == "code"),
        "actions": actions,
    }


def upgrade_entire_20_agent_fleet(conn, dry_run=True, include_automations=True, activate=True):
    """Round-18 tek-komut orkestrasyonu: 3 yeni R18 uzmani olustur (17->20) + 20 oturumu isimlendir/yetkilendir + 19 otomasyonu Code-Mode hibrit senkronla."""
    new_specialists = ["GUVENLIK", "STRATEJI", "TARAYICI", "PERFORMANS", "TESTCI", "FILO-AG"]
    created = []
    for role in new_specialists:
        created.append(create_specialist_agent_session(role, dry_run=dry_run))

    renamed = []
    for role in identities.FLEET_20_ROLES:
        if dry_run and not resolve_agent_session(role):
            prof = identities.get_fleet_tier_profile(role)
            renamed.append({"ok": True, "dry_run": True, "role": role, "target_title": prof.get("display_base"), "pending_creation": True})
            continue
        renamed.append(rename_and_upgrade_session(role, dry_run=dry_run))

    fossils = cleanup_fossil_onedrive_automations(dry_run=dry_run)
    autos = (
        upgrade_and_sync_r18_automations(conn, dry_run=dry_run, activate=activate)
        if include_automations
        else {"ok": True, "skipped": True}
    )
    sync_map = identities.sync_registry_and_map() if not dry_run else {"dry_run": True}
    return {
        "ok": bool(
            all(c.get("ok") for c in created)
            and all(r.get("ok") for r in renamed)
            and fossils.get("ok")
            and autos.get("ok")
        ),
        "dry_run": bool(dry_run),
        "fleet_size": len(identities.FLEET_20_ROLES),
        "specialists": created,
        "sessions_upgraded": renamed,
        "fossil_cleanup": fossils,
        "automations": autos,
        "registry_sync": sync_map,
    }
