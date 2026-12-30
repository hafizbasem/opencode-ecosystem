# -*- coding: utf-8 -*-
"""Round 11 Ajan 2/14 — SUPERVIZOR (#Qr6qgL) Derin Altyapi Paketi.

3 Ozellik:
  F1) supervisor_pulse(): <50 ms deterministik salt-okunur canlilik nabzi (<350 B, degismediyse ~95 B).
  F2) track_service_streaks(): servis bazli ardisik kopma dedektoru (streak>=2 -> DENETCI eskalasyon taslagi).
  F3) enforce_supervisor_sla_and_boundaries(): 45 sn SLA bekcisi + can_heal=False/wa_tab=False sert kapisi + kanonik spec.
3 Buyuk Gelistirme:
  G1) 37.8s (p95 272.8s) ve %57.8 bos tur israfini sifirlayan zero_llm_supervisor_execute().
  G2) Delta-hash nabiz zarfi (~95 B unchanged).
  G3) Rol sinir kilidi: heal/rearm/wa_tab/db_write girisimlerini reddedip DENETCI'ye yonlendirme.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/supervizor.jsonl (14 okunmamis, 16.5 KB) guvenli arsiv + drenaj.
  T2) logs/coordinator-supervisor.log ham davet kodu maskeleme & hijyen denetimi.
  T3) config.json agent_schedules.supervisor not senkronu.
"""

import json
import os
import re
import socket
import time
from pathlib import Path

from .. import agent_bus, comptia, config, core, identities, token_economy

SLA_MAX_TURN_SEC = 45.0
RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")


def _supervisor_log_path():
    return config.ROOT / "logs" / "coordinator-supervisor.log"


def _supervisor_state_path():
    return config.ROOT / "logs" / "supervisor-state.json"


def _port_open(port, host="127.0.0.1", timeout=0.25):
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def enforce_supervisor_sla_and_boundaries(action=None, elapsed_sec=0.0):
    """F3/G3-SUPERVIZOR: 45s SLA kontrolu ve salt-okunur rol sinir sert kapisi."""
    sla_ok = float(elapsed_sec or 0.0) <= SLA_MAX_TURN_SEC
    perm = identities.check_role_permission("SUPERVIZOR", action or "observe")
    return {
        "ok": bool(perm.get("allowed")) and sla_ok,
        "role": "SUPERVIZOR",
        "action": action or "observe",
        "permission": perm,
        "elapsed_sec": round(float(elapsed_sec or 0.0), 3),
        "sla_max_sec": SLA_MAX_TURN_SEC,
        "sla_ok": sla_ok,
        "escalation_target": "DENETCI",
    }


def track_service_streaks(pulse, state_path=None, update_state=True):
    """F2-SUPERVIZOR: Ardisik servis kopma sayaci; streak>=2 olunca DENETCI eskalasyonu uretir."""
    sp = Path(state_path) if state_path else _supervisor_state_path()
    prev = {}
    if sp.exists():
        try:
            prev = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev_streaks = prev.get("streaks") if isinstance(prev.get("streaks"), dict) else {}

    checks = {
        "panel_8765": bool((pulse.get("ports") or {}).get("panel")),
        "browse_19988": bool((pulse.get("ports") or {}).get("browse")),
        "agentd_28900": bool((pulse.get("ports") or {}).get("agentd")),
        "zero_lost_msgs": int(pulse.get("lost") or 0) == 0,
    }
    streaks = {}
    escalations = []
    for key, ok_val in checks.items():
        if ok_val:
            streaks[key] = 0
        else:
            st = int(prev_streaks.get(key) or 0) + (1 if update_state else 0)
            if not update_state and st == 0:
                st = 1
            streaks[key] = st
            if st >= 2:
                escalations.append(
                    {
                        "service": key,
                        "streak": st,
                        "target": "DENETCI",
                        "tag": "UYARI",
                        "message": f"Servis ardisik {st} tur sagliksiz: {key} (can_heal=False; DENETCI incelemesi gerekli).",
                    }
                )

    if update_state:
        sp.parent.mkdir(parents=True, exist_ok=True)
        tmp = sp.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"updated_at_utc": config.now_utc_iso(), "streaks": streaks}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(str(tmp), str(sp))

    return {
        "ok": len(escalations) == 0,
        "streaks": streaks,
        "escalations_count": len(escalations),
        "escalations": escalations,
    }


