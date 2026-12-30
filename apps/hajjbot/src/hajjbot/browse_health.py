# -*- coding: utf-8 -*-
"""OpenCode Browse role & eklenti yari-acik (zombie) WebSocket tespiti ve guvenli onarim (v2.14.1).

Kok neden (2026-12-22 10:39-11:05 canli teshis):
- browse.exe 0.5.1 (127.0.0.1:19988) bazen Chrome eklentisinin WebSocket kanali sessizce koptugunda
  `extension.close` uretmez; `status`/`tabs list` hala `extension.connected=true` ve bayat sekme listesi donerken
  tum target olusturma (`tabs new`, `navigate`) ve `tabs close`/`eval` cagrilari ms=0'da
  `error="browse extension is not connected"` ile kirilir.
- Cozum: `relay.log` icinde son `extension.connected` olayindan sonra `ms=0 error="...browse extension is not connected..."`
  veya `create.attach-failed` birikimini tespit eder; `browse.exe restart` ile YALNIZ roleyi yeniden baslatir
  (mevcut Chrome/WhatsApp sekmelerine ASLA dokunmaz, yeni WA sekmesi ACMAZ, WA sekmesini YENILEMEZ).
"""

import json
import os
import re
import shutil
import socket
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, core, db

_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)\s+(.*)$")
_GEN_RE = re.compile(r"\bgeneration=(\d+)\b")
_PID_RE = re.compile(r"\bpid=(\d+)\b")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_browse_exe():
    cand = Path.home() / ".local" / "bin" / "browse.exe"
    if cand.is_file():
        return cand
    found = shutil.which("browse") or shutil.which("browse.exe")
    return Path(found) if found else None


def find_relay_log():
    p = Path.home() / ".local" / "state" / "browse" / "logs" / "relay.log"
    return p if p.is_file() else None


def _parse_utc(ts_str):
    try:
        s = ts_str.rstrip("Z")
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _port_open(host="127.0.0.1", port=19988, timeout=0.6):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, int(port)))
        s.close()
        return True
    except Exception:
        return False


