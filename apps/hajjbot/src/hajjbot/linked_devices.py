# -*- coding: utf-8 -*-
"""WhatsApp Bagli Cihaz (Linked Devices) Envanteri & Bilinmeyen Cihaz P0 Alarmi (Round 10 Y7, v2.21).

Amac:
- Onayli cihaz baz cizgisini `data/linked_devices_baseline.json` icinde tutar.
- WA Web "Linked devices / Bağlı cihazlar" cekmecesinden gelen cihaz listesini karsilastirir.
- Onayli listede OLMAYAN bilinmeyen bir cihaz tespit edilirse aninda `agent_bus.route_alarm(..., severity="P0")`
  ile Koordinator + Supervizor + `alarms-active.json` (+ WA Uyari) yollarina P0 alarmi dusurur!
"""

import json
import os
import re
from pathlib import Path

from . import agent_bus, config

_PLATFORM_RE = re.compile(
    r"\b(google chrome|chrome|edge|firefox|safari|windows|macos|mac os|linux|android|iphone|ipad|ios|whatsapp desktop)\b",
    re.IGNORECASE,
)


def _baseline_path():
    p = config.ROOT / "data" / "linked_devices_baseline.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _norm_device_key(name, platform=""):
    raw = f"{name or ''} {platform or ''}".strip().lower()
    raw = re.sub(r"\s+", " ", raw)
    return raw


def load_baseline():
    p = _baseline_path()
    if not p.exists():
        # Ilk calismada mevcut BASEMASKA Chrome oturumunu varsayilan onayli olarak baslat
        default_data = {
            "version": 1,
            "updated_at": config.now_utc_iso(),
            "approved_devices": [
                {
                    "key": "google chrome (windows)",
                    "name": "Google Chrome (Windows)",
                    "platform": "Windows",
                    "label": "BASEMASKA Is PC",
                    "approved_at": config.now_utc_iso(),
                }
            ],
            "last_observation": None,
        }
        save_baseline(default_data)
        return default_data
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(d, dict):
            d.setdefault("approved_devices", [])
            return d
    except Exception:
        pass
    return {"version": 1, "approved_devices": [], "last_observation": None}


def save_baseline(data):
    p = _baseline_path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))


def approve_device(name, platform="", label=""):
    """Yeni bir bagli cihazi onayli envantere ekler."""
    nm = str(name or "").strip()
    if not nm:
        raise ValueError("Cihaz adi bos olamaz")
    data = load_baseline()
    k = _norm_device_key(nm, platform)
    approved = [d for d in (data.get("approved_devices") or []) if d.get("key") != k]
    approved.append(
        {
            "key": k,
            "name": nm,
            "platform": str(platform or "").strip(),
            "label": str(label or "").strip(),
            "approved_at": config.now_utc_iso(),
        }
    )
    data["approved_devices"] = approved
    data["updated_at"] = config.now_utc_iso()
    save_baseline(data)
    return {"ok": True, "approved_count": len(approved), "device_key": k}


def parse_linked_devices_text(raw_text):
    """WA Web Linked Devices panelindeki duz metni yapilandirilmis cihaz listesine ayristirir."""
    devices = []
    seen = set()
    for ln in str(raw_text or "").splitlines():
        s = re.sub(r"\s+", " ", ln).strip()
        if not s or len(s) < 3:
            continue
        if not _PLATFORM_RE.search(s):
            continue
        if any(skip in s.lower() for skip in ("link a device", "cihaz bağla", "use whatsapp on", "log out")):
            continue
        # "Google Chrome (Windows) Last active today at 10:40" ayirimi
        parts = re.split(r"(?:last active|son aktif|active now|şu an aktif)", s, maxsplit=1, flags=re.IGNORECASE)
        nm = parts[0].strip(" -·|")
        last_act = parts[1].strip() if len(parts) > 1 else ""
        k = _norm_device_key(nm)
        if nm and k not in seen:
            seen.add(k)
            devices.append({"key": k, "name": nm[:80], "last_active": last_act[:60]})
    return devices


def evaluate_linked_devices(conn, observed_devices, alarm_on_unknown=True, queue_wa_alert=False):
    """Gozlemlenen bagli cihazlari onayli envanterle karsilastirir; bilinmeyen cihazda P0 alarmi uretir."""
    data = load_baseline()
    approved_keys = {d.get("key") for d in (data.get("approved_devices") or []) if d.get("key")}
    approved_names = {str(d.get("name") or "").strip().lower() for d in (data.get("approved_devices") or []) if d.get("name")}

    obs_list = []
    if isinstance(observed_devices, str):
        obs_list = parse_linked_devices_text(observed_devices)
    elif isinstance(observed_devices, list):
        for item in observed_devices:
            if isinstance(item, str):
                obs_list.append({"key": _norm_device_key(item), "name": item.strip(), "last_active": ""})
            elif isinstance(item, dict) and item.get("name"):
                obs_list.append(
                    {
                        "key": _norm_device_key(item.get("name"), item.get("platform", "")),
                        "name": str(item.get("name")).strip(),
                        "platform": str(item.get("platform") or "").strip(),
                        "last_active": str(item.get("last_active") or "").strip(),
                    }
                )

    unknown = []
    known = []
    for d in obs_list:
        nm_l = str(d.get("name") or "").strip().lower()
        is_ok = (d["key"] in approved_keys) or (nm_l in approved_names) or any(ak in nm_l or nm_l in ak for ak in approved_names if len(ak) >= 6)
        if is_ok:
            known.append(d)
        else:
            unknown.append(d)

    alarm_res = None
    if unknown and alarm_on_unknown and conn is not None:
        names_str = ", ".join(u["name"] for u in unknown[:5])
        alarm_res = agent_bus.route_alarm(
            conn,
            "DENETCI",
            "ses_linked000001",
            f"Bilinmeyen WhatsApp Bagli Cihaz Tespit Edildi ({len(unknown)} adet)",
            evidence=f"Onaysiz cihazlar: {names_str}",
            recommendation="WhatsApp > Bagli Cihazlar menusunden cihazi dogrulayin veya cikis yaptirin; onayliysa wa.ps1 linked-devices approve ile ekleyin.",
            severity="P0",
            cooldown_minutes=60,
            queue_wa_alert=queue_wa_alert,
        )

    obs_summary = {
        "observed_at_utc": config.now_utc_iso(),
        "observed_count": len(obs_list),
        "known_count": len(known),
        "unknown_count": len(unknown),
        "unknown": unknown,
    }
    data["last_observation"] = obs_summary
    save_baseline(data)

    return {
        "ok": len(unknown) == 0,
        "approved_count": len(data.get("approved_devices") or []),
        "observed_count": len(obs_list),
        "known_count": len(known),
        "unknown_count": len(unknown),
        "unknown_devices": unknown,
        "alarm": alarm_res,
        "dom_expr_file": "browser/wa_linked_devices_expr.js",
    }


def inventory_status():
    data = load_baseline()
    return {
        "ok": True,
        "baseline_path": str(_baseline_path()),
        "approved_count": len(data.get("approved_devices") or []),
        "approved_devices": data.get("approved_devices") or [],
        "last_observation": data.get("last_observation"),
        "dom_expr_file": "browser/wa_linked_devices_expr.js",
    }
