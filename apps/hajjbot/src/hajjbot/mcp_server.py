# -*- coding: utf-8 -*-
"""HajjBot yerel MCP (Model Context Protocol) stdio sunucusu — JSON-RPC 2.0, NDJSON.

OpenCode Desktop ve OpenCode Mobile oturumlari bu kalici Python koprusu uzerinden
kabuk/PowerShell baslatmadan, ~5-20 ms gecikmeyle ve sifir tirnak/syntax hatasiyla
HajjBot cekirdegine dogrudan erisir:
  - hajjbot_status         : Guard + sayaclar + kilit + watchdog ozeti
  - hajjbot_watchdog       : Otomasyon tetik sagligi taramasi + heal / rearm
  - hajjbot_live           : 5 OpenCode oturumunun canli aktivitesi (opencode.db ~70 ms)
  - hajjbot_next           : Oncelik puanli pending_check adaylari
  - hajjbot_check_codes    : Arastirma oncesi hizli DB on-dedupe
  - hajjbot_channels       : Cok-kanalli WhatsApp gruplari (list / configure / send)
  - hajjbot_groups_search  : 1.562+ grup icinde anlik arama ve filtreleme
  - hajjbot_cli            : Tum hizli JSON CLI komutlari (claim/release/agent/pause/resume/backup/comptia)

Stdout yalniz JSON-RPC protokol kanalidir; tum tanilar stderr'e yazilir.
"""

import json
import os
import sqlite3
import sys
import threading
import time
import traceback
from pathlib import Path

from . import (
    __version__,
    agents,
    automations_plan,
    cli as cli_mod,
    comptia as comptia_mod,
    config,
    core,
    db,
    ingest as ingest_mod,
    live as live_mod,
    maintenance,
    watchdog as watchdog_mod,
    identities as identities_mod,
    agent_bus as bus_mod,
    tab_lease as tab_lease_mod,
    efficiency as efficiency_mod,
    web as web_mod,
)

_PKG_DIR = Path(__file__).resolve().parent
_STARTED_AT = config.now_iso()
_STARTED_MONO = time.monotonic()
_BOOT_MTIMES = {
    p.name: p.stat().st_mtime for p in _PKG_DIR.glob("*.py") if p.is_file()
}


def _epoch_file():
    return config.ROOT / "data" / "mcp_epoch.json"


def read_mcp_epoch():
    """Round 3 Madde 3: reload-mcp.ps1 tarafindan artirilan MCP nesil (epoch) bilgisini okur."""
    p = _epoch_file()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict):
                return {"epoch": int(d.get("epoch") or 0), "reloaded_at": d.get("reloaded_at")}
        except Exception:
            pass
    return {"epoch": 0, "reloaded_at": None}


_BOOT_EPOCH = read_mcp_epoch()["epoch"]


def mcp_health_report(include_processes=True):
    """Round 3 Madde 3: Uzun omurlu oturumlar icin MCP baglanti tazelik & bayat surec saglik raporu."""
    cur = read_mcp_epoch()
    code_changed = _code_changed_since_start()
    epoch_stale = bool(cur["epoch"] > _BOOT_EPOCH)
    stale = bool(code_changed or epoch_stale)
    procs = []
    stale_pids = []
    if include_processes and os.name == "nt":
        try:
            import subprocess

            ps_cmd = (
                "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" -ErrorAction SilentlyContinue | "
                "Where-Object { $_.CommandLine -like '*hajjbot.mcp_server*' } | "
                "Select-Object ProcessId,ParentProcessId,@{N='Started';E={if($_.CreationDate){$_.CreationDate.ToString('o')}else{''}}} | "
                "ConvertTo-Json -Compress"
            )
            r = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            raw = (r.stdout or "").strip()
            if raw:
                arr = json.loads(raw)
                if isinstance(arr, dict):
                    arr = [arr]
                rel_dt = config.parse_iso(cur.get("reloaded_at")) if cur.get("reloaded_at") else None
                for it in arr:
                    pid = int(it.get("ProcessId") or 0)
                    st_s = str(it.get("Started") or "")
                    st_dt = config.parse_iso(st_s) if st_s else None
                    is_old = bool(rel_dt and st_dt and (rel_dt - st_dt).total_seconds() > 30)
                    procs.append({"pid": pid, "ppid": int(it.get("ParentProcessId") or 0), "started": st_s, "pre_reload_stale": is_old})
                    if is_old:
                        stale_pids.append(pid)
        except Exception:
            pass
    return {
        "ok": not stale and len(stale_pids) == 0,
        "pid": os.getpid(),
        "started_at": _STARTED_AT,
        "uptime_seconds": round(time.monotonic() - _STARTED_MONO, 1),
        "version": str(config.CONFIG.get("version") or __version__),
        "boot_epoch": _BOOT_EPOCH,
        "current_epoch": cur["epoch"],
        "last_reloaded_at": cur.get("reloaded_at"),
        "code_changed_since_start": code_changed,
        "stale_mcp_connection": stale,
        "recommended_action": "reload_mcp_or_cli_fallback" if stale else "none",
        "remediation": {
            "cli_fallback_cmd": "powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\\wa.ps1 status",
            "independent_probe_cmd": "powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\\independent-probe.ps1",
            "reload_cmd": "powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\\reload-mcp.ps1",
            "auto_fallback_ready": True,
        },
        "active_mcp_workers": len(procs) if include_processes else None,
        "pre_reload_stale_pids": stale_pids if include_processes else None,
    }


def _code_changed_since_start():
    for p in _PKG_DIR.glob("*.py"):
        try:
            if p.stat().st_mtime != _BOOT_MTIMES.get(p.name):
                return True
        except Exception:
            continue
    return False


def _start_parent_watchdog():
    """D2: Ebeveyn OpenCode sureci sonlanirsa yetim mcp_server birakmadan temiz cik."""
    ppid = os.getppid()
    if not ppid or ppid <= 1:
        return

    def _watch():
        while True:
            time.sleep(5.0)
            if os.name == "nt":
                try:
                    import ctypes

                    h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(ppid))
                    if not h:
                        os._exit(0)
                    res = ctypes.windll.kernel32.WaitForSingleObject(h, 0)
                    ctypes.windll.kernel32.CloseHandle(h)
                    if res == 0:
                        os._exit(0)
                except Exception:
                    return
            else:
                if os.getppid() != ppid:
                    os._exit(0)

    t = threading.Thread(target=_watch, daemon=True)
    t.start()

SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2025-11-25"
SERVER_INFO = {
    "name": "hajjbot-mcp",
    "title": "HajjBot Operasyon MCP",
    "version": __version__,
}
SERVER_INSTRUCTIONS = (
    "HajjBot (C:\\COMPUTERUSEAGENT\\whatsapp-groups) icin dogrudan dusuk gecikmeli yerel MCP koprusu. "
    "wa.ps1 kabuk cagrisi yerine hajjbot_status, hajjbot_watchdog, hajjbot_next, hajjbot_check_codes, "
    "hajjbot_channels ve hajjbot_cli araclarini kullan. CompTIA grubu emeklidir; kanallar icin hajjbot_channels kullan."
)

READ_ANN = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
WRITE_ANN = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": False,
}

