# -*- coding: utf-8 -*-
"""Yeniden baslatma tespiti, acilis (boot) kontrolu ve sistem analizi (v2.6).

- boot-check: bilgisayar yeniden baslatildiysa tespit eder, bayat kilitleri/takili kalan
  ajan calismalarini temizler, web panel + Chrome + WhatsApp Web + DB + disk + RAM kontrollerini
  yapar, logs/boot-report-*.md raporu ve event kaydi uretir.
- analyze: kuyruk/ajan/arastirma sagligi + oneriler iceren ayrintili analiz raporu.
"""

import ctypes
import json
import os
import shutil
import socket
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from . import config, db, core, agents, research, opencode_client, watchdog

BOOT_TOLERANCE_SEC = 120


def _uptime_seconds():
    try:
        k32 = ctypes.windll.kernel32
        k32.GetTickCount64.restype = ctypes.c_ulonglong
        return int(k32.GetTickCount64() // 1000)
    except Exception:
        return None


def _mem_info():
    try:

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return {
            "total_gb": round(m.ullTotalPhys / 1073741824.0, 1),
            "avail_gb": round(m.ullAvailPhys / 1073741824.0, 1),
            "used_pct": int(m.dwMemoryLoad),
        }
    except Exception:
        return {"total_gb": None, "avail_gb": None, "used_pct": None}


def _source_check():
    p = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        errors="ignore",
        timeout=15,
    )
    n = sum(1 for l in (p.stdout or "").splitlines() if "chrome.exe" in l.lower())
    return {"chrome_processes": n, "chrome_running": n > 0}


def _port_open(host, port, timeout=1.0):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, int(port)))
        s.close()
        return True
    except Exception:
        return False


def _web_health(timeout=3):
    try:
        with urllib.request.urlopen(
            "http://127.0.0.1:8765/api/health", timeout=timeout
        ) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
            return {
                "ok": bool(d.get("ok")),
                "version": d.get("version"),
                "now": d.get("now"),
            }
    except Exception as e:
        return {"ok": False, "error": str(e)[:120]}


def _db_integrity(conn):
    try:
        r = conn.execute("PRAGMA integrity_check").fetchone()
        return {"ok": (r[0] if r else "").lower() == "ok", "result": r[0] if r else "?"}
    except Exception as e:
        return {"ok": False, "result": str(e)[:120]}


def cleanup_stale(conn):
    """Expired kilitleri ve sahipsiz 'running' ajan calismalarini kapat (aktif kilitlere dokunmaz)."""
    return agents.reap_expired(conn, reason="boot-check: sahipsiz kapanmis")


