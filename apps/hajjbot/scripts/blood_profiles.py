#!/usr/bin/env python3
"""v17.6.0: Persistent Blood Browser Account & Session Profile Vault.

Supports multi-format cookie import (Cookie-Editor JSON, Netscape cookies.txt,
raw DevTools Cookie header, key=value lines), per-platform auth-cookie validation,
expiration countdown, adaptive anti-ban rate limiting, and zero-leak secret isolation.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if hasattr(subprocess, "CREATE_NO_WINDOW"):
    _ORIG_RUN = subprocess.run

    def _silent_run(*a, **kw):
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        return _ORIG_RUN(*a, **kw)

    subprocess.run = _silent_run  # type: ignore[assignment]

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
VAULT_DIR = ROOT / "data" / "blood-profiles"
META_FILE = VAULT_DIR / "profiles_state.json"
WA_TRUTH_FILE = ROOT / "data" / "wa_truth.json"
BLOOD_BROWSER_EXE = Path(r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe")
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Permanent platform catalog (9 unified profiles)
PLATFORMS: dict[str, dict[str, Any]] = {
    "public": {
        "id": "public",
        "name": "Anonim (Girişsiz)",
        "icon": "🌐",
        "mode": "blood_native",
        "domains": [],
        "required_cookies": [],
        "verify_url": "https://iklimtur.com",
        "login_markers": [],
        "max_req_per_hour": 600,
        "min_gap_sec": 1,
        "guide": "Giriş gerektirmez. Herkese açık web siteleri, dizinler, acente sayfaları ve t.me/s/* kanalları için varsayılan en hızlı profil.",
    },
    "instagram": {
        "id": "instagram",
        "name": "Instagram",
        "icon": "📸",
        "mode": "blood_cookie_jar",
        "domains": ["instagram.com", "www.instagram.com"],
        "required_cookies": ["sessionid"],
        "optional_cookies": ["ds_user_id", "csrftoken", "mid"],
        "verify_url": "https://www.instagram.com/",
        "login_markers": ["/accounts/login", "log in to instagram", "giriş yap"],
        "max_req_per_hour": 45,
        "min_gap_sec": 15,
        "guide": "Chrome'da yedek/araştırma Instagram hesabına giriş yap -> Cookie-Editor (Export JSON) veya F12 Application/Cookies -> sessionid + csrftoken + ds_user_id yapıştır.",
    },
    "facebook": {
        "id": "facebook",
        "name": "Facebook",
        "icon": "📘",
        "mode": "blood_cookie_jar",
        "domains": ["facebook.com", "www.facebook.com", "m.facebook.com", "mbasic.facebook.com"],
        "required_cookies": ["c_user", "xs"],
        "optional_cookies": ["datr", "sb", "fr"],
        "verify_url": "https://mbasic.facebook.com/",
        "login_markers": ["/login.php", "log in to facebook", "facebook'a giriş yap"],
        "max_req_per_hour": 40,
        "min_gap_sec": 18,
        "guide": "Chrome'da Facebook hesabına giriş yap -> Cookie-Editor (Export JSON) veya Netscape cookies.txt -> c_user + xs çerezlerini buraya yapıştır.",
    },
    "x_twitter": {
        "id": "x_twitter",
        "name": "X (Twitter)",
        "icon": "🐦",
        "mode": "blood_cookie_jar",
        "domains": ["x.com", "twitter.com"],
        "required_cookies": ["auth_token"],
        "optional_cookies": ["ct0", "twid"],
        "verify_url": "https://x.com/home",
        "login_markers": ["/i/flow/login", "sign in to x", "x'e giriş yap"],
        "max_req_per_hour": 60,
        "min_gap_sec": 10,
        "guide": "Chrome'da x.com'a giriş yap -> Cookie-Editor (Export JSON) -> auth_token + ct0 çerezlerini buraya yapıştır.",
    },
    "linkedin": {
        "id": "linkedin",
        "name": "LinkedIn",
        "icon": "💼",
        "mode": "blood_cookie_jar",
        "domains": ["linkedin.com", "www.linkedin.com"],
        "required_cookies": ["li_at"],
        "optional_cookies": ["JSESSIONID", "bcookie"],
        "verify_url": "https://www.linkedin.com/feed/",
        "login_markers": ["/login", "/uas/login", "sign in"],
        "max_req_per_hour": 30,
        "min_gap_sec": 20,
        "guide": "Chrome'da LinkedIn'e giriş yap -> Cookie-Editor (Export JSON) -> li_at çerezini buraya yapıştır.",
    },
    "tiktok": {
        "id": "tiktok",
        "name": "TikTok",
        "icon": "🎵",
        "mode": "blood_cookie_jar",
        "domains": ["tiktok.com", "www.tiktok.com"],
        "required_cookies": ["sessionid"],
        "optional_cookies": ["sid_tt", "tt_csrf_token", "msToken"],
        "verify_url": "https://www.tiktok.com/",
        "login_markers": ["/login", "log in to tiktok"],
        "max_req_per_hour": 40,
        "min_gap_sec": 15,
        "guide": "Chrome'da tiktok.com'a giriş yap -> Cookie-Editor (Export JSON) -> sessionid + sid_tt çerezlerini buraya yapıştır.",
    },
    "youtube_google": {
        "id": "youtube_google",
        "name": "YouTube / Google (Okuma)",
        "icon": "▶️",
        "mode": "blood_cookie_jar",
        "domains": ["youtube.com", "www.youtube.com"],
        "required_cookies": ["SID"],
        "optional_cookies": ["SAPISID", "HSID", "SSID", "APISID", "SOCS"],
        "verify_url": "https://www.youtube.com/",
        "login_markers": ["accounts.google.com/ServiceLogin"],
        "max_req_per_hour": 90,
        "min_gap_sec": 5,
        "guide": "YouTube için isteğe bağlı çerez aktarımı (Gmail & Drive için şifre/çerez yerine Antigravity -> Plugins Manager resmi Google OAuth kullanılır; mail.google.com güvenlik kalkanıyla korunur).",
    },
    "whatsapp_chrome_bridge": {
        "id": "whatsapp_chrome_bridge",
        "name": "WhatsApp Web (+90 553 174 46 17)",
        "icon": "💬",
        "mode": "chrome_indexeddb_bridge",
        "domains": ["web.whatsapp.com"],
        "required_cookies": [],
        "verify_url": "https://web.whatsapp.com/",
        "login_markers": [],
        "max_req_per_hour": 999,
        "min_gap_sec": 0,
        "guide": "WhatsApp Web kalıcı IndexedDB + şifreli cihaz anahtarı gerektirdiği için Chrome wa-main köprüsünde (+90 553 174 46 17) kesintisiz açık tutulur; oturum hiç düşmez.",
    },
    "telegram_hybrid": {
        "id": "telegram_hybrid",
        "name": "Telegram (t.me/s/* + Hibrit)",
        "icon": "✈️",
        "mode": "hybrid_public_and_chrome",
        "domains": ["t.me", "telegram.me", "web.telegram.org"],
        "required_cookies": [],
        "verify_url": "https://t.me/s/telegram",
        "login_markers": [],
        "max_req_per_hour": 200,
        "min_gap_sec": 3,
        "guide": "Herkese açık tüm t.me/s/* kanalları girişsiz olarak doğrudan Blood Browser ile okunur; özel gruplar için Chrome (browse) veya Telegram API kullanılır.",
    },
}


def ensure_vault() -> Path:
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    if not META_FILE.exists():
        META_FILE.write_text(json.dumps({"version": "17.6.0", "profiles": {}}, indent=2), encoding="utf-8")
    return VAULT_DIR


def _load_state() -> dict[str, Any]:
    ensure_vault()
    try:
        data = json.loads(META_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("profiles", {})
            return data
    except Exception:
        pass
    return {"version": "17.6.0", "profiles": {}}


def _save_state(state: dict[str, Any]) -> None:
    ensure_vault()
    tmp = META_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, META_FILE)


def cookie_file_path(profile_id: str) -> Path:
    ensure_vault()
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", profile_id)
    return VAULT_DIR / f"{safe}.cookies.json"


def _default_domain(profile_id: str) -> str:
    doms = PLATFORMS.get(profile_id, {}).get("domains") or []
    return f".{doms[0]}" if doms else ""


def parse_cookies_universal(raw_text: str, profile_id: str) -> list[dict[str, Any]]:
    """Parse Cookie-Editor JSON, Netscape cookies.txt, raw Cookie header, or key=value lines."""
    txt = (raw_text or "").strip()
    if not txt:
        return []
    default_dom = _default_domain(profile_id)
    out: list[dict[str, Any]] = []

    # 1. Try JSON (array of objects, {"cookies": [...]}, or {name: value} map)
    if txt.startswith("[") or txt.startswith("{"):
        try:
            obj = json.loads(txt)
            if isinstance(obj, dict) and isinstance(obj.get("cookies"), list):
                obj = obj["cookies"]
            if isinstance(obj, list):
                for item in obj:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get("name") or "").strip()
                    val = str(item.get("value") or "")
                    if not name:
                        continue
                    exp = item.get("expirationDate") or item.get("expires") or item.get("expiry")
                    try:
                        exp_f = float(exp) if exp is not None else None
                    except Exception:
                        exp_f = None
                    out.append({
                        "name": name,
                        "value": val,
                        "domain": str(item.get("domain") or default_dom),
                        "path": str(item.get("path") or "/"),
                        "secure": bool(item.get("secure", True)),
                        "httpOnly": bool(item.get("httpOnly", False)),
                        "expires": exp_f,
                    })
                if out:
                    return out
            elif isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, (str, int, float)):
                        out.append({
                            "name": str(k).strip(),
                            "value": str(v),
                            "domain": default_dom,
                            "path": "/",
                            "secure": True,
                            "httpOnly": False,
                            "expires": None,
                        })
                if out:
                    return out
        except Exception:
            pass

    # 2. Try Netscape cookies.txt (7 tab-separated columns)
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    netscape_hits = []
    for ln in lines:
        parts = ln.split("\t")
        if len(parts) >= 7:
            dom, _flag, path, sec, exp_s, name, val = parts[:7]
            try:
                exp_f = float(exp_s) if exp_s and exp_s != "0" else None
            except Exception:
                exp_f = None
            netscape_hits.append({
                "name": name.strip(),
                "value": val.strip(),
                "domain": dom.strip() or default_dom,
                "path": path.strip() or "/",
                "secure": sec.upper() == "TRUE",
                "httpOnly": False,
                "expires": exp_f,
            })
    if netscape_hits:
        return netscape_hits

    # 3. Try raw HTTP Cookie header (a=1; b=2; c=3) or key=value lines
    clean_hdr = re.sub(r"^cookie\s*:\s*", "", txt, flags=re.I)
    tokens: list[str] = []
    if "\n" not in clean_hdr and ";" in clean_hdr:
        tokens = [t.strip() for t in clean_hdr.split(";") if "=" in t]
    else:
        for ln in lines:
            if ";" in ln and "=" in ln:
                tokens.extend([t.strip() for t in ln.split(";") if "=" in t])
            elif "=" in ln:
                tokens.append(ln)
    for tok in tokens:
        k, v = tok.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k:
            out.append({
                "name": k,
                "value": v,
                "domain": default_dom,
                "path": "/",
                "secure": True,
                "httpOnly": False,
                "expires": None,
            })
    return out


def _mask_val(val: str) -> str:
    if len(val) <= 4:
        return "****"
    return f"***{val[-4:]}"


def _analyze_cookies(profile_id: str, cookies: list[dict[str, Any]]) -> dict[str, Any]:
    spec = PLATFORMS.get(profile_id, {})
    req = list(spec.get("required_cookies") or [])
    by_name = {c["name"]: c for c in cookies if c.get("name")}
    missing_req = [r for r in req if r not in by_name]
    now = time.time()
    soonest_exp: float | None = None
    expired_req: list[str] = []
    for name in (req or list(by_name.keys())):
        c = by_name.get(name)
        if c and c.get("expires"):
            ex = float(c["expires"])
            if ex > 1e12:
                ex /= 1000.0
            if ex < now:
                expired_req.append(name)
            if soonest_exp is None or ex < soonest_exp:
                soonest_exp = ex
    days_left = round((soonest_exp - now) / 86400.0, 1) if soonest_exp else None
    return {
        "cookie_count": len(cookies),
        "cookie_names": sorted(by_name.keys())[:25],
        "missing_required": missing_req,
        "expired_required": expired_req,
        "days_until_expiry": days_left,
        "ready": len(cookies) > 0 and len(missing_req) == 0 and len(expired_req) == 0,
        "preview": {k: _mask_val(by_name[k]["value"]) for k in req if k in by_name},
    }


def import_profile_cookies(profile_id: str, raw_text: str, label: str = "") -> dict[str, Any]:
    if profile_id not in PLATFORMS:
        return {"ok": False, "error": f"unknown_profile:{profile_id}"}
    spec = PLATFORMS[profile_id]
    if spec["mode"] != "blood_cookie_jar":
        return {"ok": False, "error": f"profile_mode_{spec['mode']}_does_not_use_cookie_import"}
    cookies = parse_cookies_universal(raw_text, profile_id)
    if not cookies:
        return {"ok": False, "error": "no_cookies_parsed_check_format"}

    # Write blood-browser compatible JSON array (and object map) to isolated vault
    cpath = cookie_file_path(profile_id)
    # Blood-browser --cookie-file accepts JSON object {name: value} or array; object map is universally accepted!
    kv_map = {c["name"]: c["value"] for c in cookies}
    cpath.write_text(json.dumps(kv_map, ensure_ascii=False, indent=2), encoding="utf-8")
    # Also store rich metadata copy (for expiry calculations)
    rich_path = VAULT_DIR / f"{profile_id}.rich.json"
    rich_path.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")

    analysis = _analyze_cookies(profile_id, cookies)
    state = _load_state()
    pstate = state["profiles"].setdefault(profile_id, {})
    pstate.update({
        "label": label.strip() or pstate.get("label") or spec["name"],
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "cookie_count": analysis["cookie_count"],
        "missing_required": analysis["missing_required"],
        "expired_required": analysis["expired_required"],
        "days_until_expiry": analysis["days_until_expiry"],
        "status": "imported_unverified" if analysis["ready"] else "incomplete_cookies",
        "req_timestamps": pstate.get("req_timestamps", []),
        "paused_until": 0,
    })
    _save_state(state)
    return {"ok": True, "profile": profile_id, **analysis, "saved_to": str(cpath)}


def clear_profile(profile_id: str) -> dict[str, Any]:
    if profile_id not in PLATFORMS:
        return {"ok": False, "error": f"unknown_profile:{profile_id}"}
    for p in (cookie_file_path(profile_id), VAULT_DIR / f"{profile_id}.rich.json"):
        if p.exists():
            p.unlink()
    state = _load_state()
    state["profiles"].pop(profile_id, None)
    _save_state(state)
    return {"ok": True, "profile": profile_id, "cleared": True}


def get_profile_cookie_file(profile_id: str) -> Path | None:
    if not profile_id or profile_id == "public" or profile_id not in PLATFORMS:
        return None
    if PLATFORMS[profile_id]["mode"] != "blood_cookie_jar":
        return None
    p = cookie_file_path(profile_id)
    if p.exists() and p.stat().st_size > 2:
        return p
    return None


def check_rate_limit(profile_id: str) -> tuple[bool, str]:
    if profile_id not in PLATFORMS or profile_id == "public":
        return True, "ok"
    spec = PLATFORMS[profile_id]
    state = _load_state()
    pstate = state["profiles"].get(profile_id) or {}
    now = time.time()
    if float(pstate.get("paused_until") or 0) > now:
        wait = int(float(pstate["paused_until"]) - now)
        return False, f"profile_cooldown_{wait}s"
    ts = [t for t in (pstate.get("req_timestamps") or []) if now - float(t) < 3600]
    if len(ts) >= int(spec.get("max_req_per_hour", 40)):
        return False, f"hourly_budget_reached_{len(ts)}/{spec['max_req_per_hour']}"
    min_gap = float(spec.get("min_gap_sec", 10))
    if ts and (now - float(ts[-1])) < min_gap:
        return False, f"min_gap_{int(min_gap - (now - float(ts[-1])))}s"
    return True, "ok"


def record_profile_request(profile_id: str, hit_login_wall: bool = False) -> None:
    if profile_id not in PLATFORMS or profile_id == "public":
        return
    state = _load_state()
    pstate = state["profiles"].setdefault(profile_id, {})
    now = time.time()
    ts = [t for t in (pstate.get("req_timestamps") or []) if now - float(t) < 3600]
    ts.append(now)
    pstate["req_timestamps"] = ts[-120:]
    pstate["last_used_at"] = datetime.now(timezone.utc).isoformat()
    if hit_login_wall:
        pstate["status"] = "session_expired_reimport"
        pstate["paused_until"] = now + 1800  # 30m anti-ban cooldown
    _save_state(state)


def resolve_profile_for_url(url: str) -> str:
    """Auto-select a connected, within-budget social profile for a target URL, else 'public'."""
    low = (url or "").lower()
    for pid, spec in PLATFORMS.items():
        if spec["mode"] != "blood_cookie_jar":
            continue
        if any(dom in low for dom in spec.get("domains") or []):
            if get_profile_cookie_file(pid) is not None:
                ok_rl, _ = check_rate_limit(pid)
                if ok_rl:
                    return pid
    return "public"


def verify_profile_live(profile_id: str) -> dict[str, Any]:
    if profile_id not in PLATFORMS:
        return {"ok": False, "error": f"unknown_profile:{profile_id}"}
    spec = PLATFORMS[profile_id]
    if spec["mode"] == "chrome_indexeddb_bridge":
        wt = {}
        if WA_TRUTH_FILE.exists():
            try:
                wt = json.loads(WA_TRUTH_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "ok": wt.get("status") == "logged_in",
            "profile": profile_id,
            "mode": spec["mode"],
            "status": wt.get("status", "unknown"),
            "bot_phone": wt.get("bot_phone", "+90 553 174 46 17"),
            "tab_id": wt.get("tab_id"),
        }
    cpath = get_profile_cookie_file(profile_id)
    if spec["mode"] == "blood_cookie_jar" and cpath is None:
        return {"ok": False, "profile": profile_id, "status": "needs_cookie_import", "error": "no_cookies_saved"}
    if not BLOOD_BROWSER_EXE.exists():
        return {"ok": False, "profile": profile_id, "error": "blood_browser_exe_missing"}

    cmd = [
        str(BLOOD_BROWSER_EXE),
        "text",
        "--user-agent", CHROME_UA,
        "--timeout-ms", "15000",
    ]
    if cpath is not None:
        cmd += ["--cookie-file", str(cpath)]
    cmd.append(spec["verify_url"])

    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=22)
    elapsed_ms = round((time.time() - t0) * 1000, 1)
    body = (p.stdout or "").lower()
    hit_login = any(m.lower() in body for m in (spec.get("login_markers") or []))
    logged_in = (p.returncode == 0) and (len(body) > 80) and (not hit_login)

    state = _load_state()
    pstate = state["profiles"].setdefault(profile_id, {})
    pstate["last_verified_at"] = datetime.now(timezone.utc).isoformat()
    pstate["last_verify_ms"] = elapsed_ms
    pstate["status"] = "connected" if logged_in else ("login_wall_detected" if hit_login else "verify_failed")
    _save_state(state)

    return {
        "ok": logged_in,
        "profile": profile_id,
        "status": pstate["status"],
        "verify_url": spec["verify_url"],
        "elapsed_ms": elapsed_ms,
        "text_bytes": len(body),
        "hit_login_wall": hit_login,
    }


def list_profiles() -> list[dict[str, Any]]:
    state = _load_state()
    wa_truth = {}
    if WA_TRUTH_FILE.exists():
        try:
            wa_truth = json.loads(WA_TRUTH_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    now = time.time()
    items = []
    for pid, spec in PLATFORMS.items():
        pstate = state["profiles"].get(pid) or {}
        cpath = get_profile_cookie_file(pid)
        rich_path = VAULT_DIR / f"{pid}.rich.json"
        analysis = {"cookie_count": 0, "missing_required": list(spec.get("required_cookies") or []), "days_until_expiry": None, "ready": False}
        if rich_path.exists():
            try:
                analysis = _analyze_cookies(pid, json.loads(rich_path.read_text(encoding="utf-8")))
            except Exception:
                pass
        if pid == "public":
            status = "always_ready"
        elif pid == "whatsapp_chrome_bridge":
            status = "connected" if wa_truth.get("status") == "logged_in" else str(wa_truth.get("status") or "detached")
        elif pid == "telegram_hybrid":
            status = "public_ready"
        elif cpath is None:
            status = "needs_import"
        else:
            status = str(pstate.get("status") or ("connected" if analysis["ready"] else "incomplete_cookies"))

        ts_hour = [t for t in (pstate.get("req_timestamps") or []) if now - float(t) < 3600]
        items.append({
            "id": pid,
            "name": spec["name"],
            "icon": spec["icon"],
            "mode": spec["mode"],
            "status": status,
            "label": pstate.get("label") or spec["name"],
            "cookie_count": analysis["cookie_count"],
            "required_cookies": spec.get("required_cookies") or [],
            "missing_required": analysis["missing_required"],
            "days_until_expiry": analysis["days_until_expiry"],
            "req_last_hour": len(ts_hour),
            "max_req_per_hour": spec.get("max_req_per_hour", 60),
            "verify_url": spec["verify_url"],
            "last_verified_at": pstate.get("last_verified_at"),
            "guide": spec["guide"],
            "wa_phone": wa_truth.get("bot_phone") if pid == "whatsapp_chrome_bridge" else None,
            "wa_tab_id": wa_truth.get("tab_id") if pid == "whatsapp_chrome_bridge" else None,
        })
    return items


if __name__ == "__main__":
    print(json.dumps({"ok": True, "vault": str(VAULT_DIR), "profiles": list_profiles()}, ensure_ascii=False, indent=2))
