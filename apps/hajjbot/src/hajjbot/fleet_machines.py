# -*- coding: utf-8 -*-
"""Round-17 (v2.28.0) Birlesik Makine & Uzak Isci Filo Yoneticisi (fleet_machines.py).

Kapsam (R17-B6):
- Yerel ana dugum (BASEMASKA), sahsi guclu laptop (XBASEMX), mobil operator (IPHONE173) ve
  OpenCode remote worker makinelerini (`opencode machine list/add`) tek catida toplar.
- AJAN-ALTYAPI-KITI profillerini (`profiles/work.json`, `profiles/personal.json`),
  Tailscale durumunu, `ajan-agentd` (127.0.0.1:28900) sagligini ve OpenCode makine listesini birlestirir.
- Tek-kullanimlik machine join string'lerini ASLA git/genel loga yazmaz; yalniz yerel
  git-ignored `logs/machine-join-<name>.txt` dosyasina kaydeder ve API yanitinda maskeler.
"""

import json
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

from . import config, opencode_client

KIT_PROFILES_DIR = Path(r"C:\COMPUTERUSEAGENT\AJAN-ALTYAPI-KITI-v3.2.0-IS-PC\profiles")


def _fleet_file():
    p = config.ROOT / "data" / "machines_fleet.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_kit_profiles():
    out = {}
    if not KIT_PROFILES_DIR.exists():
        return out
    for pf in sorted(KIT_PROFILES_DIR.glob("*.json")):
        if pf.name.startswith("_") or "schema" in pf.name:
            continue
        try:
            d = json.loads(pf.read_text(encoding="utf-8"))
            m = d.get("machine") or {}
            lbl = str(m.get("label") or pf.stem).upper()
            out[lbl] = {
                "profile": d.get("profile") or pf.stem,
                "label": lbl,
                "role": m.get("role") or pf.stem,
                "display_name": m.get("displayName") or lbl,
                "hostname": m.get("hostname") or lbl,
                "model": m.get("model") or "",
                "cpu": m.get("cpu") or "",
                "ram_gb": m.get("ramGb"),
                "gpu": m.get("gpu") or "",
                "tailscale_host": m.get("tailscaleHost") or "",
                "access": d.get("access") or {},
            }
        except Exception:
            continue
    return out


def _read_tailscale_nodes():
    ts_exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    if not ts_exe or not Path(ts_exe).exists():
        return []
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [str(ts_exe), "status"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
            creationflags=flags,
        )
        if r.returncode != 0:
            return []
        nodes = []
        for ln in (r.stdout or "").splitlines():
            parts = ln.split()
            if len(parts) >= 4 and re.match(r"^\d+\.\d+\.\d+\.\d+$", parts[0]):
                ip, host, user, os_name = parts[0], parts[1], parts[2], parts[3]
                rest = " ".join(parts[4:]).strip()
                online = "offline" not in rest.lower()
                nodes.append(
                    {
                        "ip": ip,
                        "hostname": host,
                        "label": host.upper(),
                        "os": os_name,
                        "online": online,
                        "status_note": rest or "online",
                    }
                )
        return nodes
    except Exception:
        return []


def _read_agentd_health():
    try:
        with urllib.request.urlopen("http://127.0.0.1:28900/health", timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        return {"ok": False, "error": str(e)[:120]}


def _load_saved_registry():
    p = _fleet_file()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"machines": {}, "updated_at": None}


def _runtime_fleet_file():
    p = config.ROOT / "logs" / "runtime" / "machines_fleet_runtime.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _save_registry(reg):
    """v3.0 (Alt Plan 5): Runtime updated_at yazimini git-disi logs/runtime/'a ayirarak git status'u 7/24 temiz tutar."""
    now_s = config.now_iso()
    rt_path = _runtime_fleet_file()
    rt_payload = {"machines": reg.get("machines") or {}, "updated_at": now_s}
    tmp_rt = rt_path.with_suffix(".json.tmp")
    tmp_rt.write_text(json.dumps(rt_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp_rt), str(rt_path))

    # Git-takipli data/machines_fleet.json yalniz gercek makine yapisi degistiginde guncellenir!
    p = _fleet_file()
    prev_machines = {}
    if p.exists():
        try:
            prev_machines = (json.loads(p.read_text(encoding="utf-8")) or {}).get("machines") or {}
        except Exception:
            prev_machines = {}
    new_machines = reg.get("machines") or {}
    if new_machines != prev_machines or not p.exists():
        reg["updated_at"] = now_s
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(p))
    else:
        reg["updated_at"] = now_s
    return reg