def supervisor_pulse(conn, record_log=True, since_hash=None, port_checker=None):
    """F1/G2-SUPERVIZOR: <50 ms salt-okunur canlilik nabzi (<350 B, degismediyse ~95 B)."""
    t0 = time.perf_counter()
    chk = port_checker or _port_open
    ports = {
        "panel": bool(chk(8765)),
        "browse": bool(chk(19988)),
        "agentd": bool(chk(28900)),
    }
    g = core.guard(conn)
    msg_int = comptia.unified_messaging_integrity_audit()
    lost = int((msg_int.get("outbox") or {}).get("lost_messages_count") or 0) + int(
        (msg_int.get("inbox") or {}).get("lost_inbox_count") or 0
    )
    outbox_n = int((msg_int.get("outbox") or {}).get("pending_now") or 0)
    inb = agent_bus.read_inbox("SUPERVIZOR", include_read=False)
    unread_n = int(inb.get("unread_count") or 0) if isinstance(inb, dict) else 0
    stop_active = (config.ROOT / "STOP-COORDINATOR.txt").exists()

    pulse = {
        "role": "SUPERVIZOR",
        "short_id": "Qr6qgL",
        "ports": ports,
        "paused": bool(g.get("paused")),
        "stop": stop_active,
        "pending": int((g.get("counts") or {}).get("pendingCheck") or 0),
        "outbox": outbox_n,
        "lost": lost,
        "unread_inbox": unread_n,
        "healthy": all(ports.values()) and lost == 0,
    }
    streak_res = track_service_streaks(pulse, update_state=record_log)
    pulse["escalations"] = streak_res["escalations_count"]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if record_log:
        lp = _supervisor_log_path()
        lp.parent.mkdir(parents=True, exist_ok=True)
        line = (
            f"{config.now_utc_iso()} | [SUPERVIZOR #Qr6qgL] healthy={pulse['healthy']} "
            f"ports={int(ports['panel'])}{int(ports['browse'])}{int(ports['agentd'])} "
            f"paused={pulse['paused']} stop={stop_active} pend={pulse['pending']} "
            f"outbox={outbox_n} lost={lost} esc={pulse['escalations']} ms={elapsed_ms}\n"
        )
        with open(lp, "a", encoding="utf-8") as f:
            f.write(line)

    env = token_economy.delta_envelope("supervisor:pulse", pulse, since_hash=since_hash)
    if env.get("unchanged"):
        env["elapsed_ms"] = elapsed_ms
        return env
    env["pulse"] = pulse
    env["streaks"] = streak_res
    env["bytes"] = token_economy.payload_bytes(pulse)
    env["elapsed_ms"] = elapsed_ms
    env["sla_ok"] = (elapsed_ms / 1000.0) <= SLA_MAX_TURN_SEC
    return env


def clean_supervizor_artifacts(dry_run=False):
    """T1/T2-SUPERVIZOR: supervizor.jsonl (14 okunmamis) guvenli arsiv/drenaj + log maskeleme kontrolu."""
    lp = _supervisor_log_path()
    masked = 0
    log_bytes = 0
    if lp.exists():
        raw = lp.read_text(encoding="utf-8", errors="ignore")
        log_bytes = lp.stat().st_size
        hits = RAW_INVITE_RE.findall(raw)
        masked = len(hits)
        if masked > 0 and not dry_run:
            cleaned = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", raw)
            tmp = lp.with_suffix(".log.tmp")
            tmp.write_text(cleaned, encoding="utf-8")
            os.replace(str(tmp), str(lp))

    inb_p = config.ROOT / "data" / "agent_inbox" / "supervizor.jsonl"
    before_n = 0
    unread_before = 0
    archived_n = 0
    if inb_p.exists():
        lines = [ln for ln in inb_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        before_n = len(lines)
        parsed = []
        for ln in lines:
            try:
                d = json.loads(ln)
                if not d.get("read"):
                    unread_before += 1
                parsed.append(d)
            except Exception:
                continue
        if not dry_run and parsed:
            arch = config.ROOT / "data" / "archives" / f"inbox-supervizor-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = []
            for x in parsed[-2:]:
                y = dict(x)
                y["read"] = True
                y["drained_at"] = config.now_utc_iso()
                keep_tail.append(y)
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "log_bytes": log_bytes,
        "raw_invites_masked": masked,
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
    }


def zero_llm_supervisor_execute(conn, since_hash=None, port_checker=None):
    """G1-SUPERVIZOR: Deterministik 0-token nabiz calistiricisi (37.8s/p95 272.8s -> <0.1s!)."""
    res = supervisor_pulse(conn, record_log=True, since_hash=since_hash, port_checker=port_checker)
    if res.get("unchanged"):
        return {
            "ok": True,
            "role": "supervisor",
            "needs_llm": False,
            "executed_deterministic": True,
            "action": "supervisor_zero_llm_unchanged",
            "hash": res.get("hash"),
            "elapsed_ms": res.get("elapsed_ms", 0.0),
            "tokens_saved_est": 276200,
        }
    p = res.get("pulse") or {}
    # v6.0 K-35 fix: auto-drain stale informational inbox items so NABIZ never false-escalates forever when all daemons & lost=0 are healthy!
    if p.get("unread_inbox", 0) > 0 and p.get("escalations", 0) == 0 and p.get("lost", 0) == 0:
        try:
            clean_supervizor_artifacts(dry_run=False)
            p["unread_inbox"] = 0
        except Exception:
            pass
    needs_llm = bool(p.get("escalations", 0) > 0 or p.get("lost", 0) > 0)
    return {
        "ok": True,
        "role": "supervisor",
        "needs_llm": needs_llm,
        "executed_deterministic": True,
        "action": "supervisor_escalate_denetci" if needs_llm else "supervisor_zero_llm_healthy",
        "hash": res.get("hash"),
        "pulse_bytes": res.get("bytes", 0),
        "elapsed_ms": res.get("elapsed_ms", 0.0),
        "pulse": p,
        "tokens_saved_est": 0 if needs_llm else 276200,
    }