def run_checks(conn):
    checks = {}
    di = _db_integrity(conn)
    checks["db"] = {"ok": bool(di["ok"]), "detail": di["result"]}
    web = _web_health()
    checks["web_panel"] = {
        "ok": bool(web.get("ok")),
        "detail": (
            "http://127.0.0.1:8765 · " + str(web.get("now") or web.get("error") or "")
        )[:80],
    }
    src = _source_check()
    checks["chrome"] = {
        "ok": bool(src["chrome_running"]),
        "detail": f"{src['chrome_processes']} chrome.exe sureci",
    }
    if src["chrome_running"]:
        relay = _port_open("127.0.0.1", 19988)
        checks["browse_relay"] = {
            "ok": relay,
            "detail": "tarayici koprusu (port 19988) "
            + ("acik" if relay else "kapali - OpenCode/Chrome eklentisi bekleniyor"),
        }
    else:
        checks["browse_relay"] = {
            "ok": False,
            "detail": "Chrome calismadigi icin kopru yok",
        }
    cli = opencode_client.find_opencode_cli()
    checks["opencode_cli"] = {
        "ok": bool(cli and cli.exists()),
        "detail": str(cli) if cli else "opencode-cli.exe bulunamadi",
    }
    wd = watchdog.check_health(conn)
    checks["automations"] = {
        "ok": wd["overall"] == "ok",
        "detail": (
            "tum tetikler normal"
            if wd["overall"] == "ok"
            else "; ".join(i["message"] for i in wd["issues"][:2])[:140]
        ),
    }
    try:
        du = shutil.disk_usage(str(config.ROOT))
        free_gb = round(du.free / 1073741824.0, 1)
        checks["disk"] = {
            "ok": free_gb >= 1.0,
            "detail": f"{free_gb} GB bos / {round(du.total / 1073741824.0, 1)} GB",
        }
    except Exception as e:
        checks["disk"] = {"ok": False, "detail": str(e)[:80]}
    mem = _mem_info()
    checks["memory"] = {
        "ok": (mem["used_pct"] is None or mem["used_pct"] < 95),
        "detail": f"RAM %{mem['used_pct']} dolu · {mem['avail_gb']} / {mem['total_gb']} GB bos",
    }
    counts = core.counts(conn)
    total = core.total_groups(conn)
    checks["queue"] = {
        "ok": total > 0 and counts["pendingCheck"] > 0,
        "detail": f"{total} kayit · {counts['joinedChat']} katilim · {counts['requested']} istek · {counts['pendingCheck']} bekleyen aday · {counts['unchecked']} dogrulanmamis",
    }
    paused = bool(db.get_state(conn, "paused", False))
    stop_until = db.get_state(conn, "stop_until", None)
    lock = core._load_lock(conn) if hasattr(core, "_load_lock") else None
    checks["control"] = {
        "ok": True,
        "detail": ("DURAKLATILMIS" if paused else "aktif")
        + (f" · limit molasi {stop_until}" if stop_until else "")
        + (" · join kilidi aktif" if lock else " · join kilidi bos"),
    }
    anomalies = [k for k, v in checks.items() if not v["ok"]]
    return {
        "checks": checks,
        "anomalies": anomalies,
        "mem": mem,
        "chrome": src,
        "web": web,
        "counts": counts,
        "total": total,
    }


def _write_report(prefix, markdown):
    ts = config.now().strftime("%Y%m%d-%H%M%S")
    p = config.ROOT / "logs" / f"{prefix}-{ts}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(markdown, encoding="utf-8")
    files = sorted(
        (config.ROOT / "logs").glob(prefix + "-*.md"),
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )
    for old in files[20:]:
        try:
            old.unlink()
        except Exception:
            pass
    return p


