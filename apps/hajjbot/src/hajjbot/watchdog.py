# -*- coding: utf-8 -*-
"""Watchdog, self-healing ve otomasyon tetik sagligi izleme (P0, v2.11).

- Suresi dolan kilitleri ve sahipsiz 'running' agent_runs satirlarini atomik temizler.
- config.json -> agent_schedules + OpenCode automation tablosu (salt-okunur) uzerinden
  her ajanin tetik sagligini, split-brain pause durumunu ve eski yol sapmasini raporlar.
- --heal ile bayat kilitleri/ajanlari temizler; --rearm ile gecikmis oturumlari
  OpenCode CLI uzerinden guvenli bicimde dürter (kilitliyse/duraklatildiysa atlar).
"""

import json
import os
import socket
from datetime import timedelta
from pathlib import Path
from . import config, db, core, agents, opencode_client


def _port_open(host, port, timeout=0.8):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, int(port)))
        s.close()
        return True
    except Exception:
        return False


def _bridge_last_at():
    p = config.ROOT / "logs" / "comptia_bridge_last.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        at = d.get("at")
        if isinstance(at, (int, float)) and at > 1_000_000_000:
            # ms veya sn
            sec = at / 1000.0 if at > 10_000_000_000 else at
            from datetime import datetime

            return datetime.fromtimestamp(sec, tz=config.TZ)
        return config.parse_iso(at)
    except Exception:
        return None