def analyze_relay_log(log_path=None, window_seconds=300, now=None, tail_lines=160):
    """relay.log son satirlarini analiz eder: yari-acik zombi WebSocket (status=connected ama ms=0 not connected) tespiti."""
    p = Path(log_path) if log_path is not None else find_relay_log()
    if p is None or not p.exists():
        return {
            "log_exists": False,
            "log_path": str(p) if p else "",
            "zombie_half_open": False,
            "ms0_not_connected_since_connect": 0,
            "attach_failed_since_connect": 0,
            "disconnects_30m": 0,
            "last_connected_at": None,
            "last_generation": None,
            "last_relay_pid": None,
            "last_error": None,
        }

    now_utc = (now.astimezone(timezone.utc) if now else datetime.now(timezone.utc))
    win_cutoff = now_utc - timedelta(seconds=float(window_seconds))
    disc_cutoff = now_utc - timedelta(minutes=30)

    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-int(tail_lines) :]
    except Exception as e:
        return {
            "log_exists": True,
            "log_path": str(p),
            "parse_error": str(e)[:120],
            "zombie_half_open": False,
            "ms0_not_connected_since_connect": 0,
            "attach_failed_since_connect": 0,
            "disconnects_30m": 0,
        }

    last_conn_dt = None
    last_conn_iso = None
    last_close_dt = None
    last_close_iso = None
    last_gen = None
    last_pid = None
    disconnects_30m = 0

    parsed = []
    for ln in lines:
        m = _TS_RE.match(ln.strip())
        if not m:
            continue
        dt = _parse_utc(m.group(1))
        rest = m.group(2)
        if not dt:
            continue
        parsed.append((dt, m.group(1), rest))
        if rest.startswith("relay.ready "):
            pm = _PID_RE.search(rest)
            if pm:
                last_pid = int(pm.group(1))
        elif rest.startswith("extension.connected "):
            last_conn_dt = dt
            last_conn_iso = m.group(1)
            gm = _GEN_RE.search(rest)
            if gm:
                last_gen = int(gm.group(1))
        elif rest.startswith("extension.close"):
            last_close_dt = dt
            last_close_iso = m.group(1)
            if dt >= disc_cutoff:
                disconnects_30m += 1

    ms0_err_cnt = 0
    attach_fail_cnt = 0
    last_error = None
    for dt, ts_s, rest in parsed:
        if last_conn_dt and dt <= last_conn_dt:
            continue
        if dt < win_cutoff:
            continue
        if "browse extension is not connected" in rest and ("ms=0" in rest or "ms=1" in rest or "tool.error" in rest):
            ms0_err_cnt += 1
            last_error = f"{ts_s} {rest[:140]}"
        if rest.startswith("create.attach-failed"):
            attach_fail_cnt += 1
            last_error = f"{ts_s} {rest[:140]}"

    closed_after_connect = bool(last_close_dt and (not last_conn_dt or last_close_dt > last_conn_dt))
    closed_seconds_ago = round((now_utc - last_close_dt).total_seconds(), 1) if closed_after_connect else None
    disconnected_long = bool(closed_after_connect and closed_seconds_ago is not None and closed_seconds_ago >= 45.0)
    # Son extension.connected sonrasinda >=3 adet ms=0 'browse extension is not connected' veya attach-failed -> yari-acik zombi!
    zombie = bool((not closed_after_connect) and (ms0_err_cnt >= 3 or (ms0_err_cnt >= 1 and attach_fail_cnt >= 1)))
    return {
        "log_exists": True,
        "log_path": str(p),
        "zombie_half_open": zombie,
        "extension_closed_after_connect": closed_after_connect,
        "extension_disconnected_long": disconnected_long,
        "last_close_at": last_close_iso,
        "closed_seconds_ago": closed_seconds_ago,
        "ms0_not_connected_since_connect": ms0_err_cnt,
        "attach_failed_since_connect": attach_fail_cnt,
        "disconnects_30m": disconnects_30m,
        "last_connected_at": last_conn_iso,
        "last_generation": last_gen,
        "last_relay_pid": last_pid,
        "last_error": last_error,
    }


def _read_wa_join_tab_from_relay_state(port=19988):
    """Relay yerel tabs.json dosyasindan ek subprocess acmadan wa-join sekme tutamacini okur."""
    try:
        p = Path.home() / ".local" / "share" / "browse" / "relays" / str(port) / "tabs.json"
        if not p.is_file():
            return None
        d = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
        for t in (d.get("tabs") or []):
            if isinstance(t, dict) and (t.get("id") == "wa-join" or t.get("group") == "wa-join"):
                return t.get("id") or t.get("tab")
    except Exception:
        pass
    return None