def sync_and_inventory(include_tailscale=True, include_opencode=True):
    """Tum filo makinelerini (Kit profilleri + Tailscale + OpenCode machine list + ajan-agentd) tek envanterde birlestirir."""
    kit = _load_kit_profiles()
    ts_nodes = _read_tailscale_nodes() if include_tailscale else []
    ts_by_lbl = {n["label"]: n for n in ts_nodes}
    oc_res = opencode_client.machine_list() if include_opencode else {"ok": False, "items": []}
    oc_items = oc_res.get("items") or []
    oc_by_name = {}
    for x in oc_items:
        if isinstance(x, dict):
            key = str(x.get("name") or x.get("id") or "").strip().upper()
            if key:
                oc_by_name[key] = x
    agentd = _read_agentd_health()

    reg = _load_saved_registry()
    saved = {k: v for k, v in (reg.get("machines") or {}).items() if str(k or "").strip()}

    all_labels = sorted(
        k
        for k in (set(kit.keys()) | set(ts_by_lbl.keys()) | set(oc_by_name.keys()) | set(saved.keys()) | {"BASEMASKA", "XBASEMX", "IPHONE173"})
        if str(k or "").strip()
    )
    machines = []
    for lbl in all_labels:
        k = kit.get(lbl) or {}
        t = ts_by_lbl.get(lbl) or {}
        o = oc_by_name.get(lbl) or {}
        s = saved.get(lbl) or {}
        is_local = lbl == "BASEMASKA"
        join_file = config.ROOT / "logs" / f"machine-join-{lbl.lower()}.txt"
        hw_parts = [p for p in [k.get("model") or s.get("model") or "", k.get("cpu") or s.get("cpu") or "", (f"{k.get('ram_gb') or s.get('ram_gb')} GB RAM" if (k.get("ram_gb") or s.get("ram_gb")) else "")] if p]
        rec = {
            "name": lbl,
            "label": lbl,
            "display_name": k.get("display_name") or s.get("display_name") or (
                "IPHONE173 (OpenCode Mobile Operatör)" if lbl == "IPHONE173" else lbl
            ),
            "role": k.get("role") or s.get("role") or ("mobile_operator" if lbl == "IPHONE173" else "worker"),
            "is_local_host": is_local,
            "os": t.get("os") or ("windows" if lbl in ("BASEMASKA", "XBASEMX") else "iOS" if lbl == "IPHONE173" else "unknown"),
            "tailscale_ip": t.get("ip") or s.get("tailscale_ip"),
            "tailscale_dns": k.get("tailscale_host") or s.get("tailscale_host") or (f"{lbl.lower()}.tail0cfd70.ts.net" if t else ""),
            "tailscale_host": k.get("tailscale_host") or s.get("tailscale_host") or "",
            "tailscale_online": bool(t.get("online")) if t else is_local,
            "tailscale_note": t.get("status_note") or ("local" if is_local else "unknown"),
            "hardware": " · ".join(hw_parts) if hw_parts else (t.get("os") or ""),
            "hardware_detail": {
                "model": k.get("model") or s.get("model") or "",
                "cpu": k.get("cpu") or s.get("cpu") or "",
                "ram_gb": k.get("ram_gb") or s.get("ram_gb"),
                "gpu": k.get("gpu") or s.get("gpu") or "",
            },
            "opencode_registered": bool(o) or is_local,
            "opencode_paired": bool(o) or is_local,
            "opencode_machine_record": o if o else None,
            "join_invite_ready": join_file.is_file(),
            "join_invite_path": str(join_file) if join_file.is_file() else None,
            "agentd_ok": bool(agentd.get("ok")) if is_local else None,
        }
        saved[lbl] = {
            "display_name": rec["display_name"],
            "role": rec["role"],
            "tailscale_ip": rec["tailscale_ip"],
            "tailscale_host": rec["tailscale_host"],
            "opencode_paired": rec["opencode_paired"],
            "join_invite_ready": rec["join_invite_ready"],
        }
        machines.append(rec)

    reg["machines"] = saved
    _save_registry(reg)
    oc_reg_count = sum(1 for m in machines if m["opencode_registered"])
    return {
        "ok": True,
        "at": config.now_iso(),
        "total_machines": len(machines),
        "online_count": sum(1 for m in machines if m["tailscale_online"]),
        "opencode_remote_machines_count": len(oc_items),
        "summary": {
            "total_machines": len(machines),
            "online_count": sum(1 for m in machines if m["tailscale_online"]),
            "opencode_registered": oc_reg_count,
            "opencode_remote_count": len(oc_items),
            "agentd_ok": bool(agentd.get("ok")),
        },
        "agentd": agentd,
        "machines": machines,
    }