MCP_TOOLS = [
    {
        "name": "hajjbot_status",
        "title": "HajjBot Durum ve Guard",
        "description": "Anlik guard, gunluk cap, config min_interval, aktif kilit, grup sayaclari ve opsiyonel watchdog/detached-loop ozeti.",
        "annotations": READ_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_watchdog": {
                    "type": "boolean",
                    "description": "Varsayilan true: watchdog genel durumu, kuyruk yasi ve aktif sorun listesini de ekler.",
                },
                "include_next": {
                    "type": "boolean",
                    "description": "Varsayilan false: true verilirse tek cagrida oncelik puanli next_codes listesini de dondurur (C3).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_watchdog",
        "title": "Watchdog Saglik, Heal ve Re-Arm",
        "description": "Tum OpenCode otomasyon tetiklerini (split-brain pause, gecikme, eski yol), sahipsiz running ajanlari, validate alarmi ve yedek yasini denetler; heal=true bayat kilitleri temizler, rearm=true gecikmis oturumlari durter.",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "heal": {
                    "type": "boolean",
                    "description": "Bayat kilitleri ve sahipsiz running ajanlari temizle.",
                },
                "rearm": {
                    "type": "boolean",
                    "description": "Heal + gecikmis OpenCode oturumlarini durt.",
                },
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Opsiyonel: yalniz belirtilen gorev anahtarlarini durt (join, research, validate, report).",
                },
                "compact": {
                    "type": "boolean",
                    "description": "Varsayilan false: true verilirse -%93 kucuk kompakt watchdog ozeti doner.",
                },
                "since_hash": {
                    "type": "string",
                    "description": "Degismediyse unchanged:true delta yaniti doner.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_live",
        "title": "Canli Ajan Oturumlari",
        "description": "Salt-okunur opencode.db uzerinden tum HajjBot oturumlarinin son adimlarini ~70ms icinde dondurur.",
        "annotations": READ_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_next",
        "title": "Oncelikli Siradaki Adaylar",
        "description": "Dil, tazelik, Hac/Umre ilgisi, kaynak verimi ve cesitlilik puanli pending_check adaylarini dondurur.",
        "annotations": READ_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
                "scores": {
                    "type": "boolean",
                    "description": "Varsayilan true: priority_score alanini dahil et.",
                },
                "tr_only": {
                    "type": "boolean",
                    "description": "Opsiyonel: config.queue_priority.tr_only_join bayragini gecersiz kilar.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_check_codes",
        "title": "On-Dedupe Kod Kontrolu",
        "description": "Arastirma sonrasinda kod listesini veya ham metni SQLite'ta kontrol edip bilinen/yeni/dupe_rate dondurur.",
        "annotations": READ_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "codes": {"type": "array", "items": {"type": "string"}},
                "text": {
                    "type": "string",
                    "description": "Serbest metin/URL blogundan davet kodlarini otomatik cikarir.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_channels",
        "title": "Cok-Kanalli WhatsApp Gruplari",
        "description": "Emekli CompTIA yerine kullanilan 7 ozel WhatsApp kanalini (staging, celebrations, status, alerts, command, research, opencode) listeler, olusturuldu olarak isaretler veya mesaj kuyruklar.",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "configure", "send", "ack_outbox", "integrity", "resolve_losses", "bridge_meta", "channel_discipline", "agents_chat_setup"],
                    "description": "list, configure, send, ack_outbox, integrity, resolve_losses (EK a), bridge_meta (EK hash), channel_discipline, agents_chat_setup.",
                },
                "ids": {"type": "array", "items": {"type": "string"}},
                "reason": {"type": "string"},
                "before_ts": {"type": "string"},
                "window_hours": {"type": "number"},
                "channel": {
                    "type": "string",
                    "description": "staging | celebrations | status | alerts | command | research | opencode",
                },
                "chat_name": {"type": "string"},
                "created": {"type": "boolean"},
                "icon_set": {"type": "boolean"},
                "text": {"type": "string"},
                "kind": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_groups_search",
        "title": "Grup Veritabani Arama",
        "description": "SQLite groups tablosunda durum, dil veya metin aramasi yapar (maks 100 sonuc).",
        "annotations": READ_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "lang": {"type": "string"},
                "q": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "sort": {"type": "string", "enum": ["default", "recent", "name"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_cli",
        "title": "HajjBot Hizli CLI RPC",
        "description": "Herhangi bir hizli HajjBot CLI komutunu kabuk acmadan dogrudan calistirir (orn. ['claim'], ['release','--note','...'], ['agent','list'], ['pause'], ['resume'], ['backup'], ['maintain'], ['comptia','sync']).",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "wa.ps1 arguman listesi (orn. ['agent', 'list']).",
                }
            },
            "required": ["args"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_automations",
        "title": "Kanonik Otomasyon Plan, Rebind ve Verify",
        "description": "C:\\COMPUTERUSEAGENT icin 6 kanonik OpenCode otomasyon tanimini ve split-brain/yol sapmasi durumunu doner (action='spec'); yeni olusturulan automation_id'yi config.json'a baglar (action='bind'); baglantilari ve eski otomasyonlarin guvenle emekli edilip edilemeyecegini dogrular (action='verify').",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["spec", "bind", "verify", "prompt_audit"]},
                "key": {"type": "string", "description": "join | research | validate | report | comptia_bridge | comptia_chat"},
                "automation_id": {"type": "string"},
                "session": {"type": "string"},
                "interval_minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_tab_lease",
        "title": "wa-join Tek-Sahip Sekme Kilidi (Mutex/Lease)",
        "description": "wa-join sekmesi icin tek-sahip mutex/lease, oncelikli kuyruk, 60sn+ heartbeat ve tab-ID sapma gozlemi (Bolum 5c).",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "acquire", "try_acquire", "heartbeat", "release", "observe"]},
                "owner": {"type": "string", "description": "join | bridge | recovery | wa_scan | liste"},
                "token": {"type": "string"},
                "lease_seconds": {"type": "integer", "minimum": 15, "maximum": 600},
                "purpose": {"type": "string"},
                "tab_id": {"type": ["string", "integer", "null"]},
                "url": {"type": "string"},
                "state": {"type": "string", "description": "ok | qr | missing | wa_not_ready"},
                "fail_fast": {"type": "boolean"},
                "authorized": {"type": "boolean"},
                "force": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_bus",
        "title": "Ajan Iletisim Gunlugu & Mesaj!=Gorev Kuyrugu",
        "description": "Imzali [ROL #kisaID] APPEND-ONLY sohbet gunlugu, hedef ajan gelen kutusu (aktif turu bolmez) ve M2 baskilamali koordinator alarm yonlendirme (Bolum 5b/5d).",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["tail", "post", "inbox", "drain", "alarm", "resilient_alert", "nudge", "standup", "verify_integrity", "recover", "migration_status"],
                },
                "role": {"type": "string"},
                "session_id": {"type": "string"},
                "text": {"type": "string"},
                "tag": {
                    "type": "string",
                    "enum": ["GOZLEM", "UYARI", "SORU", "KARAR", "ALARM", "BILGI", "DURTME", "OZET"],
                },
                "target": {"type": "string"},
                "decision": {"type": "string"},
                "reason": {"type": "string"},
                "title": {"type": "string"},
                "evidence": {"type": "string"},
                "recommendation": {"type": "string"},
                "severity": {"type": "string"},
                "sync_wa": {"type": "boolean"},
                "ack": {"type": "boolean"},
                "force": {"type": "boolean"},
                "dry_run": {"type": "boolean"},
                "cooldown_minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "compact": {
                    "type": "boolean",
                    "description": "tail icin varsayilan true (-%93 token tasarrufu; tam chat_tail icin false verin).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hajjbot_fleet",
        "title": "Birlesik Ajan Filosu, Verimlilik & Oturum Yasam Dongusu",
        "description": "Tek cagrida tum ajan kimlikleri, rol sinirlari, pin yonetimi, sekme kilidi, tur sureleri, 429/captcha kaynak sagligi, ekran goruntusu denetimi, DB hijyeni ve oturum yasam dongusu (v2.14).",
        "annotations": WRITE_ANN,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "overview",
                        "identities_sync",
                        "identities_register",
                        "pin",
                        "unpin",
                        "role_contracts",
                        "lifecycle_audit",
                        "efficiency",
                        "record_source",
                        "gate_check",
                        "screenshot_audit",
                        "db_hygiene",
                        "browse_health",
                        "browse_probe",
                        "browse_heal",
                        "mcp_health",
                        "research_backpressure",
                        "source_diversity",
                        "capture_plan",
                        "cadence_audit",
                        "outbox_integrity",
                        "validate_capacity",
                        "topics_list",
                        "topics_active",
                        "topics_use",
                        "topics_recipes",
                        "topics_benchmark",
                        "token_economy",
                        "context_audit",
                        "zero_llm",
                        "outcome_model",
                        "pin_visibility",
                        "prune_children",
                        "batch_capture_spec",
                        "extension_lifecycle",
                        "claim_research_batch",
                        "reconcile_snapshot",
                        "doctor",
                        "query_intel",
                        "research_policy",
                        "context_budgets",
                        "auth_assist",
                        "loop_conflicts",
                        "wa_skip_check",
                        "layout_audit",
                        "layout_apply",
                        "layout_profiles",
                        "layout_tidy",
                        "layout_scenarios",
                        "layout_watch",
                        "layout_window",
                        "link_registry",
                        "prompt_audit",
                        "token_diet",
                        "compaction_plan",
                        "screenshot_prune_dupes",
                        "browse_capabilities",
                        "restore_drill",
                        "log_retention",
                        "unified_messaging",
                        "query_feedback",
                        "extract_code_plan",
                        "child_policy",
                        "topics_dashboard",
                        "topics_calendar",
                        "screenshot_capture",
                        "daily_digest",
                        "linked_devices",
                        "cadence_plan",
                        "schema_audit",
                        "self_heal_browse",
                        "link_health_probe",
                        "coord_brief",
                        "pre_resume",
                        "channels_telemetry",
                        "join_funnel",
                        "validate_diagnose",
                        "research_scorecard",
                        "lists_audit",
                        "usage_forecast",
                        "hygiene_audit",
                        "sla_scorecard",
                        "savings_sim",
                        "migration_bundle",
                        "fleet_timeline",
                        "phase_b_matrix",
                        "backup_retention",
                        "data_quality",
                        "fleet_simulate",
                        "fleet_predict",
                        "r14_telemetry",
                        "r14_mesh",
                        "r14_autonomy",
                        "r14_presence",
                        "r14_decisions",
                        "r14_m5_queue",
                        "control_plane_status",
                        "control_plane_audit",
                        "control_plane_surfaces",
                        "control_plane_stop_momentum",
                        "opencode_dispatch",
                        "opencode_compact",
                        "opencode_automation",
                        "opencode_observe",
                        "machines_inventory",
                        "machines_probe",
                        "permissions_matrix",
                        "fleet_17_verify",
                        "fleet_20_verify",
                        "opencode_auto_compact",
                        "r18_evals",
                        "fast_win",
                        "fast_screenshot",
                        "chrome_wa_audit",
                        "search_accel_status",
                        "search_accel_urls",
                        "search_accel_cache",
                        "live_4x",
                        "r19_benchmarks",
                        "r19_realwork",
                        "fast_uia",
                        "uia_inspect",
                        "uia_open_surface",
                        "fast_win_ergonomics",
                        "fast_win_snap",
                        "fast_win_scroll_smooth",
                        "live_telemetry",
                        "live_diagnose",
                        "live_visual_watch",
                        "live_app_panel",
                        "search_accel_fts",
                        "search_accel_expand",
                        "search_accel_topic_plan",
                        "channels_health_matrix",
                        "group_inventory_fast",
                        "join_eta_forecast",
                        "fuzzy_group_search",
                        "r20_benchmarks",
                        "r20_realwork",
                    ],
                },
                "preset": {"type": "string"},
                "background": {"type": "boolean"},
                "query": {"type": "string"},
                "engine": {"type": "string"},
                "ticks": {"type": "integer"},
                "fmt": {"type": "string"},
                "quality": {"type": "integer"},
                "text": {"type": "string"},
                "delivery": {"type": "string"},
                "resume": {"type": "boolean"},
                "force_quota": {"type": "boolean"},
                "op_action": {"type": "string"},
                "target": {"type": "string"},
                "limit": {"type": "integer"},
                "profile": {"type": "string"},
                "focus": {"type": "string"},
                "app": {"type": "string"},
                "app_b": {"type": "string"},
                "window_action": {"type": "string"},
                "direction": {"type": "string"},
                "step": {"type": "integer"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "delta_pct": {"type": "integer"},
                "window_state": {"type": "string"},
                "scenario": {"type": "string"},
                "diff": {"type": "boolean"},
                "no_browser": {"type": "boolean"},
                "fix": {"type": "boolean"},
                "pack": {"type": "string"},
                "owner": {"type": "string"},
                "topic": {"type": "string"},
                "role": {"type": "string"},
                "session_id": {"type": "string"},
                "identifier": {"type": "string"},
                "title": {"type": "string"},
                "purpose": {"type": "string"},
                "source": {"type": "string"},
                "outcome": {"type": "string"},
                "code": {"type": "string"},
                "path": {"type": "string"},
                "file": {"type": "string"},
                "stale_hours": {"type": "number"},
                "child_stale_hours": {"type": "number"},
                "compact": {"type": "boolean"},
                "since_hash": {"type": "string"},
                "hours": {"type": "number"},
                "apply": {"type": "boolean"},
                "execute": {"type": "boolean"},
                "train": {"type": "boolean"},
                "max_slots": {"type": "integer"},
                "max_age_hours": {"type": "number"},
                "include_context": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
]