def boot_check(source="manual"):
    conn = db.connect()
    try:
        agents.ensure_agents(conn)
        now = config.now()
        up = _uptime_seconds()
        boot_dt = (now - timedelta(seconds=up)) if up is not None else None
        boot_iso = boot_dt.isoformat(timespec="seconds") if boot_dt else None
        prev = config.parse_iso(db.get_state(conn, "last_boot_at", None))
        new_boot = bool(
            boot_dt
            and (
                prev is None
                or abs((boot_dt - prev).total_seconds()) > BOOT_TOLERANCE_SEC
            )
        )
        if new_boot or not db.get_state(conn, "last_boot_at", None):
            db.set_state(conn, "last_boot_at", boot_iso)
            db.set_state(
                conn, "boot_count", int(db.get_state(conn, "boot_count", 0) or 0) + 1
            )
        cleaned = cleanup_stale(conn)
        st = run_checks(conn)
        now_s = now.isoformat(timespec="seconds")
        db.set_state(conn, "last_boot_check_at", now_s)
        db.set_state(
            conn,
            "last_boot_check",
            {
                "at": now_s,
                "source": source,
                "new_boot": new_boot,
                "anomalies": st["anomalies"],
                "cleaned": cleaned,
                "checks": st["checks"],
            },
        )
        lines = []
        lines.append(f"# HajjBot Açılış Kontrolü — {now_s} (kaynak: {source})")
        lines.append("")
        lines.append(
            f"- Bilgisayar açılışı: **{boot_iso}** · çalışma süresi: **{round((up or 0) / 60.0, 1)} dk**"
        )
        lines.append(
            f"- Yeni yeniden başlatma algılandı: **{'EVET' if new_boot else 'hayır'}**"
            + ("" if new_boot else " (bu açılış için daha önce kontrol yapılmış)")
        )
        lines.append(
            f"- Temizlik: kaldırılan bayat kilit **{len(cleaned['locks_cleared'])}** ({', '.join(cleaned['locks_cleared']) or '—'}) · kapatılan sahipsiz çalışma **{cleaned['runs_closed']}** · sıfırlanan ajan **{len(cleaned['agents_reset'])}**"
        )
        lines.append("")
        lines.append("## Kontroller")
        lines.append("| Kontrol | Durum | Detay |")
        lines.append("|---|---|---|")
        for k, v in st["checks"].items():
            lines.append(f"| {k} | {'OK' if v['ok'] else 'DIKKAT'} | {v['detail']} |")
        lines.append("")
        if st["anomalies"]:
            lines.append("## Uyarılar")
            for k in st["anomalies"]:
                lines.append(f"- **{k}**: {st['checks'][k]['detail']}")
            lines.append("")
            lines.append(
                "- Öneri: Chrome kapalıysa açın ve WhatsApp Web sekmesinin oturumunu kontrol edin; OpenCode/eklenti bağlantısı için OpenCode'u başlatın."
            )
            lines.append(
                "- Ajan kilidi takıldıysa panel → Kontrol → 'Tur Kilidini Bırak' veya wa.ps1 agent reset <ajan>."
            )
        else:
            lines.append("Tüm kontroller başarılı.")
        md = "\n".join(lines)
        rp = _write_report("boot-report", md)
        db.set_state(conn, "last_boot_report", str(rp))
        core.append_log(
            f"[{now_s}] BOOT-CHECK ({source}): yeni_acilis={new_boot} · anomali={len(st['anomalies'])} ({', '.join(st['anomalies']) or 'yok'}) · bayat_kilit={len(cleaned['locks_cleared'])} · rapor={rp.name}"
        )
        core.event(
            conn,
            "boot_detected" if new_boot else "boot_check",
            f"Açılış kontrolü ({source}): yeni açılış={'evet' if new_boot else 'hayır'}, anomali={', '.join(st['anomalies']) or 'yok'}, temizlenen kilit={len(cleaned['locks_cleared'])}",
            {
                "source": source,
                "new_boot": new_boot,
                "boot_at": boot_iso,
                "anomalies": st["anomalies"],
                "cleaned": cleaned,
            },
        )
        conn.commit()
        return {
            "ok": True,
            "new_boot": new_boot,
            "boot_at": boot_iso,
            "uptime_seconds": up,
            "source": source,
            "cleaned": cleaned,
            "anomalies": st["anomalies"],
            "checks": st["checks"],
            "report": str(rp),
            "markdown": md,
        }
    finally:
        conn.close()