def probe_target_lifecycle(browse_exe=None, timeout_sec=20, window_of=None):
    """Guvenli target olusturma+kapatma testi (YALNIZ about:blank; mevcut pencereyi kullanir, WA sekmelerine dokunmaz!).
    Round 8: tabs.json uzerinden 0 ek subprocess ile windowOf='wa-join' + finally grup temizligi."""
    exe = Path(browse_exe) if browse_exe else find_browse_exe()
    if not exe or not exe.exists():
        return {"ok": False, "reason": "browse_exe_not_found"}
    t0 = time.monotonic()
    tid = None
    try:
        eff_win = window_of if window_of is not None else _read_wa_join_tab_from_relay_state()
        new_payload = {
            "action": "new",
            "url": "about:blank",
            "group": "browse-doctor-probe",
        }
        if eff_win:
            new_payload["windowOf"] = eff_win
        rn = subprocess.run(
            [str(exe), "tabs", "--json", json.dumps(new_payload, ensure_ascii=False)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=int(timeout_sec),
            creationflags=_NO_WINDOW,
        )
        create_ms = int((time.monotonic() - t0) * 1000)
        raw_out = (rn.stdout or "").strip()
        raw_err = (rn.stderr or "").strip()
        if rn.returncode != 0 or not raw_out.startswith("{"):
            return {
                "ok": False,
                "reason": "tabs_new_failed",
                "create_ms": create_ms,
                "error": (raw_err or raw_out or f"rc={rn.returncode}")[:180],
            }
        obj = json.loads(raw_out)
        tid = obj.get("tab")
        if not tid:
            return {"ok": False, "reason": "no_tab_id_returned", "create_ms": create_ms}
        t1 = time.monotonic()
        rc = subprocess.run(
            [str(exe), "tabs", "--action", "close", "--tab", str(tid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=int(timeout_sec),
            creationflags=_NO_WINDOW,
        )
        close_ms = int((time.monotonic() - t1) * 1000)
        if rc.returncode == 0:
            tid = None
        return {
            "ok": rc.returncode == 0,
            "reason": "ok" if rc.returncode == 0 else "tabs_close_failed",
            "tab_created": obj.get("tab"),
            "tab_closed": rc.returncode == 0,
            "reused_wa_window": "windowOf" in new_payload,
            "create_ms": create_ms,
            "close_ms": close_ms,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "reason": "probe_timeout",
            "create_ms": int((time.monotonic() - t0) * 1000),
            "error": f"tabs new {timeout_sec}s icinde yanit vermedi",
        }
    except Exception as e:
        return {"ok": False, "reason": "probe_exception", "error": str(e)[:180]}
    finally:
        # Guvenlik agi: yarim kalmis browse-doctor-probe about:blank sekmesi asla birakilmaz!
        if tid is not None:
            try:
                subprocess.run(
                    [str(exe), "tabs", "--action", "close", "--group", "browse-doctor-probe"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=_NO_WINDOW,
                )
            except Exception:
                pass


def notify_auditor_if_unhealthy(conn, health, probe=None, cooldown_minutes=15):
    """Browse role/eklenti bozuksa Denetci/Koordinatore M2 baskilamali P0/P1 alarm gonderir (Round 3 Madde 1)."""
    if conn is None or not isinstance(health, dict):
        return None
    st = health.get("state")
    probe_bad = isinstance(probe, dict) and (probe.get("ok") is False)
    if st == "healthy" and not probe_bad:
        return None
    from . import agent_bus

    sev = "P0" if (st in ("zombie_half_open", "relay_down") or probe_bad) else "P1"
    ev_parts = [f"state={st}"]
    if probe_bad:
        ev_parts.append(f"probe={probe.get('reason')}:{probe.get('error') or ''}")
    log_d = health.get("log") or {}
    if log_d.get("ms0_not_connected_since_connect"):
        ev_parts.append(f"ms0_err={log_d['ms0_not_connected_since_connect']}")
    if health.get("active_targets") is not None:
        ev_parts.append(f"targets={health['active_targets']}")
    return agent_bus.route_alarm(
        conn,
        source_role="DENETCI",
        source_session_id="ses_d63a02f6effeU79vfp0SCCxItY",
        title=f"Browse extension/target arizasi ({st if st != 'healthy' else 'probe_failed'})",
        evidence="; ".join(ev_parts)[:240],
        recommendation="scripts\\browse-doctor.ps1 -Heal -Smoke ile YALNIZ browse.exe rolesini yenileyin (WA sekmelerine dokunulmaz).",
        severity=sev,
        cooldown_minutes=int(cooldown_minutes or 15),
        nudge_coordinator=False,
        queue_wa_alert=(sev == "P0"),
    )


_RELAY_HEALTH_CACHE = {}


def check_relay_health(relay_log_path=None, port=19988, run_cli_status=False, run_probe=False, now=None, use_cache=True):
    """Browse role portu + relay.log yari-acik zombi analizi + opsiyonel status/target probe (R19-D2: 2sn hizli onbellek)."""
    can_cache = bool(use_cache and relay_log_path is None and now is None and not run_probe)
    ck = (int(port), bool(run_cli_status))
    if can_cache:
        hit = _RELAY_HEALTH_CACHE.get(ck)
        if hit and (time.monotonic() - hit[0]) <= 2.5:
            return dict(hit[1], cached=True)
    port_up = _port_open("127.0.0.1", port)
    log_info = analyze_relay_log(log_path=relay_log_path, now=now)
    cli_status = None
    ext_connected = None
    active_targets = None
    if run_cli_status and port_up:
        exe = find_browse_exe()
        if exe:
            try:
                r = subprocess.run(
                    [str(exe), "status", "--json"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=6,
                    creationflags=_NO_WINDOW,
                )
                if r.returncode == 0 and r.stdout.strip().startswith("{"):
                    cli_status = json.loads(r.stdout)
                    ext = cli_status.get("extension") or {}
                    ext_connected = bool(ext.get("connected"))
                    active_targets = int(ext.get("activeTargets") or 0)
            except Exception:
                pass

    probe_res = None
    if run_probe and port_up:
        probe_res = probe_target_lifecycle()

    if not port_up:
        state = "relay_down"
    elif log_info.get("zombie_half_open") or (isinstance(probe_res, dict) and probe_res.get("ok") is False):
        state = "zombie_half_open"
    elif ext_connected is False:
        state = "extension_disconnected_long" if log_info.get("extension_disconnected_long") else "extension_disconnected"
    elif ext_connected is None and log_info.get("extension_disconnected_long"):
        state = "extension_disconnected_long"
    else:
        state = "healthy"

    target_storm = bool(active_targets is not None and active_targets >= 6)
    res = {
        "ok": state == "healthy",
        "state": state,
        "port_open": port_up,
        "port": int(port),
        "extension_connected": ext_connected,
        "active_targets": active_targets,
        "target_storm": target_storm,
        "probe": probe_res,
        "browse_exe": str(find_browse_exe() or ""),
        "log": log_info,
    }
    res["recovery_plan"] = build_recovery_plan(res)
    if relay_log_path is None and now is None and not run_probe:
        _RELAY_HEALTH_CACHE[ck] = (time.monotonic(), dict(res))
    return res


def build_recovery_plan(health):
    """Round 4 B2: 3 kademeli guvenli kurtarma proseduru (otomatik vs koordinator vs kullanici onayli)."""
    st = (health or {}).get("state") or "unknown"
    storm = bool((health or {}).get("target_storm"))
    if st == "healthy" and not storm:
        return {
            "tier": 0,
            "action": "none",
            "auto_executable": False,
            "requires_user_approval": False,
            "steps": ["Browse role ve Chrome eklentisi saglikli; islem gerekmiyor."],
        }
    if st in ("zombie_half_open", "extension_disconnected_long", "relay_down"):
        return {
            "tier": 1,
            "action": "restart_browse_relay_only",
            "auto_executable": True,
            "requires_user_approval": False,
            "command": "scripts\\browse-doctor.ps1 -Heal -Smoke",
            "wa_tab_safe": True,
            "steps": [
                "Tier 1 (otomatik, 0 WA etkisi): browse.exe restart (yalniz yerel role yenilenir, WA sekmesine dokunulmaz).",
                "Tier 1 basarisizsa -> Tier 2 (Koordinator): acik non-WA arastirma sekmelerini kapat ve Chrome eklentisini (mfnicocicmmlkpjnaffgihfjhdgjkdjg) yenile.",
                "Tier 2 de basarisizsa -> Tier 3 (KULLANICI ONAYI ZORUNLU, ASLA OTOMATIK DEGIL): Chrome tam yeniden baslatma (WA oturumu etkilenebilir).",
            ],
        }
    if storm:
        return {
            "tier": 2,
            "action": "trim_excess_research_tabs",
            "auto_executable": False,
            "requires_user_approval": False,
            "wa_tab_safe": True,
            "steps": [
                f"Tier 2 (Koordinator): active_targets={(health or {}).get('active_targets')} >= 6 CDP firtinasi riski — yalniz research-* sekmelerini kapat, wa-join'e dokunma.",
            ],
        }
    return {
        "tier": 2,
        "action": "wait_or_probe",
        "auto_executable": False,
        "requires_user_approval": False,
        "steps": [
            "Eklenti kisa sureli yeniden baglaniyor (45 sn bekle); surerse scripts\\browse-doctor.ps1 -Probe ile dogrula.",
        ],
    }


def heal_relay(
    conn=None,
    cooldown_seconds=300,
    force=False,
    smoke_test=False,
    relay_log_path=None,
    browse_exe=None,
):
    """Yari-acik zombi veya uzun kopmus browse.exe rolesini cooldown ile guvenle yeniden baslatir (WA sekmelerine dokunmaz!)."""
    before = check_relay_health(relay_log_path=relay_log_path, run_cli_status=True)
    if (not force) and os.environ.get("HAJJBOT_DISABLE_LIVE_BROWSE_HEAL") == "1":
        return {
            "ok": True,
            "restarted": False,
            "reason": "disabled_by_env",
            "before": before,
        }
    if (not force) and before["state"] not in ("zombie_half_open", "relay_down", "extension_disconnected_long"):
        why = "extension_reconnecting_wait" if before["state"] == "extension_disconnected" else "already_healthy"
        return {
            "ok": before["state"] == "healthy",
            "restarted": False,
            "reason": why,
            "before": before,
        }

    own = conn is None
    c = conn or db.connect()
    try:
        db.init_db(c)
        now = config.now()
        last_s = db.get_state(c, "browse_relay_last_heal_at", None)
        last_dt = config.parse_iso(last_s) if last_s else None
        if (not force) and last_dt and (now - last_dt).total_seconds() < float(cooldown_seconds):
            rem = max(1, int(float(cooldown_seconds) - (now - last_dt).total_seconds()))
            return {
                "ok": True,
                "restarted": False,
                "reason": "heal_cooldown",
                "retry_after_seconds": rem,
                "before": before,
            }

        exe = Path(browse_exe) if browse_exe else find_browse_exe()
        if not exe or not exe.exists():
            return {"ok": False, "restarted": False, "reason": "browse_exe_not_found", "before": before}

        r = subprocess.run(
            [str(exe), "restart"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=20,
            creationflags=_NO_WINDOW,
        )
        restart_out = (r.stdout or r.stderr or "").strip()
        # Eklentinin yeni roleye baglanmasi icin kisa bekleme (maks 8 sn)
        after = None
        for _ in range(8):
            time.sleep(1.0)
            after = check_relay_health(relay_log_path=relay_log_path, run_cli_status=True)
            if after["state"] == "healthy" and after.get("extension_connected"):
                break

        smoke = None
        if smoke_test and after and after["state"] == "healthy":
            smoke = probe_target_lifecycle(browse_exe=exe, timeout_sec=12)

        now_s = config.now_iso()
        db.set_state(c, "browse_relay_last_heal_at", now_s)
        core.event(
            c,
            "browse_relay_heal",
            f"Browse role onarildi: {before['state']} -> {(after or {}).get('state')} (pid={(after or {}).get('log', {}).get('last_relay_pid')})",
            {"before_state": before["state"], "after_state": (after or {}).get("state"), "smoke": smoke},
        )
        c.commit()
        return {
            "ok": bool(r.returncode == 0 and after and after["state"] == "healthy"),
            "restarted": True,
            "restart_output": restart_out[:200],
            "before": before,
            "after": after,
            "smoke": smoke,
        }
    finally:
        if own:
            c.close()


def build_wa_keepalive_ping_expr():
    """Round 5 Madde 7: WA sekmesi donmasini onleyen salt-okunur, 0-navigasyon, 0-yenileme DOM saglik pingi."""
    return (
        "(() => {"
        "const pane=!!document.querySelector('#pane-side');"
        "const rows=document.querySelectorAll('#pane-side [role=row], #pane-side [role=listitem]').length;"
        "const qr=!!(document.querySelector('canvas[aria-label*=\"Scan\"],[data-ref],[data-testid=\"qrcode\"]'));"
        "const vis=document.visibilityState||'unknown';"
        "return JSON.stringify({ok:pane&&!qr,pane:pane,rows:rows,qr:qr,visibility:vis,ts:Date.now()});"
        "})()"
    )


def _history_path():
    return config.ROOT / "logs" / "browse-health-history.jsonl"


def record_health_event(stage, health, probe=None, healed=False):
    """Round 6 K2: Browse extension/role saglik tarihcesini APPEND-ONLY kaydeder (olcum kaniti)."""
    p = _history_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": config.now_iso(),
        "stage": str(stage or "check"),
        "state": (health or {}).get("state"),
        "ok": bool((health or {}).get("ok")),
        "tier": ((health or {}).get("recovery_plan") or {}).get("tier"),
        "active_targets": (health or {}).get("active_targets"),
        "probe_ok": (probe or {}).get("ok") if isinstance(probe, dict) else None,
        "probe_reason": (probe or {}).get("reason") if isinstance(probe, dict) else None,
        "healed": bool(healed),
    }
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return rec


def recent_health_history(limit=30):
    p = _history_path()
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-int(limit):]:
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def verify_and_heal_post_reload(conn=None, max_attempts=2, browse_exe=None):
    """Round 6 K2/K6: MCP reload sonrasi otomatik hedef-olusturma (tabs new/close) saglik testi + Tier-1 oto-onarim."""
    attempts = []
    for i in range(1, max(1, int(max_attempts)) + 1):
        hlth = check_relay_health(run_cli_status=True, run_probe=True, browse_exe=browse_exe)
        pr = hlth.get("probe") or {}
        if hlth.get("ok") and pr.get("ok"):
            ev = record_health_event(f"post_reload_ok_{i}", hlth, probe=pr, healed=(i > 1))
            attempts.append({"attempt": i, "ok": True, "state": hlth["state"], "probe": pr})
            return {"ok": True, "healed": i > 1, "attempts": attempts, "final_health": hlth, "event": ev}
        attempts.append({"attempt": i, "ok": False, "state": hlth.get("state"), "probe": pr})
        record_health_event(f"post_reload_fail_{i}", hlth, probe=pr, healed=False)
        if i < int(max_attempts):
            # Tier-1 guvenli role yeniden baslatma (WA sekmesine dokunmaz!)
            h_res = heal_relay(conn=conn, cooldown_seconds=10, force=True, smoke_test=True, browse_exe=browse_exe)
            attempts[-1]["heal_attempt"] = {"restarted": h_res.get("restarted"), "ok": h_res.get("ok")}
    final = check_relay_health(run_cli_status=True, run_probe=False, browse_exe=browse_exe)
    if conn is not None:
        notify_auditor_if_unhealthy(conn, final, cooldown_minutes=15)
    return {
        "ok": False,
        "healed": False,
        "attempts": attempts,
        "final_health": final,
        "recovery_plan": final.get("recovery_plan"),
    }


def extension_self_heal_cycle(conn=None, browse_exe=None, force_heal=False):
    """Round 10 K3: Kanitli uctan-uca browse extension kurtarma dongusu (probe -> heal -> post-probe -> history).

    ASLA yeni WhatsApp sekmesi acmaz ve mevcut wa-join sekmesini yenilemez!
    """
    t0 = time.monotonic()
    before = check_relay_health(run_cli_status=True, run_probe=True, browse_exe=browse_exe)
    pr0 = before.get("probe") or {}
    if before.get("ok") and pr0.get("ok") and not force_heal:
        ev = record_health_event("self_heal_cycle_clean", before, probe=pr0, healed=False)
        return {
            "ok": True,
            "action": "none_healthy",
            "healed": False,
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            "before_state": before.get("state"),
            "after_state": before.get("state"),
            "probe": pr0,
            "event": ev,
        }
    res = verify_and_heal_post_reload(conn=conn, max_attempts=2, browse_exe=browse_exe)
    res["action"] = "healed_and_verified" if res.get("ok") else "heal_failed_escalated"
    res["elapsed_ms"] = round((time.monotonic() - t0) * 1000.0, 1)
    res["before_state"] = before.get("state")
    res["after_state"] = (res.get("final_health") or {}).get("state")
    return res


def extension_lifecycle_report(relay_log_path=None, port=19988, run_cli_status=False):
    """Round 5 Madde 7 + Round 6 K2: Extension yasam dongusu + tarihce + kurtarma kademesi + WA keepalive sozlesmesi."""
    hlth = check_relay_health(relay_log_path=relay_log_path, port=port, run_cli_status=run_cli_status, run_probe=False)
    log_i = hlth.get("log") or {}
    hist = recent_health_history(limit=10)
    return {
        "ok": hlth["ok"],
        "state": hlth["state"],
        "port_open": hlth["port_open"],
        "zombie_half_open": bool(log_i.get("zombie_half_open")),
        "disconnects_30m": int(log_i.get("disconnects_30m") or 0),
        "closed_seconds_ago": log_i.get("closed_seconds_ago"),
        "recovery_plan": hlth.get("recovery_plan"),
        "recent_history_count": len(hist),
        "recent_history": hist[-5:],
        "wa_keepalive_contract": {
            "never_navigate": True,
            "never_reload": True,
            "ping_interval_sec": 180,
            "keepalive_expr": build_wa_keepalive_ping_expr(),
        },
    }


RECOMMENDED_BROWSE_SETTINGS = {
    "window": "current",
    "grouping": "shared",
    "groupCollapse": "off",
    "idleMinutes": 10,
    "muteTabs": "on",
    "handoffNotifications": "always",
}


def audit_browse_settings(browse_exe=None, settings_override=None):
    """Round 8 Gorev 3: OpenCode Browse 0.5.1 ayarlarini HajjBot politikasina gore denetler."""
    raw = settings_override
    if raw is None:
        exe = Path(browse_exe) if browse_exe else find_browse_exe()
        if not exe or not exe.exists():
            return {"ok": False, "error": "browse_exe_not_found", "drifts": []}
        try:
            r = subprocess.run(
                [str(exe), "settings"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=8,
                creationflags=_NO_WINDOW,
            )
            txt = (r.stdout or "").strip()
            if r.returncode != 0 or not txt.startswith("{"):
                return {"ok": False, "error": (r.stderr or txt or f"rc={r.returncode}")[:180], "drifts": []}
            raw = json.loads(txt)
        except Exception as e:
            return {"ok": False, "error": str(e)[:180], "drifts": []}

    settings_map = raw.get("settings") if isinstance(raw, dict) and isinstance(raw.get("settings"), dict) else (raw or {})
    desired = dict(RECOMMENDED_BROWSE_SETTINGS)
    cfg_pol = (config.CONFIG.get("browse_policy") or {})
    for k in list(desired.keys()):
        if k in cfg_pol and cfg_pol[k] is not None:
            desired[k] = cfg_pol[k]

    drifts = []
    effective = {}
    for k, exp in desired.items():
        node = settings_map.get(k)
        act = node.get("effective", node.get("value")) if isinstance(node, dict) else node
        effective[k] = act
        if act != exp:
            drifts.append({"key": k, "expected": exp, "actual": act})
    return {
        "ok": len(drifts) == 0,
        "recommended": desired,
        "effective": effective,
        "drifts": drifts,
    }


def apply_recommended_browse_settings(browse_exe=None):
    """Round 8: OpenCode Browse 0.5.1 ayarlarini onerilen HajjBot degerlerine uygular."""
    exe = Path(browse_exe) if browse_exe else find_browse_exe()
    if not exe or not exe.exists():
        return {"ok": False, "error": "browse_exe_not_found"}
    desired = dict(RECOMMENDED_BROWSE_SETTINGS)
    cfg_pol = (config.CONFIG.get("browse_policy") or {})
    for k in list(desired.keys()):
        if k in cfg_pol and cfg_pol[k] is not None:
            desired[k] = cfg_pol[k]
    payload = json.dumps({"set": desired}, ensure_ascii=False)
    r = subprocess.run(
        [str(exe), "settings", "--json", payload],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=10,
        creationflags=_NO_WINDOW,
    )
    txt = (r.stdout or "").strip()
    parsed = json.loads(txt) if txt.startswith("{") else {"raw": txt[:200]}
    return {
        "ok": r.returncode == 0,
        "applied": desired,
        "response": parsed,
        "audit": audit_browse_settings(browse_exe=exe),
    }


def browse_capabilities_report(browse_exe=None):
    """Round 8 Gorev 3: OpenCode Browse 0.5.1 canli yetenekler, sekme durumu ve entegrasyon matrisi."""
    exe = Path(browse_exe) if browse_exe else find_browse_exe()
    hlth = check_relay_health(run_cli_status=True, run_probe=False)
    settings_audit = audit_browse_settings(browse_exe=exe)
    tabs = []
    if exe and exe.exists():
        try:
            rt = subprocess.run(
                [str(exe), "tabs"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
                creationflags=_NO_WINDOW,
            )
            if rt.returncode == 0 and (rt.stdout or "").strip().startswith("{"):
                tabs = json.loads(rt.stdout).get("tabs") or []
        except Exception:
            pass
    wa_tabs = [t for t in tabs if isinstance(t, dict) and "web.whatsapp.com" in str(t.get("url") or "")]
    wa_primary = next((t for t in wa_tabs if t.get("id") == "wa-join" or t.get("group") == "wa-join"), wa_tabs[0] if wa_tabs else None)
    return {
        "ok": bool(hlth.get("ok") and settings_audit.get("ok")),
        "relay_state": hlth.get("state"),
        "extension_connected": hlth.get("extension_connected"),
        "browse_exe": str(exe or ""),
        "settings_audit": settings_audit,
        "tabs_total": len(tabs),
        "wa_tabs_count": len(wa_tabs),
        "wa_primary": {
            "tab": wa_primary.get("tab"),
            "id": wa_primary.get("id"),
            "group": wa_primary.get("group"),
            "keepOpen": wa_primary.get("keepOpen"),
            "lent": wa_primary.get("lent"),
            "window": wa_primary.get("window"),
            "title": wa_primary.get("title"),
        } if wa_primary else None,
        "integrated_v05_features": {
            "named_tab_id_wa_join": bool(wa_primary and wa_primary.get("id") == "wa-join"),
            "keep_open_enabled": bool(wa_primary and wa_primary.get("keepOpen")),
            "compact_scoped_delta_snapshot": True,
            "cdp_trusted_fill": True,
            "human_handoff_qr_2fa": True,
            "webmcp_probe": True,
            "screenshot_diff": True,
            "helper_module": "browser/browse_v05_helpers.js",
        },
    }


def unified_chrome_wa_health(run_cli_status=False):
    """Round-22 F9: chrome_wa_attachment_audit ve browse_health.check_relay_health tek kaynak birlestirmesi + ext_flap_count."""
    from . import fast_win32

    bh = check_relay_health(run_cli_status=bool(run_cli_status), use_cache=True)
    wa = fast_win32.chrome_wa_attachment_audit(run_cli_status=bool(run_cli_status))
    log_inf = bh.get("log") or {}
    ext_flaps = int(log_inf.get("disconnects_30m") or 0)
    consistent = bool(bool(wa.get("extension_connected")) == bool(bh.get("state") == "healthy"))
    return {
        "ok": bool(bh.get("ok") and wa.get("ok")),
        "source_of_truth": "unified_chrome_wa_health_v233",
        "consistent": consistent,
        "relay_state": bh.get("state"),
        "wa_diagnosis": wa.get("diagnosis"),
        "chrome_health_score": wa.get("chrome_health_score"),
        "extension_connected": bool(wa.get("extension_connected")),
        "active_targets": int(wa.get("active_targets") or 0),
        "targets_source": wa.get("targets_source"),
        "ext_flap_count_30m": ext_flaps,
        "wa_windows_count": wa.get("wa_windows_count"),
        "wa_visible_detached": bool(wa.get("wa_visible_detached")),
        "elapsed_ms": wa.get("elapsed_ms"),
    }