def _last_activity_for_schedule(conn, key, sched, ag_map):
    role = sched.get("role") or key
    if key == "join" or role == "join":
        a = ag_map.get("join") or {}
        dt = config.parse_iso(a.get("last_run_at")) or config.parse_iso(
            a.get("last_heartbeat_at")
        )
        return dt, a.get("status") or "idle"
    if key == "validate" or role == "validate":
        a = ag_map.get("validate") or {}
        return config.parse_iso(a.get("last_run_at")), a.get("status") or "idle"
    if key == "report" or role == "report":
        a = ag_map.get("report") or {}
        return config.parse_iso(a.get("last_run_at")), a.get("status") or "idle"
    if key == "research" or role == "research":
        best = None
        any_running = False
        for nm, a in ag_map.items():
            if not nm.startswith("research-"):
                continue
            if a.get("status") == "running":
                any_running = True
            dt = config.parse_iso(a.get("last_run_at")) or config.parse_iso(
                a.get("last_heartbeat_at")
            )
            if dt and (best is None or dt > best):
                best = dt
        return best, ("running" if any_running else "idle")
    if key == "comptia_bridge" or role == "bridge":
        return _bridge_last_at(), "bridge"
    if key == "auditor" or role == "auditor":
        best = None
        dp = config.ROOT / "logs" / "denetci-durum.json"
        if dp.exists():
            try:
                from datetime import datetime

                best = datetime.fromtimestamp(dp.stat().st_mtime, tz=config.TZ)
            except Exception:
                pass
        sid = sched.get("session")
        if sid:
            sa = opencode_client.read_session_activity(sid, max_steps=1)
            if sa.get("ok") and sa.get("updated_iso"):
                sdt = config.parse_iso(sa["updated_iso"])
                if sdt and (best is None or sdt > best):
                    best = sdt
                return best, ("running" if sa.get("busy") else "idle")
        return best, ("idle" if best else "unknown")
    if key in ("comptia_chat", "wa_scan") or role in ("chat", "wa_scan"):
        best_dt = None
        best_st = "unknown"
        if key == "wa_scan" or role == "wa_scan":
            # Round 3 Madde 7: wa_scan ilk turda never_observed sahte uyarisi uretmesin; events + logs/wa-scan*.json izle
            try:
                erow = conn.execute(
                    "SELECT ts FROM events WHERE type LIKE 'wa_scan%' ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if erow and erow["ts"]:
                    best_dt = config.parse_iso(erow["ts"])
                    best_st = "idle"
            except Exception:
                pass
            log_dir = config.ROOT / "logs"
            if log_dir.exists():
                for wf in log_dir.glob("wa-scan*.json"):
                    try:
                        from datetime import datetime

                        wdt = datetime.fromtimestamp(wf.stat().st_mtime, tz=config.TZ)
                        if best_dt is None or wdt > best_dt:
                            best_dt = wdt
                            best_st = "idle"
                    except Exception:
                        pass
        sid = sched.get("session")
        if sid:
            sa = opencode_client.read_session_activity(sid, max_steps=1)
            if sa.get("ok") and sa.get("updated_iso"):
                sdt = config.parse_iso(sa["updated_iso"])
                if sdt and (best_dt is None or sdt > best_dt):
                    best_dt = sdt
                best_st = "running" if sa.get("busy") else "idle"
        return best_dt, best_st
    return None, "unknown"


def check_health(conn, include_reap_preview=True):
    """Tum sistem + otomasyon tetik sagligi raporu (salt-okuma; DB degistirmez)."""
    now = config.now()
    now_s = now.isoformat(timespec="seconds")
    g = core.guard(conn)
    cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    schedules = cfg.get("agent_schedules", {}) or {}
    ag_list = agents.list_agents(conn)
    ag_map = {a["name"]: a for a in ag_list}

    aut_ids = [
        v.get("automation_id") for v in schedules.values() if v.get("automation_id")
    ]
    aut_info = opencode_client.inspect_automations(aut_ids, expected_root=config.ROOT)
    aut_map = aut_info.get("items") or {}

    resumed_at = config.parse_iso(db.get_state(conn, "resumed_at", None))
    grace_active = bool(resumed_at and (now - resumed_at).total_seconds() < 180)

    sched_rows = []
    issues = []
    overdue_keys = []
    split_brain_paused = []
    path_mismatches = []

    for key, s in schedules.items():
        interval_min = max(1, int(s.get("interval_minutes") or 5))
        stale_thresh_sec = max(180, int(interval_min * 60 * 2.5))
        last_dt, ag_status = _last_activity_for_schedule(conn, key, s, ag_map)
        aut_id = s.get("automation_id")
        aut = aut_map.get(aut_id) if aut_id else None
        aut_status = aut.get("status") if aut else "unknown"
        aut_last = config.parse_iso(aut.get("last_run_at")) if aut else None
        effective_last = last_dt
        if aut_last and (effective_last is None or aut_last > effective_last):
            effective_last = aut_last
        age_sec = (
            max(0, int((now - effective_last).total_seconds()))
            if effective_last
            else None
        )

        # Durum siniflandirmasi
        expect_running = not g["paused"]
        if key == "join" and (g["stop_active"] or g["reason"] == "cap_reached"):
            expect_running = False

        health = "ok"
        reason = "normal"
        if g["paused"]:
            health = "paused"
            reason = "global_paused"
        elif aut and aut_status == "paused" and expect_running:
            health = "critical"
            reason = "opencode_automation_paused"
            split_brain_paused.append(key)
        elif expect_running and ag_status != "running":
            if age_sec is None:
                health = "warn"
                reason = "never_observed"
            elif age_sec > stale_thresh_sec and not grace_active:
                health = "critical" if age_sec > stale_thresh_sec * 2 else "warn"
                reason = f"overdue_{age_sec}s"
                overdue_keys.append(key)
        if aut and aut.get("path_mismatch"):
            path_mismatches.append(key)

        sched_rows.append(
            {
                "key": key,
                "label": s.get("label") or key,
                "role": s.get("role") or key,
                "interval_minutes": interval_min,
                "stale_threshold_seconds": stale_thresh_sec,
                "automation_id": aut_id,
                "session": s.get("session"),
                "agent_status": ag_status,
                "opencode_status": aut_status,
                "opencode_failures": (aut or {}).get("failures", 0),
                "opencode_last_run_at": (aut or {}).get("last_run_at"),
                "opencode_next_due_at": (aut or {}).get("next_due_at"),
                "path_mismatch": bool(aut and aut.get("path_mismatch")),
                "last_activity_at": effective_last.isoformat(timespec="seconds")
                if effective_last
                else None,
                "age_seconds": age_sec,
                "health": health,
                "reason": reason,
            }
        )

    if split_brain_paused:
        issues.append(
            {
                "severity": "P0",
                "code": "split_brain_paused",
                "message": "HajjBot DB aktif (paused=false) ama OpenCode otomasyonlari 'paused': "
                + ", ".join(split_brain_paused),
                "keys": split_brain_paused,
            }
        )
    if overdue_keys:
        issues.append(
            {
                "severity": "P0",
                "code": "schedules_overdue",
                "message": "Beklenen aralikta tetiklenmeyen ajanlar: "
                + ", ".join(overdue_keys),
                "keys": overdue_keys,
            }
        )
    if path_mismatches:
        issues.append(
            {
                "severity": "P1",
                "code": "automation_path_mismatch",
                "message": "Eski OneDrive yoluna bakan OpenCode otomasyonlari: "
                + ", ".join(path_mismatches),
                "keys": path_mismatches,
            }
        )

    # Sahipsiz 'running' agent_runs sayisi
    orphan_runs = []
    for r in conn.execute(
        "SELECT id, agent, started_at FROM agent_runs WHERE status='running' AND (ended_at IS NULL OR ended_at='')"
    ).fetchall():
        lock = db.get_state(conn, "agent_lock:" + r["agent"], None)
        if not lock or agents._lease_expired(lock, now):
            orphan_runs.append(dict(r))
    if orphan_runs:
        issues.append(
            {
                "severity": "P0",
                "code": "orphan_running_agents",
                "message": f"{len(orphan_runs)} sahipsiz/suresi dolmus running ajan kaydi var (wa.ps1 watchdog --heal)",
                "runs": orphan_runs,
            }
        )

    # Validate alarmi kontrolu
    val_alarm = db.get_state(conn, "validate_alarm", None)
    if isinstance(val_alarm, dict) and val_alarm.get("active"):
        issues.append(
            {
                "severity": "P1",
                "code": "validate_transient_spike",
                "message": val_alarm.get("message") or "Dogrulama gecici hata orani yuksek",
                "alarm": val_alarm,
            }
        )

    # Browse relay + yari-acik zombi WebSocket tespiti (v2.14.1: status=connected ama ms=0 'browse extension is not connected')
    from . import browse_health as browse_health_mod

    relay_ok = _port_open("127.0.0.1", 19988)
    browse_hlth = browse_health_mod.check_relay_health(port=19988, run_cli_status=False, now=now)
    if not relay_ok:
        issues.append(
            {
                "severity": "P1",
                "code": "browse_relay_down",
                "message": "Tarayici koprusu (127.0.0.1:19988) kapali",
            }
        )
    elif browse_hlth.get("state") == "zombie_half_open":
        issues.append(
            {
                "severity": "P0",
                "code": "browse_extension_zombie_half_open",
                "message": (
                    f"browse.exe yari-acik zombi WS durumuda (status=connected ama {browse_hlth['log'].get('ms0_not_connected_since_connect', 0)} "
                    "adet ms=0 'browse extension is not connected' hatasi — target/tabs new kirik). "
                    "wa.ps1 browse-health --heal veya watchdog --heal ile roleyi yenileyin (WA sekmeleri acilmaz/yenilenmez)."
                ),
                "browse_health": browse_hlth,
            }
        )
    elif browse_hlth.get("state") == "extension_disconnected_long":
        issues.append(
            {
                "severity": "P1",
                "code": "browse_extension_disconnected_long",
                "message": (
                    f"browse eklentisi {browse_hlth['log'].get('closed_seconds_ago')} sn'dir bagli degil "
                    "(coklu arastirma sekmesi MV3 servis calisanini yormus olabilir; wa.ps1 browse-health --heal)."
                ),
                "browse_health": browse_hlth,
            }
        )

    # Acik circuit breaker kontrolleri (Item #7)
    cb_map = db.get_state(conn, "circuit_breaker", {}) or {}
    open_circuits = []
    if isinstance(cb_map, dict):
        for aname in cb_map:
            cs = agents.circuit_status(conn, aname, now=now)
            if cs["open"]:
                open_circuits.append({"agent": aname, **cs})
    if open_circuits:
        issues.append(
            {
                "severity": "P1",
                "code": "circuit_breaker_open",
                "message": "Devre kesici acik ajanlar: "
                + ", ".join(f"{c['agent']} ({c['consecutive_errors']} hata)" for c in open_circuits),
                "circuits": open_circuits,
            }
        )

    # Harici detached donguler + tazelik SLA'lari (Komple Paket #2: olu donguler saatlerce fark edilmesin!)
    from . import loops as loops_mod

    loop_info = loops_mod.list_loops()
    ext_sigs = loop_info.get("external_log_signals") or {}
    detached_active = bool(
        loop_info.get("alive_count", 0) > 0
        or any(v.get("recent") for v in ext_sigs.values())
    )
    loop_slas = {
        "bridge_loop": 300,
        "supervisor_loop": 600,
        "hourly_usage_loop": 4500,
    }
    # R16-B7: Ilgili OpenCode otomasyonu aktif/taze (veya dongu emekli) ise eski detached log mtime'i sahte P1 uretmez!
    loop_to_sched = {
        "bridge_loop": "comptia_bridge",
        "supervisor_loop": "supervisor",
        "hourly_usage_loop": "opencode_usage",
    }
    sched_by_key = {sr.get("key"): sr for sr in sched_rows}
    retired_names = {
        str(lp.get("name") or "").lower()
        for lp in (loop_info.get("loops") or [])
        if str(lp.get("status") or "").lower() == "retired"
    }
    stale_loops = []
    if not g["paused"]:
        for lk_name, max_age_s in loop_slas.items():
            if lk_name.lower() in retired_names:
                continue
            sig = ext_sigs.get(lk_name)
            if isinstance(sig, dict) and sig.get("age_seconds") is not None:
                age_s = int(sig["age_seconds"])
                mapped_sched = sched_by_key.get(loop_to_sched.get(lk_name, ""))
                # 1 saatten (>3600s) eski terk edilmis legacy log dosyasi, karsiligi olan OpenCode otomasyonu active ise sahte P1 uretmez;
                # taze (<3600s) kopan aktif detached loop ise yine P1 olarak yakalanir!
                if mapped_sched and mapped_sched.get("opencode_status") == "active" and age_s > 3600:
                    continue
                if age_s > max_age_s:
                    stale_loops.append({"loop": lk_name, "age_seconds": sig["age_seconds"], "sla_seconds": max_age_s})
    if stale_loops:
        issues.append(
            {
                "severity": "P1",
                "code": "stale_detached_loop",
                "message": "Donmus/bayat arka plan donguleri: "
                + ", ".join(f"{x['loop']} ({x['age_seconds']}s > {x['sla_seconds']}s)" for x in stale_loops),
                "loops": stale_loops,
            }
        )

    # Browse relay flap / eval-timeout serisi tespiti (Komple Paket #1 & #7)
    bridge_flap_streak = 0
    bridge_log_p = config.ROOT / "logs" / "bridge-dongu.log"
    if bridge_log_p.exists():
        try:
            tail_b = [ln for ln in bridge_log_p.read_text(encoding="utf-8", errors="ignore").splitlines() if "skip=" in ln][-5:]
            for ln in reversed(tail_b):
                if any(k in ln for k in ("skip=browser_disconnected", "skip=eval_error", "skip=no_wa_tab")):
                    bridge_flap_streak += 1
                else:
                    break
        except Exception:
            pass
    if bridge_flap_streak >= 3 and not g["paused"]:
        issues.append(
            {
                "severity": "P1",
                "code": "browse_relay_flap_streak",
                "message": f"Kopru son {bridge_flap_streak} turdur ardisik relay/eval kopmasi yasiyor (yeni sekme acilmiyor; Koordinator incelemeli)",
                "streak": bridge_flap_streak,
            }
        )

    # Outbox & Komut kanali SLA denetimi (Komple Paket #1 + Round 3 Madde 6 erken P0/P1 esikleri)
    from . import comptia as comptia_mod

    outbox_sla = comptia_mod.outbox_sla_stats(
        now=now, paused=bool(g.get("paused")), resumed_at=db.get_state(conn, "resumed_at", None)
    )
    if not g["paused"] and (
        outbox_sla.get("critical_breach")
        or outbox_sla.get("command_sla_breach")
        or outbox_sla.get("alerts_sla_breach")
        or outbox_sla.get("outbox_stalled")
    ):
        ob_sev = "P0" if outbox_sla.get("critical_breach") else "P1"
        crit_txt = ", ".join(
            f"{x['channel']}={x['oldest_minutes']}dk"
            for x in (outbox_sla.get("critical_channels") or outbox_sla.get("warn_channels") or [])
        )
        issues.append(
            {
                "severity": ob_sev,
                "code": "outbox_command_sla_breach",
                "message": (
                    f"Outbox/Komut bekleme SLA ihlali ({ob_sev}): outbox={outbox_sla['outbox_total']} "
                    f"(en eski {outbox_sla['max_outbox_minutes']} dk; {crit_txt}), cevapsiz komut={outbox_sla['inbox_unanswered']}"
                ),
                "outbox_sla": outbox_sla,
            }
        )

    # Round 4 D1: Sessiz outbox veri kaybi denetimi (ack olmadan dusen kritik mesajlar -> P0 alarm!)
    outbox_integrity = comptia_mod.outbox_integrity_audit()
    if not outbox_integrity.get("ok"):
        issues.append(
            {
                "severity": "P0",
                "code": "silent_outbox_data_loss",
                "message": (
                    f"Sessiz outbox veri kaybi tespit edildi: {outbox_integrity['lost_messages_count']} mesaj "
                    "basarili ack kaydi olmadan kuyruktan kayboldu (logs/outbox-delivery-ledger.jsonl inceleyin)."
                ),
                "outbox_integrity": outbox_integrity,
            }
        )

    channel_disc = comptia_mod.channel_discipline_audit()

    # Round 4 C1: Join kadansi vs 300sn guard cakismasi + aktif konu
    from . import tab_lease as tab_lease_mod_c1, topics as topics_mod

    cadence_audit = tab_lease_mod_c1.lease_cadence_audit(conn)
    if cadence_audit.get("cadence_clash") and not g["paused"]:
        issues.append(
            {
                "severity": "P2",
                "code": "join_cadence_clash",
                "message": cadence_audit["recommendation"],
                "cadence_audit": cadence_audit,
            }
        )
    active_topic_slug = topics_mod.get_active_topic(conn)["slug"]

    # Round 3 Madde 6 + Round 7 Madde 4: Erken Sayac Donmasi / Join Attempt Stall tespiti (30 dk P1, 60 dk P0)
    # Semantik: Ana olcut 'last_attempt_at' (son gercek WA katilim denemesi) olarak KORUNUR; yalniz 'son tur'
    # bazina gecmek sonsuz defer/hata dongusunu sessizce gizler. Kuyruk esigi ise ham pendingCheck yerine aktif
    # filtreye (tr_only_join + cooldown) uyan gercek 'eligible_candidates' sayisina bakar.
    from . import priority as _prio_js

    _qcfg = _prio_js._cfg()
    _tr_only_join = bool(_qcfg.get("tr_only_join", False))
    _elig_list = _prio_js.select_candidates(
        conn, cooldowns=core._active_cooldowns(conn, now), limit=50
    )
    eligible_cnt = len(_elig_list)
    pending_cnt = int((g.get("counts") or {}).get("pendingCheck") or 0)
    last_att_dt = config.parse_iso(g.get("last_attempt_at")) if g.get("last_attempt_at") else None
    last_jrun_row = conn.execute(
        "SELECT started_at, ended_at, status FROM agent_runs WHERE agent='join' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    last_jrun_at = (
        (last_jrun_row["ended_at"] or last_jrun_row["started_at"])
        if last_jrun_row
        else None
    )
    last_jrun_dt = config.parse_iso(last_jrun_at) if last_jrun_at else None
    mins_since_jrun = (
        round(max(0.0, (now - last_jrun_dt).total_seconds() / 60.0), 1)
        if last_jrun_dt
        else None
    )
    cutoff_1h = (now - timedelta(hours=1)).isoformat(timespec="seconds")
    recent_defers_1h = int(
        conn.execute(
            "SELECT COUNT(*) c FROM events WHERE type='defer' AND ts>=?", (cutoff_1h,)
        ).fetchone()["c"]
        or 0
    )
    join_stall = {
        "stalled": False,
        "minutes_since_attempt": None,
        "severity": None,
        "tr_only_join": _tr_only_join,
        "eligible_candidates": eligible_cnt,
        "raw_pending_check": pending_cnt,
        "last_attempt_at": g.get("last_attempt_at"),
        "last_join_run_at": last_jrun_at,
        "minutes_since_join_run": mins_since_jrun,
        "recent_defers_1h": recent_defers_1h,
        "stall_cause": None,
        "suppressed_reason": None,
        "metric_basis": "last_attempt_at_with_eligible_gate",
    }
    if (not g["paused"]) and (not g["stop_active"]) and int(g.get("cap_remaining") or 0) > 0 and last_att_dt:
        mins_since_att = round(max(0.0, (now - last_att_dt).total_seconds() / 60.0), 1)
        join_stall["minutes_since_attempt"] = mins_since_att
        if eligible_cnt == 0:
            if pending_cnt > 0:
                join_stall["suppressed_reason"] = (
                    "no_eligible_tr_candidates"
                    if _tr_only_join
                    else "no_eligible_candidates_after_cooldown"
                )
        elif mins_since_att >= 30.0:
            js_sev = "P0" if mins_since_att >= 60.0 else "P1"
            if mins_since_jrun is not None and mins_since_jrun <= 15.0:
                cause = "defer_loop" if recent_defers_1h >= 2 else "join_runs_without_attempt"
            else:
                cause = "join_cron_idle"
            join_stall.update(
                {
                    "stalled": True,
                    "severity": js_sev,
                    "stall_cause": cause,
                }
            )
            issues.append(
                {
                    "severity": js_sev,
                    "code": "join_attempt_stall",
                    "message": (
                        f"Join sayac donmasi ({js_sev}, sebep={cause}): kuyrukta {eligible_cnt} uygun"
                        f"{' TR' if _tr_only_join else ''} aday (ham={pending_cnt}) ve {g.get('cap_remaining')} cap varken "
                        f"son {mins_since_att} dk'dir hic yeni katilim denemesi yapilmadi "
                        f"(son_deneme={g.get('last_attempt_at')}, son_tur={mins_since_jrun} dk, defer_1s={recent_defers_1h})."
                    ),
                    "join_stall": join_stall,
                }
            )

    # Round 3 Madde 3 & 8: MCP bayat baglanti epoch kontrolu + arastirma backpressure ozeti
    mcp_health = None
    try:
        from . import mcp_server as mcp_mod

        mcp_health = mcp_mod.mcp_health_report(include_processes=False)
        if mcp_health.get("stale_mcp_connection"):
            be = int(mcp_health.get("boot_epoch") or 0)
            ce = int(mcp_health.get("current_epoch") or 0)
            code_chg = bool(mcp_health.get("code_changed_since_start"))
            # Round-22 F10: esit epochta asla "35 < 35" sahte metni uretme!
            if ce > be:
                mcp_msg = (
                    f"Bu surec eski MCP neslinde calisiyor (boot_epoch={be} < current_epoch={ce}); "
                    "reload-mcp.ps1 veya oturum yenilemesi gerekli."
                )
            elif code_chg:
                mcp_msg = (
                    f"Diskteki Python kodu MCP basladiktan sonra degisti "
                    f"(epoch={be}=={ce}, code_changed_since_start=true); reload-mcp.ps1 onerilir."
                )
            else:
                mcp_msg = None
            if mcp_msg:
                issues.append(
                    {
                        "severity": "P1" if ce > be else "P2",
                        "code": "stale_mcp_connection",
                        "message": mcp_msg,
                        "mcp_health": mcp_health,
                    }
                )
    except Exception:
        mcp_health = None

    research_bp = None
    try:
        from . import efficiency as eff_mod

        research_bp = eff_mod.research_backpressure_status(conn)
        if research_bp.get("throttled") and not g["paused"]:
            issues.append(
                {
                    "severity": "P2",
                    "code": "research_backpressure_active",
                    "message": (
                        f"Arastirma geri-basinci ({'; '.join(research_bp.get('reasons') or [])}): "
                        f"token israfini onlemek icin eszamanli arastirmayi {research_bp['recommended_concurrency']} ajana dusurun."
                    ),
                    "backpressure": research_bp,
                }
            )
    except Exception:
        research_bp = None

    # Sohbet gunlugu APPEND-ONLY butunluk + imza uyum kontrolu (Komple Paket #1 + Round 5 Madde 5)
    from . import agent_bus as agent_bus_mod

    chat_integrity = agent_bus_mod.verify_chat_integrity()
    sig_audit = agent_bus_mod.signature_compliance_audit(limit=80)
    if not chat_integrity.get("ok"):
        issues.append(
            {
                "severity": "P0",
                "code": "chat_log_integrity_violation",
                "message": (
                    f"opencode-ici-sohbet.md butunluk bozuldu (truncated={chat_integrity['truncated']}, "
                    f"eksik_bus_satir={chat_integrity['missing_bus_lines']}) — wa.ps1 watchdog --heal ile otomatik onarilabilir"
                ),
                "integrity": chat_integrity,
            }
        )

    # Round 5 Madde 1: Denetci <-> Supervizor karsilikli izleme sagligi (ortak-mod kor noktasi kontrolu)
    aud_sched = next((s for s in sched_rows if s.get("key") == "auditor"), None)
    sup_loop = next((lp for lp in (loop_info.get("loops") or []) if lp.get("name") == "supervisor"), None)
    mutual_watch = {
        "auditor_health": (aud_sched or {}).get("health", "unknown"),
        "supervisor_alive": bool(sup_loop and sup_loop.get("alive")),
        "independent_probe_cmd": "powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\\independent-probe.ps1",
        "both_blind": bool((aud_sched or {}).get("health") != "ok" and not (sup_loop and sup_loop.get("alive"))),
        "signature_compliance_pct": sig_audit.get("compliance_pct", 100.0),
    }

    # Yerel Web Panel saglik kontrolu (Komple Paket #8)
    web_port = int((cfg.get("web") or {}).get("port", 8765))
    web_panel_ok = _port_open("127.0.0.1", web_port, timeout=0.4)
    if not web_panel_ok:
        issues.append(
            {
                "severity": "P2",
                "code": "web_panel_unreachable",
                "message": f"Yerel Web Panel (127.0.0.1:{web_port}) yanit vermiyor (scripts\\web-start.ps1)",
            }
        )

    # Round 6 Ku3: Sentinel HEAD tazelik uyarisi
    try:
        from . import doctor as doc_mod

        sf = doc_mod.check_sentinel_freshness()
        if not sf.get("ok") and sf.get("reason") == "sentinel_behind_head":
            issues.append(
                {
                    "severity": "P2",
                    "code": "sentinel_behind_head",
                    "message": f"logs/antigravity-done.json HEAD gerisinde (head={sf.get('head')} vs sentinel={sf.get('sentinel_last_commit')}); scripts\\update-sentinel.ps1 calistirin.",
                }
            )
    except Exception:
        pass

    # Kuyruk yasi (F2) ve kalici gecersiz sayisi (F1)
    from . import priority

    q_age = priority.queue_age_stats(conn, now=now)
    if q_age.get("alarm"):
        issues.append(
            {
                "severity": "P2",
                "code": "pending_queue_aging",
                "message": (
                    f"Kuyruk yaslanma riski: {q_age['age_gt_risk']}/{q_age['total']} kod >={int(q_age['expire_risk_days'])}g, "
                    f"en eski {q_age['oldest_days']} gun (medyan {q_age['median_days']}g)"
                ),
                "queue_age": q_age,
            }
        )
    perm_inv = int(
        conn.execute(
            "SELECT COUNT(*) c FROM groups WHERE status='unchecked' AND validated_at IS NOT NULL AND validated_at<>''"
        ).fetchone()["c"]
        or 0
    )

    # Backup tazeligi
    bdir = config.ROOT / "data" / "backups"
    last_backup_age_h = None
    if bdir.exists():
        bfiles = sorted(
            bdir.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        if bfiles:
            from datetime import datetime

            bdt = datetime.fromtimestamp(bfiles[0].stat().st_mtime, tz=config.TZ)
            last_backup_age_h = round((now - bdt).total_seconds() / 3600.0, 1)
    if last_backup_age_h is None or last_backup_age_h > 36:
        issues.append(
            {
                "severity": "P2",
                "code": "backup_stale",
                "message": "Son 36 saatte SQLite yedegi yok (wa.ps1 backup)",
            }
        )

    # wa-join sekme kilidi & sapma ozeti (Bolum 5c)
    from . import tab_lease as tab_lease_mod

    tl = tab_lease_mod.status(conn)
    if (tl.get("baseline") or {}).get("qr_required"):
        issues.append(
            {
                "severity": "P1",
                "code": "wa_qr_required",
                "message": "WhatsApp Web QR girisi bekleniyor (wa-join sekmesi login ekraninda)",
            }
        )

    has_p0 = any(i["severity"] == "P0" for i in issues)
    has_p1 = any(i["severity"] == "P1" for i in issues)
    overall = "critical" if has_p0 else ("warn" if has_p1 else "ok")
    return {
        "ok": overall == "ok",
        "overall": overall,
        "now": now_s,
        "paused": g["paused"],
        "stop_active": g["stop_active"],
        "grace_active": grace_active,
        "browse_relay_ok": relay_ok,
        "browse_health": browse_hlth,
        "browse_flap_streak": bridge_flap_streak,
        "web_panel_ok": web_panel_ok,
        "outbox_sla": outbox_sla,
        "outbox_integrity": outbox_integrity,
        "channel_discipline": channel_disc,
        "cadence_audit": cadence_audit,
        "active_topic": active_topic_slug,
        "join_stall": join_stall,
        "mcp_health": mcp_health,
        "research_backpressure": research_bp,
        "chat_integrity": chat_integrity,
        "signature_compliance": sig_audit,
        "mutual_watch": mutual_watch,
        "stale_detached_loops": stale_loops,
        "active_alarms": agent_bus_mod.read_active_alarms(limit=10),
        "opencode_cli": str(opencode_client.find_opencode_cli() or ""),
        "opencode_db_ok": bool(aut_info.get("ok")),
        "last_backup_age_hours": last_backup_age_h,
        "orphan_runs_count": len(orphan_runs),
        "queue_age": q_age,
        "permanent_invalid_count": perm_inv,
        "rebind_required": bool(split_brain_paused or path_mismatches),
        "opencode_automations_resumed": False if split_brain_paused else True,
        "detached_loops_active": detached_active,
        "detached_loops": loop_info,
        "open_circuits": open_circuits,
        "tab_lease": tl,
        "honesty_note": (
            "OpenCode otomasyonlari 'paused' durumda (resume EDILMEDI — opencode.db salt-okunur); "
            + (
                "ancak harici detached donguler son 10 dk icinde aktif gozlemlendi."
                if detached_active
                else "aktif detached dongu de gozlemlenmedi."
            )
            if split_brain_paused
            else "OpenCode otomasyonlari aktif."
        ),
        "issues": issues,
        "schedules": sched_rows,
        "validate_alarm": val_alarm,
    }


_REARM_PROMPTS = {
    "validate": (
        "[WATCHDOG RE-ARM] Kisa dogrulama turu: "
        '& "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\wa.ps1" agent claim validate --task "watchdog re-arm" -> '
        "validate-inbox -> validate --all -> agent finish validate --status done"
    ),
    "report": (
        "[WATCHDOG RE-ARM] Rapor yenileme: "
        '& "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\wa.ps1" agent claim report --task "watchdog re-arm" -> '
        "report --write --history -> agent finish report --status done"
    ),
    "join": (
        "[WATCHDOG RE-ARM] Join turu kontrolu: "
        '& "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\wa.ps1" claim (claimed:false ise tek satirla dur; '
        "claimed:true ise RUNBOOK-STAGING.md / browser/join_flow.js ile tek kod dene, result.json + apply)."
    ),
    "research": (
        "[WATCHDOG RE-ARM] Arastirma koordinatoru: "
        '& "C:\\COMPUTERUSEAGENT\\whatsapp-groups\\scripts\\wa.ps1" agents next-research ile musait paket al ve baslat.'
    ),
}


def heal(conn, rearm=False, targets=None):
    """Bayat kilitleri/sahipsiz calismalari/tab_lease/circuit/sohbet butunlugunu otomatik onar; rearm=True ise durt."""
    reaped = agents.reap_expired(conn)

    # Komple Paket #2 self-recovery: (a) suresi dolmus wa_tab_lease temizle, (b) sogumasi bitmis devre kesicileri kapat, (c) sohbet kaybini onar
    self_recovery = {
        "expired_tab_lease_cleared": False,
        "circuits_reopened": [],
        "chat_lines_restored": 0,
        "browse_relay_restarted": False,
    }
    now = config.now()
    try:
        from . import tab_lease as tab_lease_mod

        cur_tl = db.get_state(conn, tab_lease_mod.LEASE_KEY, None)
        if isinstance(cur_tl, dict) and tab_lease_mod._expired(cur_tl, now):
            db.set_state(conn, tab_lease_mod.LEASE_KEY, None)
            self_recovery["expired_tab_lease_cleared"] = True
    except Exception:
        pass
    try:
        cb_map = db.get_state(conn, "circuit_breaker", {}) or {}
        if isinstance(cb_map, dict):
            changed_cb = False
            for aname in list(cb_map.keys()):
                entry = cb_map.get(aname) or {}
                until = config.parse_iso(entry.get("open_until"))
                if until and until <= now:
                    cb_map.pop(aname, None)
                    self_recovery["circuits_reopened"].append(aname)
                    changed_cb = True
            if changed_cb:
                db.set_state(conn, "circuit_breaker", cb_map)
    except Exception:
        pass
    try:
        from . import agent_bus as agent_bus_mod

        integ = agent_bus_mod.verify_chat_integrity()
        if not integ.get("ok"):
            rec = agent_bus_mod.recover_chat_log(dry_run=False)
            self_recovery["chat_lines_restored"] = int(rec.get("restored_count") or 0)
    except Exception:
        pass
    try:
        from . import browse_health as browse_health_mod

        bh = browse_health_mod.check_relay_health(port=19988, run_cli_status=False, now=now)
        if bh.get("state") in ("zombie_half_open", "extension_disconnected_long", "relay_down"):
            browse_health_mod.notify_auditor_if_unhealthy(conn, bh, cooldown_minutes=15)
        if os.environ.get("HAJJBOT_DISABLE_LIVE_BROWSE_HEAL") != "1":
            if bh.get("state") in ("zombie_half_open", "extension_disconnected_long"):
                bheal = browse_health_mod.heal_relay(conn=conn, cooldown_seconds=300, force=False, smoke_test=False)
                self_recovery["browse_relay_restarted"] = bool(bheal.get("restarted"))
    except Exception:
        pass

    try:
        from . import reconcile as rec_mod

        rec_auto = rec_mod.auto_reconcile_if_snapshot_changed(conn)
        if rec_auto.get("ran"):
            self_recovery["snapshot_reconciled_marked"] = int(rec_auto.get("marked_count") or 0)
    except Exception:
        pass
    try:
        from . import maintenance as maint_mod

        ev_p = config.rel_path("events")
        ev_max = int((config.CONFIG.get("maintenance") or {}).get("log_max_bytes", 2097152))
        if ev_p.exists() and ev_p.stat().st_size >= int(ev_max * 0.95):
            rot = maint_mod.rotate_logs(max_bytes=ev_max)
            self_recovery["logs_auto_rotated"] = len(rot.get("rotated") or [])
    except Exception:
        pass

    status_before = check_health(conn)
    nudged = []
    skipped = []
    if rearm and not status_before["paused"]:
        allowed = set(targets) if targets else None
        for s in status_before["schedules"]:
            key = s["key"]
            if allowed and key not in allowed:
                continue
            if s["health"] not in ("critical", "warn"):
                continue
            if key not in _REARM_PROMPTS:
                skipped.append({"key": key, "why": "no_rearm_prompt"})
                continue
            sid = s.get("session")
            if not sid:
                skipped.append({"key": key, "why": "no_session"})
                continue
            if s.get("agent_status") == "running":
                skipped.append({"key": key, "why": "already_running"})
                continue
            res = opencode_client.nudge_session(
                sid, _REARM_PROMPTS[key], cwd=config.ROOT
            )
            nudged.append({"key": key, "session": sid, **res})
    now_s = config.now_iso()
    core.event(
        conn,
        "watchdog_heal",
        f"Watchdog heal: locks={len(reaped['locks_cleared'])} runs={reaped['runs_closed']} nudged={len(nudged)}",
        {"reaped": reaped, "nudged": nudged, "skipped": skipped},
    )
    conn.commit()
    health_after = check_health(conn)
    return {
        "ok": True,
        "now": now_s,
        "overall": health_after["overall"],
        "orphan_runs_count": health_after["orphan_runs_count"],
        "paused": health_after["paused"],
        "issues": health_after["issues"],
        "reaped": reaped,
        "self_recovery": self_recovery,
        "nudged": nudged,
        "skipped": skipped,
        "opencode_automations_resumed": health_after["opencode_automations_resumed"],
        "honesty_note": (
            "Watchdog --rearm resmi OpenCode HttpApi (POST /api/session/{id}/prompt) ile oturumlara durtme gonderdi; "
            "paused kalan otomasyonlari unpause etmek icin `wa.ps1 control-plane automation <key> --action resume` "
            "veya `POST /api/control-plane/automation` kullanin (opencode.db salt-okunur korunur)."
            if not health_after["opencode_automations_resumed"]
            else "OpenCode otomasyonlari aktif; heal bayat kilit/orphan taramasi tamamlandi."
        ),
        "health": health_after,
    }