def analyze(write=False):
    conn = db.connect()
    try:
        agents.ensure_agents(conn)
        now = config.now()
        up = _uptime_seconds()
        counts = core.counts(conn)
        total = core.total_groups(conn)
        g = core.guard(conn)
        st = run_checks(conn)
        ag = agents.list_agents(conn)
        rs = research.research_stats(conn)
        pend_rows = conn.execute(
            "SELECT COALESCE(NULLIF(lang,''),'?') lang, COUNT(*) n FROM groups WHERE status='pending_check' GROUP BY 1 ORDER BY n DESC LIMIT 8"
        ).fetchall()
        req_old = conn.execute(
            "SELECT COUNT(*) n FROM groups WHERE status='requested' AND checked_at IS NOT NULL AND checked_at < ?",
            ((now - timedelta(hours=24)).isoformat(timespec="seconds"),),
        ).fetchone()["n"]
        req_wait = conn.execute(
            "SELECT COUNT(*) n FROM groups WHERE status='requested'"
        ).fetchone()["n"]
        last_events = [
            dict(r)
            for r in conn.execute(
                "SELECT ts,type,message FROM events ORDER BY id DESC LIMIT 8"
            ).fetchall()
        ]
        outbox = (
            [f.name for f in (config.ROOT / "inbox" / "outbox").glob("*.txt")]
            if (config.ROOT / "inbox" / "outbox").exists()
            else []
        )
        recos = []
        if g["paused"]:
            recos.append(
                "Otomasyon duraklatılmış durumda; devam etmek için wa.ps1 resume veya panel → Kontrol → Devam Et."
            )
        if g["stop_active"]:
            recos.append(
                f"Limit molası aktif ({g['stop_until']}); bitince otomatik devam eder."
            )
        if not st["chrome"]["chrome_running"]:
            recos.append(
                "Chrome çalışmıyor; scripts/boot-start.ps1 çalıştırın veya Chrome'u açıp WhatsApp Web oturumunu kontrol edin."
            )
        if "browse_relay" in st["checks"] and not st["checks"]["browse_relay"]["ok"]:
            recos.append(
                "Tarayıcı köprüsü (port 19988) kapalı; OpenCode ve Chrome eklentisinin açık olduğundan emin olun."
            )
        err_agents = [a["name"] for a in ag if a["status"] == "error"]
        if err_agents:
            recos.append(
                "Hata durumundaki ajanlar: "
                + ", ".join(err_agents)
                + ". wa.ps1 agent reset <ad> veya panelden inceleyin."
            )
        if outbox:
            recos.append(
                f"Outbox'ta işlenmeyi bekleyen {len(outbox)} dosya var; Doğrulama Ajanı sıradaki turda içe alacak."
                + (" (global duraklatma nedeniyle bekleyebilir)" if g["paused"] else "")
            )
        if counts["pendingCheck"] < 40:
            recos.append(
                "Doğrulanmış bekleyen aday sayısı düşük (<40); araştırma ajanlarına ağırlık verilmeli."
            )
        if req_old > 0:
            recos.append(
                f"{req_old} istek 24 saatten uzun süredir admin onayı bekliyor; panel → İstekler sayfasından gözden geçirin."
            )
        if counts["unchecked"] > 150:
            recos.append(
                f"{counts['unchecked']} doğrulanmamış aday var; wa.ps1 validate --all ile toplu doğrulama yapılabilir."
            )
        if not recos:
            recos.append("Belirgin bir aksiyon gerekmiyor; sistem normal çalışıyor.")
        now_s = now.isoformat(timespec="seconds")
        lines = []
        A = lines.append
        A(f"# HajjBot Sistem Analizi — {now_s}")
        A("")
        A("## Özet")
        A(
            f"- Çalışma süresi: **{round((up or 0) / 60.0, 1)} dk** · açılış: {db.get_state(conn, 'last_boot_at', '—')}"
        )
        A(
            f"- Kontrol durumu: **{g['reason']}** · duraklatma: {'EVET' if g['paused'] else 'hayır'} · limit molası: {'EVET' if g['stop_active'] else 'hayır'}"
        )
        A(
            f"- Bugün otomatik: **{g['used']} / {g['cap']}** (kalan {g['cap_remaining']}) · aralık {g['interval_seconds']} sn · son deneme {g['last_attempt_at'] or '—'}"
        )
        A(
            f"- Toplam kayıt: **{total}** · sohbet edilebilir **{counts['joinedChat']}** · istek **{counts['requested']}** · bekleyen aday **{counts['pendingCheck']}** · doğrulanmamış **{counts['unchecked']}**"
        )
        A("")
        A("## Kontroller")
        A("| Kontrol | Durum | Detay |")
        A("|---|---|---|")
        for k, v in st["checks"].items():
            A(f"| {k} | {'OK' if v['ok'] else 'DIKKAT'} | {v['detail']} |")
        A("")
        A("## Kuyruk sağlığı")
        A(
            "- Bekleyen adaylar (dil): "
            + " · ".join(f"{r['lang']}: {r['n']}" for r in pend_rows)
        )
        A(f"- Admin onayı bekleyen istek: {req_wait} (24 saatten eski: {req_old})")
        A(
            f"- Outbox bekleyen dosya: {len(outbox)}"
            + (f" ({', '.join(outbox[:5])})" if outbox else "")
        )
        A("")
        A("## Ajanlar (14)")
        for a in ag:
            A(
                f"- {'●' if a['status'] == 'running' else ('‖' if a['status'] == 'paused' else '○')} **{a['name']}** — {a['status']} · tur {a['runs']} · başarı {a['success']} / hata {a['errors']}"
                + (
                    f" · kilit {a['lock']['remaining_seconds']} sn"
                    if a.get("lock", {}).get("active")
                    else ""
                )
                + (
                    f" · son: {a['last_run_result'][:80]}"
                    if a.get("last_run_result")
                    else ""
                )
            )
        A("")
        A("## Araştırma motoru")
        A(
            f"- {rs['total_recipes']} reçete · {len(rs['packs'])} paket · toplam kullanım {rs['total_uses']} · cursor {rs['cursor']}"
        )
        A("")
        A("## Son olaylar")
        for e in last_events:
            A(f"- {e['ts'][11:16]} **{e['type']}** — {e['message'][:120]}")
        A("")
        A("## Öneriler")
        for r in recos:
            A(f"- {r}")
        md = "\n".join(lines)
        rp = None
        if write:
            rp = _write_report("analysis", md)
            db.set_state(
                conn,
                "last_analysis",
                {
                    "at": now_s,
                    "report": str(rp),
                    "summary": {
                        "counts": counts,
                        "used": g["used"],
                        "cap": g["cap"],
                        "anomalies": st["anomalies"],
                        "recos": recos,
                    },
                },
            )
            core.append_log(
                f"[{now_s}] ANALIZ: anomali={len(st['anomalies'])} ({', '.join(st['anomalies']) or 'yok'}) · rapor={rp.name}"
            )
            core.event(
                conn,
                "analysis",
                f"Sistem analizi çalıştırıldı: anomali={', '.join(st['anomalies']) or 'yok'}",
                {"report": str(rp), "counts": counts, "recos": recos},
            )
            conn.commit()
        return {
            "ok": True,
            "markdown": md,
            "report": str(rp) if rp else None,
            "summary": {
                "ok_checks": sum(1 for v in st["checks"].values() if v["ok"]),
                "checks": len(st["checks"]),
                "anomalies": st["anomalies"],
                "recos": recos,
                "counts": counts,
                "used": g["used"],
                "cap": g["cap"],
            },
        }
    finally:
        conn.close()


def live_status(conn):
    st = run_checks(conn)
    now = config.now()
    up = _uptime_seconds()
    reports = []
    ldir = config.ROOT / "logs"
    if ldir.exists():
        for f in sorted(
            list(ldir.glob("boot-report-*.md")) + list(ldir.glob("analysis-*.md")),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:10]:
            reports.append(
                {
                    "name": f.name,
                    "mtime": datetime.fromtimestamp(f.stat().st_mtime).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                    "kind": "boot" if f.name.startswith("boot-report") else "analysis",
                }
            )
    return {
        "now": now.isoformat(timespec="seconds"),
        "uptime_seconds": up,
        "boot_at": db.get_state(conn, "last_boot_at", None),
        "boot_count": db.get_state(conn, "boot_count", 0),
        "last_boot_check_at": db.get_state(conn, "last_boot_check_at", None),
        "last_boot_check": db.get_state(conn, "last_boot_check", None),
        "last_boot_report": db.get_state(conn, "last_boot_report", None),
        "last_analysis": db.get_state(conn, "last_analysis", None),
        "checks": st["checks"],
        "anomalies": st["anomalies"],
        "mem": st["mem"],
        "reports": reports,
    }