def _conn():
    conn = db.connect()
    db.init_db(conn)
    agents.ensure_agents(conn)
    return conn


def _tool_result(obj, is_error=False):
    # Round 5 EK: Kompakt JSON serilestirme (indent=2 yerine separators) tum MCP yanitlarinda ~%35-40 token tasarrufu saglar
    txt = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return {"content": [{"type": "text", "text": txt}], "isError": bool(is_error)}


def _rpc_result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id, code, message):
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": int(code), "message": str(message)},
    }


def call_tool(name, args=None):
    config.reload_if_changed()
    args = args if isinstance(args, dict) else {}
    if name == "hajjbot_status":
        conn = _conn()
        try:
            g = core.guard(conn)
            if not args.get("include_next", False):
                g.pop("next_codes", None)
            else:
                g["next_codes"] = core.next_candidates(conn, limit=6, include_score=True)
            if args.get("include_watchdog", True):
                wd = watchdog_mod.check_health(conn)
                g["watchdog"] = {
                    "overall": wd["overall"],
                    "issues": wd["issues"],
                    "rebind_required": wd.get("rebind_required", False),
                    "opencode_automations_resumed": wd.get("opencode_automations_resumed"),
                    "detached_loops_active": wd.get("detached_loops_active", False),
                    "open_circuits_count": len(wd.get("open_circuits") or []),
                    "honesty_note": wd.get("honesty_note"),
                    "queue_age": wd.get("queue_age"),
                    "permanent_invalid_count": wd.get("permanent_invalid_count", 0),
                    "last_backup_age_hours": wd["last_backup_age_hours"],
                    "browse_relay_ok": wd["browse_relay_ok"],
                }
            cur_ep = read_mcp_epoch()
            code_chg = _code_changed_since_start()
            ep_stale = bool(cur_ep["epoch"] > _BOOT_EPOCH)
            g["server_meta"] = {
                "pid": os.getpid(),
                "started_at": _STARTED_AT,
                "uptime_seconds": round(time.monotonic() - _STARTED_MONO, 1),
                "version": str(config.CONFIG.get("version") or __version__),
                "boot_epoch": _BOOT_EPOCH,
                "current_epoch": cur_ep["epoch"],
                "code_changed_since_start": code_chg,
                "stale_mcp_connection": bool(code_chg or ep_stale),
                "recommended_action": "reload_mcp_or_cli_fallback" if (code_chg or ep_stale) else "none",
            }
            return _tool_result(g)
        finally:
            conn.close()

    if name == "hajjbot_watchdog":
        from . import token_economy

        conn = _conn()
        try:
            if args.get("heal") or args.get("rearm"):
                res = watchdog_mod.heal(
                    conn,
                    rearm=bool(args.get("rearm", False)),
                    targets=args.get("targets")
                    if isinstance(args.get("targets"), list)
                    else None,
                )
            else:
                res = watchdog_mod.check_health(conn)
                if args.get("compact"):
                    res = token_economy.compact_watchdog_payload(res)
                if args.get("since_hash"):
                    res = token_economy.delta_envelope("watchdog", res, since_hash=str(args["since_hash"]))
            return _tool_result(res)
        finally:
            conn.close()

    if name == "hajjbot_live":
        conn = _conn()
        try:
            return _tool_result(live_mod.api_live(conn))
        finally:
            conn.close()

    if name == "hajjbot_next":
        conn = _conn()
        try:
            lim = int(args.get("limit") or config.PACE["max_codes_per_run"])
            lim = max(1, min(30, lim))
            scores = bool(args.get("scores", True))
            tr_only = args.get("tr_only", None)
            return _tool_result(
                core.next_candidates(conn, limit=lim, include_score=scores, tr_only=tr_only)
            )
        finally:
            conn.close()

    if name == "hajjbot_check_codes":
        codes = list(args.get("codes") or [])
        if args.get("text"):
            codes.extend(ingest_mod.extract_codes(str(args["text"])))
        conn = _conn()
        try:
            return _tool_result(ingest_mod.check_known_codes(conn, codes))
        finally:
            conn.close()

    if name == "hajjbot_channels":
        action = str(args.get("action") or "list").strip().lower()
        if action == "list":
            return _tool_result(comptia_mod.channels_info())
        if action == "configure":
            ch = str(args.get("channel") or "").strip()
            if not ch:
                return _tool_result({"error": "channel alani zorunlu"}, is_error=True)
            return _tool_result(
                comptia_mod.configure_channel(
                    ch,
                    chat_name=args.get("chat_name"),
                    created=args.get("created"),
                    icon_set=args.get("icon_set"),
                )
            )
        if action == "send":
            item = comptia_mod.queue_message(
                str(args.get("text") or ""),
                kind=str(args.get("kind") or "manual"),
                channel=args.get("channel"),
            )
            return _tool_result(
                {"ok": bool(item), "queued": item}, is_error=not bool(item)
            )
        if action == "ack_outbox":
            return _tool_result(comptia_mod.ack_outbox(args.get("ids") or []))
        if action == "integrity":
            wh = args.get("window_hours", 24)
            return _tool_result(comptia_mod.outbox_integrity_audit(window_hours=wh))
        if action == "resolve_losses":
            return _tool_result(
                comptia_mod.resolve_outbox_losses(
                    reason=str(args.get("reason") or "verified_fix"),
                    ids=args.get("ids"),
                    before_ts=args.get("before_ts"),
                )
            )
        if action == "bridge_meta":
            return _tool_result(comptia_mod.bridge_script_meta())
        if action == "channel_discipline":
            return _tool_result(comptia_mod.channel_discipline_audit())
        if action == "agents_chat_setup":
            return _tool_result(comptia_mod.prepare_agents_chat_setup())
        if action == "coalesce":
            return _tool_result(
                comptia_mod.coalesce_redundant_outbox(
                    keep_latest_opencode=int(args.get("keep_opencode") or 1),
                    dry_run=not bool(args.get("apply", False)),
                )
            )
        return _tool_result({"error": "Bilinmeyen action: " + action}, is_error=True)

    if name == "hajjbot_groups_search":
        conn = _conn()
        try:
            where, qargs = [], []
            if args.get("status"):
                where.append("status=?")
                qargs.append(str(args["status"]))
            if args.get("lang"):
                where.append("COALESCE(NULLIF(lang,''),'?')=?")
                qargs.append(str(args["lang"]))
            if args.get("q"):
                like = "%" + str(args["q"]).strip() + "%"
                where.append(
                    "(code LIKE ? OR name LIKE ? OR region LIKE ? OR source LIKE ? OR note LIKE ?)"
                )
                qargs.extend([like] * 5)
            w = (" WHERE " + " AND ".join(where)) if where else ""
            sort = str(args.get("sort") or "recent")
            order = " ORDER BY COALESCE(checked_at,'') DESC, id DESC"
            if sort == "default":
                order = " ORDER BY id ASC"
            elif sort == "name":
                order = " ORDER BY name COLLATE NOCASE ASC, id ASC"
            lim = max(1, min(100, int(args.get("limit") or 20)))
            total = conn.execute("SELECT COUNT(*) c FROM groups" + w, qargs).fetchone()[
                "c"
            ]
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT code,name,status,lang,region,source,checked_at,found_at,note FROM groups"
                    + w
                    + order
                    + " LIMIT ?",
                    qargs + [lim],
                ).fetchall()
            ]
            return _tool_result({"total": total, "returned": len(rows), "items": rows})
        finally:
            conn.close()

    if name == "hajjbot_cli":
        argv = args.get("args")
        if not isinstance(argv, list) or not argv:
            return _tool_result({"error": "args dizisi zorunlu"}, is_error=True)
        cmd0 = str(argv[0])
        if cmd0 == "backup":
            conn = _conn()
            try:
                tag = "mcp"
                if "--tag" in argv:
                    idx = argv.index("--tag")
                    if idx + 1 < len(argv):
                        tag = str(argv[idx + 1])
                return _tool_result(maintenance.backup_db(conn, tag=tag))
            finally:
                conn.close()
        if cmd0 == "maintain":
            conn = _conn()
            try:
                return _tool_result(maintenance.maintain(conn, tag="mcp"))
            finally:
                conn.close()
        handled, payload, _ = cli_mod.execute_fast([str(x) for x in argv])
        if not handled:
            return _tool_result(
                {
                    "error": "Bu CLI komutu hizli RPC'de desteklenmiyor: "
                    + " ".join(map(str, argv))
                },
                is_error=True,
            )
        return _tool_result(payload)

    if name == "hajjbot_automations":
        action = str(args.get("action") or "spec").strip().lower()
        if action == "spec":
            return _tool_result(automations_plan.get_rebind_plan())
        if action == "verify":
            return _tool_result(automations_plan.verify_bindings())
        if action == "prompt_audit":
            return _tool_result(automations_plan.audit_live_automation_prompts())
        if action == "bind":
            return _tool_result(
                automations_plan.bind_automation(
                    str(args.get("key") or ""),
                    str(args.get("automation_id") or ""),
                    session=args.get("session"),
                    interval_minutes=args.get("interval_minutes"),
                )
            )
        return _tool_result({"error": "Bilinmeyen action: " + action}, is_error=True)

    if name == "hajjbot_tab_lease":
        action = str(args.get("action") or "status").strip().lower()
        conn = _conn()
        try:
            if action == "status":
                return _tool_result(tab_lease_mod.status(conn))
            if action == "acquire":
                return _tool_result(
                    tab_lease_mod.acquire(
                        conn,
                        str(args.get("owner") or ""),
                        token=args.get("token"),
                        lease_seconds=int(args.get("lease_seconds") or 120),
                        purpose=str(args.get("purpose") or ""),
                        tab_id=args.get("tab_id"),
                        enqueue_if_busy=not bool(args.get("fail_fast", False)),
                    )
                )
            if action == "try_acquire":
                return _tool_result(
                    tab_lease_mod.try_acquire(
                        conn,
                        str(args.get("owner") or ""),
                        token=args.get("token"),
                        lease_seconds=int(args.get("lease_seconds") or 120),
                        purpose=str(args.get("purpose") or ""),
                        tab_id=args.get("tab_id"),
                    )
                )
            if action == "heartbeat":
                return _tool_result(
                    tab_lease_mod.heartbeat(
                        conn,
                        str(args.get("owner") or ""),
                        str(args.get("token") or ""),
                        lease_seconds=int(args.get("lease_seconds") or 120),
                        tab_id=args.get("tab_id"),
                        tab_state=args.get("state"),
                        tab_url=args.get("url"),
                    )
                )
            if action == "release":
                return _tool_result(
                    tab_lease_mod.release(
                        conn,
                        str(args.get("owner") or ""),
                        token=args.get("token"),
                        force=bool(args.get("force", False)),
                    )
                )
            if action == "observe":
                return _tool_result(
                    tab_lease_mod.observe_tab(
                        conn,
                        tab_id=args.get("tab_id"),
                        url=str(args.get("url") or ""),
                        state_hint=str(args.get("state") or "ok"),
                        observer=str(args.get("owner") or "mcp"),
                        authorized_change=bool(args.get("authorized", False)),
                    )
                )
            return _tool_result({"error": "Bilinmeyen action: " + action}, is_error=True)
        finally:
            conn.close()

    if name == "hajjbot_bus":
        action = str(args.get("action") or "tail").strip().lower()
        if action == "tail":
            # Round 9 Bulgu F2: MCP tail varsayilan compact=True (-%93.4 token); tam chat_tail icin compact=False
            is_comp = True if args.get("compact") is None else bool(args.get("compact"))
            return _tool_result(bus_mod.tail_messages(limit=int(args.get("limit") or 20), compact=is_comp))
        if action == "inbox":
            return _tool_result(bus_mod.read_inbox(str(args.get("role") or ""), limit=int(args.get("limit") or 30)))
        if action == "drain":
            return _tool_result(
                bus_mod.drain_inbox(
                    str(args.get("role") or ""),
                    ack=bool(args.get("ack", True)),
                    limit=int(args.get("limit") or 30),
                )
            )
        if action == "verify_integrity":
            return _tool_result(bus_mod.verify_chat_integrity())
        if action == "recover":
            return _tool_result(bus_mod.recover_chat_log(dry_run=bool(args.get("dry_run", False))))
        if action == "migration_status":
            return _tool_result(bus_mod.migration_status())
        conn = _conn()
        try:
            if action == "post":
                return _tool_result(
                    bus_mod.post_message(
                        str(args.get("role") or ""),
                        str(args.get("session_id") or ""),
                        str(args.get("text") or ""),
                        tag=str(args.get("tag") or "GOZLEM"),
                        target=args.get("target"),
                        decision=args.get("decision"),
                        reason=args.get("reason"),
                        sync_wa=bool(args.get("sync_wa", False)),
                        conn=conn,
                    )
                )
            if action == "alarm":
                return _tool_result(
                    bus_mod.route_alarm(
                        conn,
                        str(args.get("role") or "DENETCI"),
                        str(args.get("session_id") or ""),
                        str(args.get("title") or ""),
                        evidence=str(args.get("evidence") or ""),
                        recommendation=str(args.get("recommendation") or ""),
                        severity=str(args.get("severity") or "P1"),
                        cooldown_minutes=int(args.get("cooldown_minutes") or 60),
                    )
                )
            if action == "resilient_alert":
                return _tool_result(
                    bus_mod.send_resilient_alert(
                        conn,
                        str(args.get("role") or "DENETCI"),
                        str(args.get("session_id") or ""),
                        str(args.get("title") or ""),
                        evidence=str(args.get("evidence") or ""),
                        recommendation=str(args.get("recommendation") or ""),
                        severity=str(args.get("severity") or "P1"),
                        cooldown_minutes=int(args.get("cooldown_minutes") or 60),
                    )
                )
            if action == "nudge":
                return _tool_result(
                    bus_mod.nudge_agent(
                        conn,
                        str(args.get("role") or "KOORDINATOR"),
                        str(args.get("session_id") or ""),
                        str(args.get("target") or ""),
                        str(args.get("reason") or args.get("text") or ""),
                        cooldown_minutes=int(args.get("cooldown_minutes") or 15),
                    )
                )
            if action == "standup":
                return _tool_result(
                    bus_mod.daily_standup(
                        conn,
                        sender_role=str(args.get("role") or "KOORDINATOR"),
                        session_id=args.get("session_id"),
                        force=bool(args.get("force", False)),
                    )
                )
            if action == "signature_audit":
                return _tool_result(bus_mod.signature_compliance_audit())
            return _tool_result({"error": "Bilinmeyen action: " + action}, is_error=True)
        finally:
            conn.close()

    if name == "hajjbot_fleet":
        action = str(args.get("action") or "overview").strip().lower()
        if action == "identities_sync":
            return _tool_result(identities_mod.sync_registry_and_map())
        if action == "identities_register":
            return _tool_result(
                identities_mod.register_agent(
                    str(args.get("role") or ""),
                    str(args.get("session_id") or ""),
                    purpose=str(args.get("purpose") or ""),
                    title=str(args.get("title") or ""),
                )
            )
        if action in ("pin", "unpin"):
            return _tool_result(
                identities_mod.set_session_pin(
                    str(args.get("identifier") or args.get("session_id") or args.get("role") or ""),
                    protected=(action == "pin"),
                )
            )
        if action == "role_contracts":
            return _tool_result({"ok": True, "contracts": identities_mod.ROLE_CONTRACTS})
        if action == "lifecycle_audit":
            return _tool_result(
                identities_mod.session_lifecycle_audit(
                    stale_hours=float(args.get("stale_hours") or 48.0),
                    child_stale_hours=float(args.get("child_stale_hours") or 12.0),
                )
            )
        if action == "screenshot_audit":
            from . import screenshot_guard

            target_p = str(args.get("path") or r"C:\COMPUTERUSEAGENT\ajanslar-raporu\screenshots")
            p_obj = Path(target_p)
            if p_obj.is_file():
                return _tool_result(screenshot_guard.verify_screenshot(p_obj))
            return _tool_result(screenshot_guard.audit_directory(p_obj))
        conn = _conn()
        try:
            if action == "overview":
                from . import token_economy

                fl = web_mod.api_fleet(conn)
                if args.get("compact"):
                    fl = token_economy.compact_fleet_payload(fl)
                if args.get("since_hash"):
                    fl = token_economy.delta_envelope("fleet", fl, since_hash=str(args["since_hash"]))
                return _tool_result(fl)
            if action == "token_economy":
                from . import token_economy

                hrs = float(args.get("hours") or 24)
                rep = token_economy.measure_role_token_budget(hours=hrs)
                if args.get("include_context"):
                    rep["context_bloat_audit"] = token_economy.session_context_bloat_audit(hours=hrs)
                return _tool_result(rep)
            if action == "context_audit":
                from . import token_economy

                return _tool_result(token_economy.session_context_bloat_audit(hours=float(args.get("hours") or 24)))
            if action == "claim_research_batch":
                from . import research as research_mod

                return _tool_result(
                    research_mod.claim_research_batch(
                        conn,
                        max_slots=args.get("max_slots"),
                        compact=bool(args.get("compact", True)),
                    )
                )
            if action == "reconcile_snapshot":
                from . import reconcile as rec_mod

                return _tool_result(
                    rec_mod.reconcile_snapshot_to_db(
                        conn,
                        snapshot_path=args.get("file") or args.get("path") or None,
                        apply=bool(args.get("apply", False)),
                    )
                )
            if action == "doctor":
                from . import doctor as doc_mod

                return _tool_result(doc_mod.run_doctor(conn, fix=bool(args.get("fix", False))))
            if action == "query_intel":
                from . import query_intel as qi_mod

                return _tool_result(qi_mod.diagnose_pack_yield(conn, pack=args.get("pack") or None))
            if action == "research_policy":
                return _tool_result({"ok": True, "policy": agents.get_research_policy(conn)})
            if action == "context_budgets":
                from . import token_economy

                return _tool_result(token_economy.context_budget_compliance_report(hours=float(args.get("hours") or 24)))
            if action == "auth_assist":
                from . import wa_auth_assist

                return _tool_result(wa_auth_assist.auth_assist_status(conn))
            if action == "loop_conflicts":
                from . import loops as loops_mod

                return _tool_result(loops_mod.audit_loop_vs_automation_conflicts())
            if action == "wa_skip_check":
                return _tool_result(tab_lease_mod.should_skip_wa_turn(conn, str(args.get("owner") or "bridge")))
            if action == "zero_llm":
                from . import zero_llm

                rl = str(args.get("role") or "summary")
                if rl == "summary":
                    return _tool_result(zero_llm.gate_summary(conn))
                return _tool_result(zero_llm.evaluate_turn(conn, rl, execute_deterministic=bool(args.get("execute", False))))
            if action == "outcome_model":
                from . import outcome_learner

                if args.get("train"):
                    return _tool_result(outcome_learner.train_outcome_model(conn))
                m = outcome_learner.load_outcome_model(conn)
                return _tool_result({"ok": True, **{k: v for k, v in m.items() if k != "known_member_names"}, "known_member_names_count": m.get("known_member_names_count", 0)})
            if action == "pin_visibility":
                return _tool_result(identities_mod.pin_visibility_report())
            if action == "prune_children":
                return _tool_result(identities_mod.auto_prune_child_sessions(max_age_hours=float(args.get("max_age_hours") or 6.0), apply=bool(args.get("apply", False))))
            if action == "topics_benchmark":
                from . import topics as topics_mod

                return _tool_result(topics_mod.evaluate_topic_readiness(conn))
            if action == "batch_capture_spec":
                from . import screenshot_guard

                return _tool_result(screenshot_guard.build_batch_capture_spec())
            if action == "extension_lifecycle":
                from . import browse_health

                return _tool_result(browse_health.extension_lifecycle_report(run_cli_status=False))
            if action == "efficiency":
                return _tool_result(efficiency_mod.compute_agent_metrics(conn))
            if action == "db_hygiene":
                return _tool_result(maintenance.db_hygiene_report(conn))
            if action == "browse_health":
                from . import browse_health

                return _tool_result(browse_health.check_relay_health(run_cli_status=True))
            if action == "browse_probe":
                from . import browse_health

                hlth = browse_health.check_relay_health(run_cli_status=True, run_probe=True)
                alarm = browse_health.notify_auditor_if_unhealthy(conn, hlth, probe=hlth.get("probe"))
                return _tool_result({**hlth, "alarm": alarm})
            if action == "browse_heal":
                from . import browse_health

                return _tool_result(browse_health.heal_relay(conn=conn, force=False, smoke_test=True))
            if action == "mcp_health":
                return _tool_result(mcp_health_report(include_processes=True))
            if action == "research_backpressure":
                return _tool_result(efficiency_mod.research_backpressure_status(conn))
            if action == "source_diversity":
                return _tool_result(efficiency_mod.source_diversity_report(conn))
            if action == "capture_plan":
                from . import screenshot_guard

                return _tool_result(screenshot_guard.build_capture_plan())
            if action == "cadence_audit":
                return _tool_result(efficiency_mod.cadence_alignment_audit(conn))
            if action == "outbox_integrity":
                return _tool_result(comptia_mod.outbox_integrity_audit())
            if action == "validate_capacity":
                from . import validate as val_mod

                return _tool_result(val_mod.recommended_validate_capacity(conn))
            if action == "topics_list":
                from . import topics as topics_mod

                return _tool_result({"ok": True, "active": topics_mod.get_active_topic(conn)["slug"], "topics": topics_mod.list_topics()})
            if action == "topics_active":
                from . import topics as topics_mod

                return _tool_result({"ok": True, "topic": topics_mod.get_active_topic(conn)})
            if action == "topics_use":
                from . import topics as topics_mod

                return _tool_result(topics_mod.set_active_topic(conn, str(args.get("topic") or "")))
            if action == "topics_recipes":
                from . import topics as topics_mod

                t_slug = str(args.get("topic") or topics_mod.get_active_topic(conn)["slug"])
                return _tool_result(topics_mod.build_topic_recipes(t_slug))
            if action == "record_source":
                return _tool_result(
                    efficiency_mod.record_source_outcome(
                        conn,
                        str(args.get("source") or ""),
                        outcome=str(args.get("outcome") or "ok"),
                    )
                )
            if action == "gate_check":
                row = conn.execute(
                    "SELECT code, name, hint, note, region, source FROM groups WHERE code=?",
                    (str(args.get("code") or ""),),
                ).fetchone()
                if not row:
                    return _tool_result({"error": "kod bulunamadi"}, is_error=True)
                return _tool_result(efficiency_mod.check_join_quality_gate(dict(row)))
            if action == "layout_audit":
                from . import screen_layout

                return _tool_result(screen_layout.audit_live_desktop())
            if action == "layout_profiles":
                from . import screen_layout

                return _tool_result(screen_layout.get_profiles_spec())
            if action == "layout_apply":
                from . import screen_layout

                return _tool_result(
                    screen_layout.apply_live_profile(
                        profile_name=str(args.get("profile") or "tri-command"),
                        tidy=True,
                        focus_app=args.get("focus") or None,
                    )
                )
            if action == "layout_tidy":
                from . import screen_layout

                return _tool_result(screen_layout.tidy_live_desktop())
            if action == "layout_scenarios":
                from . import screen_layout

                if args.get("scenario"):
                    return _tool_result(screen_layout.recommend_profile_for_scenario(args["scenario"]))
                return _tool_result({"ok": True, "scenarios": screen_layout.SCENARIO_ROUTING})
            if action == "layout_watch":
                from . import live_screen

                return _tool_result(
                    live_screen.live_monitor_tick(
                        include_browser=not bool(args.get("no_browser", False)),
                        capture_diff=bool(args.get("diff", False)),
                    )
                )
            if action == "layout_window":
                from . import screen_layout

                wa_act = str(args.get("window_action") or "").strip().lower()
                app = str(args.get("app") or "").strip()
                if wa_act == "move":
                    return _tool_result(screen_layout.move_window(app, x=args.get("x"), y=args.get("y")))
                if wa_act == "resize":
                    return _tool_result(screen_layout.resize_window(app, width=args.get("width"), height=args.get("height")))
                if wa_act == "slide":
                    return _tool_result(screen_layout.slide_window(app, direction=args.get("direction", "right"), step=int(args.get("step") or 120)))
                if wa_act == "scale":
                    return _tool_result(screen_layout.scale_window(app, delta_pct=int(args.get("delta_pct") or 15)))
                if wa_act == "state":
                    return _tool_result(screen_layout.set_window_state(app, state=args.get("window_state", "restore")))
                if wa_act == "swap":
                    return _tool_result(screen_layout.swap_windows(app, str(args.get("app_b") or "")))
                return _tool_result({"ok": False, "error": "Gecersiz window_action: " + wa_act}, is_error=True)
            if action == "link_registry":
                from . import link_registry

                if args.get("code"):
                    blk, rsn, ent = link_registry.is_blocked_for_join(args["code"], conn=conn)
                    return _tool_result({"ok": True, "code": args["code"], "blocked": blk, "reason": rsn, "entry": ent})
                return _tool_result(link_registry.registry_stats())
            if action == "prompt_audit":
                return _tool_result(automations_plan.audit_live_automation_prompts())
            if action == "token_diet":
                from . import token_economy

                return _tool_result(token_economy.per_turn_token_diet_report(conn=conn, hours=float(args.get("hours") or 24)))
            if action == "compaction_plan":
                from . import token_economy

                return _tool_result(token_economy.session_compaction_plan(hours=float(args.get("hours") or 24)))
            if action == "screenshot_prune_dupes":
                from . import screenshot_guard

                target_p = str(args.get("path") or r"C:\COMPUTERUSEAGENT\ajanslar-raporu")
                return _tool_result(screenshot_guard.prune_duplicate_screenshots(target_p, dry_run=not bool(args.get("apply", False))))
            if action == "browse_capabilities":
                from . import browse_health

                return _tool_result(browse_health.browse_capabilities_report())
            if action == "restore_drill":
                return _tool_result(maintenance.restore_drill(conn=conn))
            if action == "log_retention":
                return _tool_result(maintenance.enforce_log_retention(dry_run=not bool(args.get("apply", False))))
            if action == "unified_messaging":
                return _tool_result(comptia_mod.unified_messaging_integrity_audit(window_hours=24))
            if action == "query_feedback":
                from . import query_intel as qi_mod

                return _tool_result(qi_mod.closed_loop_rotation_feedback(conn))
            if action == "extract_code_plan":
                from . import reconcile as rec_mod

                return _tool_result(rec_mod.build_code_extraction_plan(conn, max_items=int(args.get("limit") or 30)))
            if action == "child_policy":
                return _tool_result(identities_mod.child_session_policy_eval())
            if action == "topics_dashboard":
                from . import topics as topics_mod

                return _tool_result(topics_mod.topic_yield_dashboard(conn))
            if action == "topics_calendar":
                from . import topics as topics_mod

                return _tool_result(topics_mod.topic_discovery_calendar(conn))
            if action == "screenshot_capture":
                from . import screenshot_service

                return _tool_result(screenshot_service.capture_on_demand(target=str(args.get("target") or "desktop")))
            if action == "daily_digest":
                from . import daily_digest

                return _tool_result(daily_digest.build_daily_digest(conn))
            if action == "funnel":
                return _tool_result(efficiency_mod.live_funnel_snapshot(conn))
            if action == "refresh_tr_pool":
                from . import priority

                return _tool_result(priority.refresh_tr_eligible_pool(conn, limit=int(args.get("limit") or 30)))
            if action == "tr_lang_edges":
                from . import priority

                return _tool_result(priority.diagnose_tr_lang_edges(conn))
            if action == "unified_chrome_wa_health":
                from . import browse_health

                return _tool_result(browse_health.unified_chrome_wa_health(run_cli_status=bool(args.get("cli_status", False))))
            if action == "skip_breakdown":
                return _tool_result(efficiency_mod.run_skip_breakdown(conn, limit=int(args.get("limit") or 300)))
            if action == "modal_analytics":
                return _tool_result(efficiency_mod.modal_outcome_analytics(conn, hours=float(args.get("hours") or 24.0)))
            if action == "tr_discovery_queries":
                from . import tr_discovery

                return _tool_result(
                    tr_discovery.build_tr_discovery_queries(
                        conn,
                        limit=int(args.get("limit") or 18),
                        apply_guard=bool(args.get("guard", False)),
                    )
                )
            if action == "tr_discovery_browse_plan":
                from . import tr_discovery

                return _tool_result(tr_discovery.build_browse_engine_plan(conn, limit=int(args.get("limit") or 8)))
            if action == "tr_discovery_wave":
                from . import tr_discovery

                arms_arg = args.get("arms") or ["directories", "tme_web", "serp_html"]
                if isinstance(arms_arg, str):
                    arms_arg = [x.strip() for x in arms_arg.split(",") if x.strip()]
                return _tool_result(
                    tr_discovery.run_tr_discovery_wave(
                        conn,
                        arms=tuple(arms_arg),
                        max_dir_urls=int(args.get("max_dirs") or 10),
                        max_tme_urls=int(args.get("max_tme") or 6),
                        max_serp_queries=int(args.get("max_serp") or 6),
                        follow_result_pages=int(args.get("follow") or 4),
                        write_outbox=bool(args.get("write_outbox", False)),
                    )
                )
            if action == "linked_devices":
                from . import linked_devices

                return _tool_result(linked_devices.inventory_status())
            if action == "cadence_plan":
                from . import cadence_scaler

                return _tool_result(cadence_scaler.compute_cadence_plan(conn))
            if action == "schema_audit":
                return _tool_result(web_mod.api_schema_consistency_audit(conn))
            if action == "self_heal_browse":
                from . import browse_health

                return _tool_result(browse_health.extension_self_heal_cycle(conn=conn))
            if action == "link_health_probe":
                from . import link_health

                return _tool_result(link_health.probe_pending_health(conn, limit=int(args.get("limit") or 15), apply=bool(args.get("apply", False))))
            if action == "coord_brief":
                from .agents_r11 import koordinator as r11_kor

                return _tool_result(r11_kor.coordinator_brief(conn))
            if action == "pre_resume":
                from .agents_r11 import koordinator as r11_kor

                return _tool_result(r11_kor.pre_resume_readiness_check(conn))
            if action == "channels_telemetry":
                from .agents_r11 import kopru as r11_kop

                return _tool_result(r11_kop.channel_delivery_telemetry())
            if action == "join_funnel":
                from .agents_r11 import join_agent as r11_j

                return _tool_result(r11_j.join_funnel_analytics(conn))
            if action == "validate_diagnose":
                from .agents_r11 import validate_agent as r11_v

                return _tool_result(r11_v.diagnose_unchecked_pool(conn))
            if action == "research_scorecard":
                from .agents_r11 import arastirma as r11_a

                return _tool_result(r11_a.pack_roi_scorecard(conn))
            if action == "lists_audit":
                from .agents_r11 import liste as r11_l

                return _tool_result(r11_l.audit_lists_inventory(conn))
            if action == "usage_forecast":
                from .agents_r11 import izleme as r11_i

                return _tool_result(r11_i.burn_rate_forecast())
            if action == "hygiene_audit":
                from .agents_r11 import temizlik as r11_t

                return _tool_result(r11_t.hygiene_disk_audit())
            if action == "sla_scorecard":
                from . import fleet_intel

                return _tool_result(fleet_intel.fleet_sla_scorecard(conn))
            if action == "savings_sim":
                from . import fleet_intel

                return _tool_result(fleet_intel.token_savings_simulator(conn, hours=float(args.get("hours") or 24)))
            if action == "migration_bundle":
                from . import fleet_intel

                return _tool_result(fleet_intel.automation_migration_bundle(write_plan=bool(args.get("apply", False))))
            if action == "fleet_timeline":
                from . import fleet_intel

                return _tool_result(fleet_intel.cross_agent_event_timeline(conn, limit=int(args.get("limit") or 40)))
            if action == "phase_b_matrix":
                from . import fleet_intel

                return _tool_result(fleet_intel.phase_b_matrix_summary())
            if action == "backup_retention":
                from . import fleet_intel

                return _tool_result(fleet_intel.backup_smart_retention(keep_recent=int(args.get("limit") or 15), dry_run=not bool(args.get("apply", False))))
            if action == "data_quality":
                from . import data_quality

                if bool(args.get("apply", False)):
                    return _tool_result(data_quality.heal_data_quality(conn, apply=True))
                return _tool_result(data_quality.audit_data_quality(conn))
            if action == "fleet_simulate":
                from . import fleet_simulator

                return _tool_result(fleet_simulator.run_e2e_fleet_simulation(conn, include_restore_drill=not bool(args.get("no_browser", False))))
            if action == "fleet_predict":
                from . import anomaly_predictor

                return _tool_result(anomaly_predictor.predict_fleet_anomalies(conn))
            if action == "r14_telemetry":
                from .agents_r14 import a14_koordinator

                return _tool_result(a14_koordinator.fleet_r14_telemetry_summary(conn))
            if action == "r14_mesh":
                mp = config.ROOT / "logs" / "round14-full-mesh-matrix.json"
                if not mp.exists():
                    return _tool_result({"ok": False, "exists": False})
                md = json.loads(mp.read_text(encoding="utf-8"))
                out = {k: v for k, v in md.items() if k not in ("pairs", "matrix")}
                out["pairs_count"] = len(md.get("pairs") or [])
                out["matrix_roles"] = len(md.get("matrix") or {})
                return _tool_result(out)
            if action == "r14_autonomy":
                ap = config.ROOT / "logs" / "round14-autonomy-proofs.json"
                if not ap.exists():
                    return _tool_result({"ok": False, "exists": False})
                return _tool_result(json.loads(ap.read_text(encoding="utf-8")))
            if action == "r14_presence":
                from . import comm_v2

                return _tool_result(comm_v2.presence_audit())
            if action == "r14_decisions":
                from . import autonomy_core

                return _tool_result(autonomy_core.list_decisions(role=args.get("role") or None, limit=int(args.get("limit") or 50)))
            if action == "r14_m5_queue":
                from . import autonomy_core

                return _tool_result(autonomy_core.list_m5_approval_cards())
            if action == "control_plane_status":
                from . import opencode_control

                return _tool_result(opencode_control.fleet_control_plane_status(conn, include_context=bool(args.get("include_context", False))))
            if action == "control_plane_audit":
                from . import execution_plane

                return _tool_result(
                    {
                        "ok": True,
                        "summary": execution_plane.audit_summary(hours=float(args.get("hours") or 24)),
                        "tail": execution_plane.read_audit_tail(limit=int(args.get("limit") or 30)),
                    }
                )
            if action == "control_plane_surfaces":
                from . import execution_plane

                return _tool_result(execution_plane.audit_direct_execution_surfaces())
            if action == "control_plane_stop_momentum":
                from . import opencode_control

                return _tool_result(opencode_control.detect_stop_momentum_sessions(include_context=bool(args.get("include_context", False))))
            if action == "opencode_dispatch":
                from . import opencode_control

                return _tool_result(
                    opencode_control.dispatch_session_prompt(
                        str(args.get("role") or args.get("session_id") or args.get("target") or ""),
                        str(args.get("text") or ""),
                        delivery=str(args.get("delivery") or "steer"),
                        resume=bool(args.get("resume", True)),
                        force_quota=bool(args.get("force_quota", False)),
                        caller_note="mcp_hajjbot_fleet",
                    )
                )
            if action == "opencode_compact":
                from . import opencode_control

                return _tool_result(
                    opencode_control.compact_agent_session(
                        str(args.get("role") or args.get("session_id") or args.get("target") or ""),
                        delivery=str(args.get("delivery") or "queue"),
                    )
                )
            if action == "opencode_automation":
                from . import opencode_control

                return _tool_result(
                    opencode_control.automation_action(
                        str(args.get("identifier") or args.get("target") or args.get("role") or ""),
                        action=str(args.get("op_action") or "resume"),
                        dry_run=not bool(args.get("apply", False)),
                    )
                )
            if action == "opencode_observe":
                from . import opencode_control

                return _tool_result(
                    opencode_control.observe_opencode_execution(
                        str(args.get("role") or args.get("session_id") or args.get("target") or "KOPRU"),
                        include_context=not bool(args.get("no_browser", False)),
                    )
                )
            if action == "machines_inventory":
                from . import fleet_machines

                return _tool_result(fleet_machines.machines_inventory())
            if action == "machines_probe":
                from . import fleet_machines

                return _tool_result(fleet_machines.probe_all_machines())
            if action == "permissions_matrix":
                from . import identities

                return _tool_result(identities.render_fleet_permissions_matrix())
            if action in ("fleet_17_verify", "fleet_20_verify"):
                from . import opencode_control

                return _tool_result(
                    opencode_control.verify_all_20_agents_live(
                        conn=conn, include_context=bool(args.get("include_context", False))
                    )
                )
            if action == "opencode_auto_compact":
                from . import opencode_control

                return _tool_result(
                    opencode_control.auto_compact_bloated_sessions(
                        threshold_tokens=int(args.get("limit") or 220000),
                        dry_run=not bool(args.get("apply", False)),
                    )
                )
            if action == "r18_evals":
                from . import r18_task_bench

                return _tool_result(r18_task_bench.evals_summary())
            if action == "fast_win":
                from . import fast_win32

                wact = str(args.get("window_action") or args.get("op_action") or "status").strip().lower()
                if wact == "layout":
                    return _tool_result(
                        fast_win32.apply_ergonomic_layout(
                            profile=str(args.get("profile") or "dual-chrome-ergonomic"),
                        )
                    )
                return _tool_result(
                    fast_win32.window_control(
                        app=str(args.get("app") or "opencode"),
                        action=wact,
                        x=args.get("x"),
                        y=args.get("y"),
                        width=args.get("width"),
                        height=args.get("height"),
                        direction=str(args.get("direction") or "down"),
                        step=int(args.get("step") or 120),
                        delta_pct=int(args.get("delta_pct") or 0),
                        ticks=int(args.get("ticks") or 5),
                    )
                )
            if action == "fast_screenshot":
                from . import fast_win32

                out_p = str(args.get("path") or args.get("file") or (config.ROOT / "logs" / "fast-mcp-shot.webp"))
                return _tool_result(
                    fast_win32.capture_screen_fast(
                        out_path=out_p,
                        fmt=str(args.get("fmt") or "auto"),
                        window_app=args.get("app") or None,
                        quality=int(args.get("quality") or 85),
                    )
                )
            if action == "chrome_wa_audit":
                from . import fast_win32

                return _tool_result(fast_win32.chrome_wa_attachment_audit())
            if action == "search_accel_status":
                from . import search_accelerator

                return _tool_result(search_accelerator.accelerator_status())
            if action == "search_accel_urls":
                from . import search_accelerator

                q = str(args.get("query") or args.get("text") or "").strip()
                if not q:
                    return _tool_result({"ok": False, "error": "query gerekli"}, is_error=True)
                return _tool_result({"ok": True, "query": q, "urls": search_accelerator.build_multi_engine_urls(q)})
            if action == "search_accel_cache":
                from . import search_accelerator

                q = str(args.get("query") or args.get("text") or "").strip()
                if not q:
                    return _tool_result({"ok": False, "error": "query gerekli"}, is_error=True)
                return _tool_result(
                    search_accelerator.cache_get(
                        q,
                        engine=str(args.get("engine") or "any"),
                        topic=str(args.get("topic") or "hac-umre"),
                    )
                )
            if action == "live_4x":
                from . import r19_4x_benchmark

                return _tool_result(r19_4x_benchmark.live_4x_cockpit(conn))
            if action == "r19_benchmarks":
                from . import r19_4x_benchmark

                if args.get("execute"):
                    return _tool_result(r19_4x_benchmark.run_4x_benchmarks(conn, run_ps_uia=False))
                return _tool_result(r19_4x_benchmark.load_benchmarks())
            if action == "r19_realwork":
                from . import r19_4x_benchmark

                return _tool_result(r19_4x_benchmark.load_20agent_realwork())
            if action == "fast_uia":
                from . import fast_uia

                return _tool_result(fast_uia.verify_opencode_fast(include_header=True))
            if action == "uia_inspect":
                from . import fast_uia

                return _tool_result(fast_uia.inspect_opencode_surfaces(max_nodes=int(args.get("limit") or 80)))
            if action == "uia_open_surface":
                from . import fast_uia

                return _tool_result(fast_uia.open_surface_fast(str(args.get("query") or args.get("text") or "")))
            if action == "fast_win_ergonomics":
                from . import fast_win32

                return _tool_result(fast_win32.audit_ergonomics())
            if action == "fast_win_snap":
                from . import fast_win32

                return _tool_result(fast_win32.snap_window(str(args.get("app") or "opencode"), preset=str(args.get("preset") or "oc-left-56")))
            if action == "fast_win_scroll_smooth":
                from . import fast_win32

                return _tool_result(
                    fast_win32.scroll_smooth(
                        str(args.get("app") or "opencode"),
                        direction=str(args.get("direction") or "down"),
                        ticks=int(args.get("ticks") or 5),
                        background=bool(args.get("background", False)),
                    )
                )
            if action == "live_telemetry":
                from . import live_telemetry

                return _tool_result(live_telemetry.telemetry_snapshot())
            if action == "live_diagnose":
                from . import live_telemetry

                return _tool_result(live_telemetry.diagnose_live_bottlenecks(conn))
            if action == "live_visual_watch":
                from . import live_telemetry

                return _tool_result(live_telemetry.live_visual_watch(window_app=args.get("app") or None))
            if action == "live_app_panel":
                from . import live_telemetry

                return _tool_result(live_telemetry.opencode_app_control_panel(conn, include_uia=bool(args.get("include_context", False))))
            if action == "search_accel_fts":
                from . import search_accelerator

                return _tool_result(
                    search_accelerator.fts_search(
                        str(args.get("query") or args.get("text") or ""),
                        limit=int(args.get("limit") or 8),
                        topic=args.get("topic") or None,
                    )
                )
            if action == "search_accel_expand":
                from . import search_accelerator

                q = str(args.get("query") or args.get("text") or "")
                return _tool_result({"ok": True, "query": q, "variants": search_accelerator.expand_search_queries(q, topic=str(args.get("topic") or "hac-umre"))})
            if action == "search_accel_topic_plan":
                from . import search_accelerator

                return _tool_result(search_accelerator.build_topic_search_plan(topic=str(args.get("topic") or "all")))
            if action == "channels_health_matrix":
                return _tool_result(comptia_mod.channels_health_matrix())
            if action == "group_inventory_fast":
                from . import priority

                return _tool_result(priority.group_inventory_fast(conn))
            if action == "join_eta_forecast":
                from . import priority

                return _tool_result(priority.join_eta_forecast(conn))
            if action == "fuzzy_group_search":
                from . import priority

                return _tool_result(priority.fuzzy_group_search(conn, str(args.get("query") or args.get("text") or ""), limit=int(args.get("limit") or 15)))
            if action == "r20_benchmarks":
                from . import r20_4x_suite

                if args.get("execute"):
                    return _tool_result(r20_4x_suite.run_r20_benchmarks(conn))
                return _tool_result(r20_4x_suite.load_r20_benchmarks())
            if action == "r20_realwork":
                from . import r20_4x_suite

                return _tool_result(r20_4x_suite.load_r20_agent_realwork())
            return _tool_result({"error": "Bilinmeyen action: " + action}, is_error=True)
        finally:
            conn.close()

    raise KeyError("Bilinmeyen arac: " + str(name))


