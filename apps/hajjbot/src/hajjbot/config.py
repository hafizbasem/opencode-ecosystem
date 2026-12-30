# -*- coding: utf-8 -*-
"""Config + zaman yardimcilari. Proje koku: HAJJBOT_ROOT env veya paket konumundan 2 ust dizin.
v2.12: mtime tabanli otomatik config.json yenileme (kalici Web Panel ve MCP surecleri icin).
"""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(
    os.environ.get("HAJJBOT_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
CONFIG_PATH = ROOT / "config.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
TZ = timezone(timedelta(hours=CONFIG.get("timezone_offset_hours", 3)))
PACE = CONFIG["pace"]
PATHS = CONFIG["paths"]

_LAST_SIG = None
try:
    _st0 = CONFIG_PATH.stat()
    _LAST_SIG = (str(CONFIG_PATH), _st0.st_mtime_ns, _st0.st_size)
except Exception:
    _LAST_SIG = None


def reload_if_changed(force=False):
    """Diskteki config.json degistiyse CONFIG/PACE/PATHS/TZ sozluklerini yerinde tazeler (~0.02 ms)."""
    global TZ, _LAST_SIG
    cfg_path = ROOT / "config.json"
    if not cfg_path.exists():
        return False
    try:
        st = cfg_path.stat()
        sig = (str(cfg_path), st.st_mtime_ns, st.st_size)
    except Exception:
        return False
    if not force and sig == _LAST_SIG:
        return False
    # Testlerde ROOT/CONFIG_PATH degistirilmisse mevcut bellek ustune gereksiz yazma yapmadan yalniz degisiklikte yenile
    if not force and _LAST_SIG is not None and _LAST_SIG[0] != sig[0]:
        _LAST_SIG = sig
        return False
    try:
        fresh = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    CONFIG.clear()
    CONFIG.update(fresh)
    if isinstance(fresh.get("pace"), dict):
        PACE.clear()
        PACE.update(fresh["pace"])
        CONFIG["pace"] = PACE
    if isinstance(fresh.get("paths"), dict):
        PATHS.clear()
        PATHS.update(fresh["paths"])
        CONFIG["paths"] = PATHS
    TZ = timezone(timedelta(hours=CONFIG.get("timezone_offset_hours", 3)))
    _LAST_SIG = sig
    return True


def now() -> datetime:
    return datetime.now(TZ)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def now_utc_iso() -> str:
    """Round 10 Ku6: Kanonik ISO-8601 UTC zaman damgasi (YYYY-MM-DDTHH:MM:SSZ)."""
    return now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str(dt=None) -> str:
    return (dt or now()).strftime("%Y-%m-%d")


def parse_iso(s):
    if not s:
        return None
    try:
        raw = str(s).strip()
        if raw.endswith("Z") or raw.endswith("z"):
            raw = raw[:-1] + "+00:00"
        d = datetime.fromisoformat(raw)
        if d.tzinfo is None:
            d = d.replace(tzinfo=TZ)
        return d
    except Exception:
        return None


def to_utc_iso(s):
    """Round 10 Ku6: Herhangi bir +03:00 / Z / yerel ISO damgasini kanonik UTC (...Z) bicimine cevirir."""
    d = parse_iso(s)
    if not d:
        return None
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def age_seconds_utc(ts_str, ref_now=None):
    """Round 10 Ku6: UTC tabanli tz-duyarli yas hesabi (UTC/yerel karisikligi sifir)."""
    d = parse_iso(ts_str)
    if not d:
        return None
    base = (ref_now or now_utc()).astimezone(timezone.utc)
    return max(0.0, (base - d.astimezone(timezone.utc)).total_seconds())


def rel_path(key_or_path: str) -> Path:
    """Config paths anahtari ya da koke gore goreli yol -> mutlak Path (ust dizin olusturulur)."""
    raw = PATHS.get(key_or_path, key_or_path)
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p