def machines_inventory(include_tailscale=True, include_opencode=True):
    """Kanonik filo makine envanteri (CLI/Web/MCP tek giris noktasi)."""
    return sync_and_inventory(include_tailscale=include_tailscale, include_opencode=include_opencode)


def probe_all_machines(include_tailscale=True, include_opencode=True):
    """Round-18: Tum filo makineleri icin canli saglik, eslesme ve uzak isci yuk devri hazirlik sondaji."""
    inv = sync_and_inventory(include_tailscale=include_tailscale, include_opencode=include_opencode)
    probes = []
    for m in inv.get("machines") or []:
        oc_rec = m.get("opencode_machine_record") or {}
        oc_st = (oc_rec.get("status") or {}).get("type") if isinstance(oc_rec, dict) else None
        if m.get("is_local_host"):
            state = "primary_online" if m.get("agentd_ok") else "primary_degraded"
            ready_for_offload = True
        elif m.get("opencode_registered") and m.get("tailscale_online") and oc_st == "online":
            state = "remote_worker_ready"
            ready_for_offload = True
        elif m.get("opencode_registered"):
            state = f"registered_{oc_st or 'unpaired'}"
            ready_for_offload = False
        elif m.get("role") == "mobile_operator":
            state = "mobile_operator_online" if m.get("tailscale_online") else "mobile_operator_idle"
            ready_for_offload = False
        else:
            state = "unregistered"
            ready_for_offload = False
        probes.append(
            {
                "name": m.get("name"),
                "role": m.get("role"),
                "state": state,
                "tailscale_ip": m.get("tailscale_ip"),
                "tailscale_online": bool(m.get("tailscale_online")),
                "opencode_registered": bool(m.get("opencode_registered")),
                "opencode_status": oc_st or ("local" if m.get("is_local_host") else None),
                "join_invite_ready": bool(m.get("join_invite_ready")),
                "ready_for_offload": ready_for_offload,
                "hardware": m.get("hardware"),
            }
        )
    return {
        "ok": bool(inv.get("ok")),
        "at": config.now_iso(),
        "summary": inv.get("summary"),
        "offload_ready_count": sum(1 for p in probes if p["ready_for_offload"]),
        "probes": probes,
    }


def register_opencode_machine(name, url=None, replace=False, dry_run=False):
    """Eksik uzak makineyi resmi `opencode machine add` ile ekler; join stringini YALNIZ yerel logs/ altina kaydeder (maskeli yanit)."""
    nm = str(name or "").strip().lower()
    target_url = str(url or "https://<machine>.tailnet.ts.net").strip()
    if not nm:
        return {"ok": False, "error": "makine adi bos olamaz"}
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "name": nm,
            "url": target_url,
            "replace": bool(replace),
            "would_call": f"opencode-cli.exe machine add --url {target_url} {nm}",
        }
    res = opencode_client.machine_add(nm, url=target_url, replace=replace)
    join_file = config.ROOT / "logs" / f"machine-join-{nm}.txt"
    join_file.parent.mkdir(parents=True, exist_ok=True)
    if res.get("ok") and res.get("raw_output"):
        join_file.write_text(
            f"# OpenCode Tek-Kullanimlik Makine Katilim Komutu ({nm.upper()})\n"
            f"# Olusturulma: {config.now_iso()} | Sunucu URL: {target_url}\n"
            f"# DIKKAT: Bu dosya git-ignored logs/ altindadir; asla paylasmayin.\n\n"
            + res["raw_output"].strip()
            + "\n",
            encoding="utf-8",
        )
    inv = sync_and_inventory(include_tailscale=True, include_opencode=True)
    return {
        "ok": bool(res.get("ok")),
        "name": nm,
        "url": target_url,
        "join_file_saved": str(join_file) if (res.get("ok") and join_file.exists()) else None,
        "join_masked": True,
        "opencode_remote_machines_count": inv.get("opencode_remote_machines_count"),
        "error": res.get("error"),
    }