def handle_message(msg):
    if not isinstance(msg, dict):
        return _rpc_error(None, -32600, "gecersiz JSON-RPC istegi")
    req_id = msg.get("id")
    method = msg.get("method")
    is_notif = req_id is None
    if not isinstance(method, str):
        return None if is_notif else _rpc_error(req_id, -32600, "method alani yok")
    if is_notif or method.startswith("notifications/"):
        return None

    try:
        if method == "initialize":
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            req_proto = str(params.get("protocolVersion") or "").strip()
            proto = req_proto if req_proto in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
            return _rpc_result(
                req_id,
                {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                    "instructions": SERVER_INSTRUCTIONS,
                },
            )
        if method == "ping":
            return _rpc_result(req_id, {})
        if method == "tools/list":
            return _rpc_result(req_id, {"tools": MCP_TOOLS})
        if method == "tools/call":
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            try:
                res = call_tool(params.get("name"), params.get("arguments") or {})
            except sqlite3.OperationalError as sqe:
                if "locked" in str(sqe).lower() or "busy" in str(sqe).lower():
                    time.sleep(0.15)
                    res = call_tool(params.get("name"), params.get("arguments") or {})
                else:
                    raise
            return _rpc_result(req_id, res)
        return _rpc_error(req_id, -32601, "yontem bulunamadi: " + method)
    except KeyError as e:
        return _rpc_error(req_id, -32602, str(e))
    except Exception as e:
        if method == "tools/call":
            from . import execution_plane

            if isinstance(e, execution_plane.ExecutionPlaneViolationError):
                return _rpc_result(req_id, _tool_result(e.to_dict(), is_error=True))
            return _rpc_result(req_id, _tool_result({"error": str(e)}, is_error=True))
        return _rpc_error(req_id, -32603, "dahili hata: " + str(e))


def serve_stdio():
    from . import execution_plane

    execution_plane.init_mcp_plane_from_parent()
    _start_parent_watchdog()
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(
        f"[hajjbot-mcp] stdio basladi v{__version__} (root: {config.ROOT})",
        file=sys.stderr,
        flush=True,
    )
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            resp = _rpc_error(None, -32700, "parse error: gecersiz JSON")
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        try:
            resp = handle_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except Exception:
            print(
                "[hajjbot-mcp] hata:\n" + traceback.format_exc(),
                file=sys.stderr,
                flush=True,
            )
            if isinstance(msg, dict) and msg.get("id") is not None:
                err_resp = _rpc_error(msg["id"], -32603, "dahili hata")
                sys.stdout.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
