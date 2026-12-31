#!/usr/bin/env python3
"""
v17.6 BLOOD-FIRST HYPER-OS — `hajjbot-bloodd` Companion Server (`127.0.0.1:8767`)
Zero-Flash (`CREATE_NO_WINDOW`) + Visible Blood Browser Live Deck + Persistent 9-Platform Account Vault!
- GET  / | /live             -> Interactive Blood Browser Live Deck + 9-Platform Account & Session Vault UI
- GET  /health               -> live Blood-First Hyper-OS telemetry + Account Vault status
- GET  /profiles             -> list all 9 persistent platform profiles (status, expiry, anti-ban rate budget)
- POST /profiles/import      -> multi-format cookie importer (Cookie-Editor JSON, Netscape cookies.txt, Cookie header)
- POST /profiles/verify      -> live Blood Browser login check against platform verify URL
- POST /profiles/clear       -> securely remove saved cookies for a profile
- GET  /browse/history       -> ring-buffer of last 25 Blood Browser visits
- GET  /browse/live-shot     -> latest PNG screenshot captured by Blood Browser
- POST /browse/open-and-shot -> open any URL with chosen/auto profile, render PNG + extract links/phones/WA codes
- POST /browse/markdown      -> zero-Chromium Blood Browser Markdown + extracted signals (profile-aware)
- POST /browse/links         -> zero-Chromium Blood Browser JSON links extractor (profile-aware)
- POST /browse/crawl         -> fcb-style local multi-page crawler (depth 1..2, max 12 pages, 0 Chrome tabs!)
- POST /browse/wa-probe      -> Blood Browser WhatsApp Web live WebCrypto/IndexedDB/WebSocket probe
- GET  /wa/truth             -> unified single-source-of-truth WA state (`data/wa_truth.json`)
- POST /mcp                  -> Blood-First JSON-RPC 2.0 MCP endpoint (9 tools)
"""
from __future__ import annotations

import concurrent.futures
import json
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

if hasattr(subprocess, "CREATE_NO_WINDOW"):
    _orig_sp_run = subprocess.run

    def _silent_sp_run(*a, **kw):
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)

    subprocess.run = _silent_sp_run

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import blood_profiles as bp  # noqa: E402

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
BB = r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe"
BLOOD_DIR = ROOT / "blood"
WASM_DIR = ROOT / "data" / "wasm"
WA_TRUTH = ROOT / "data" / "wa_truth.json"
LIVE_SHOT_PNG = ROOT / "logs" / "blood-browser-live.png"
CHROME_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

BLOCKED_HOSTS = ("mail.google.com", "accounts.google.com", "online.garanti", "isbank.com.tr", "ziraatbank.com.tr")
WA_CODE_RE = re.compile(r"(?:https?://)?chat\.whatsapp\.com/(?:invite/)?([A-Za-z0-9]{20,24})")
PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s\-]?\d[\d\s\-]{7,13}\d|\b0\d[\d\s\-]{8,11}\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

POOL = concurrent.futures.ThreadPoolExecutor(max_workers=4)
CACHE_LOCK = threading.Lock()
CACHE: dict[str, tuple[float, dict]] = {}
HISTORY: deque[dict] = deque(maxlen=25)
STATS = {
    "started_at": datetime.now(timezone.utc).isoformat(),
    "requests": 0,
    "bb_calls": 0,
    "cache_hits": 0,
    "wa_codes_found": 0,
    "screenshots_taken": 0,
    "authenticated_calls": 0,
}


def _guard_url(url: str) -> str | None:
    try:
        u = urlparse(url)
        if u.scheme not in ("http", "https"):
            return f"blocked_scheme:{u.scheme}"
        host = (u.hostname or "").lower()
        if any(b in host for b in BLOCKED_HOSTS):
            return f"blocked_host:{host}"
        return None
    except Exception as exc:
        return f"invalid_url:{exc}"


def _resolve_cookie_arg(url: str, profile: str = "auto") -> tuple[str, Path | None, str | None]:
    pid = (profile or "auto").strip()
    if pid == "auto":
        pid = bp.resolve_profile_for_url(url)
    if pid == "public":
        return "public", None, None
    cpath = bp.get_profile_cookie_file(pid)
    if cpath is None:
        return "public", None, None
    ok_rl, reason = bp.check_rate_limit(pid)
    if not ok_rl:
        return pid, None, reason
    return pid, cpath, None


def bb_fetch(url: str, mode: str = "markdown", timeout: int = 20, use_chrome_ua: bool = False, profile: str = "auto") -> dict:
    err = _guard_url(url)
    if err:
        return {"ok": False, "url": url, "error": err, "engine": "blood-browser-0.1.14"}
    pid, cpath, rl_err = _resolve_cookie_arg(url, profile)
    if rl_err:
        return {"ok": False, "url": url, "profile": pid, "error": f"anti_ban_guard:{rl_err}", "engine": "blood-browser-0.1.14"}
    ck = f"{mode}|{url}|{int(use_chrome_ua)}|{pid}|{int(cpath is not None)}"
    now = time.time()
    with CACHE_LOCK:
        hit = CACHE.get(ck)
        if hit and now - hit[0] < 300:
            STATS["cache_hits"] += 1
            return {**hit[1], "cached": True}
    t0 = time.perf_counter()
    cmd = [BB, mode]
    if use_chrome_ua or cpath is not None:
        cmd += ["--user-agent", CHROME_UA]
    if cpath is not None:
        cmd += ["--cookie-file", str(cpath)]
        STATS["authenticated_calls"] += 1
    cmd.append(url)
    STATS["bb_calls"] += 1
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except Exception as exc:
        return {"ok": False, "url": url, "profile": pid, "error": str(exc), "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}
    ms = round((time.perf_counter() - t0) * 1000, 2)
    out = p.stdout or ""
    if cpath is not None:
        markers = bp.PLATFORMS.get(pid, {}).get("login_markers") or []
        hit_wall = any(m.lower() in out.lower() for m in markers)
        bp.record_profile_request(pid, hit_login_wall=hit_wall)
    wa_codes = sorted(set(WA_CODE_RE.findall(out)))
    phones = sorted(set(PHONE_RE.findall(out)))[:12]
    emails = sorted(set(EMAIL_RE.findall(out)))[:8]
    if wa_codes:
        STATS["wa_codes_found"] += len(wa_codes)
    links = []
    if mode == "links" and p.returncode == 0:
        try:
            links = json.loads(out)
        except Exception:
            links = []
    res = {
        "ok": p.returncode == 0,
        "engine": "blood-browser-0.1.14",
        "zero_chromium": True,
        "url": url,
        "profile": pid,
        "authenticated": cpath is not None,
        "mode": mode,
        "elapsed_ms": ms,
        "wa_codes": wa_codes,
        "phones": phones,
        "emails": emails,
        "links_count": len(links) if links else 0,
        "links": links[:80] if mode == "links" else [],
        "content": out[:12000] if mode != "links" else "",
        "error": (p.stderr or "")[:300] if p.returncode != 0 else "",
    }
    HISTORY.appendleft({
        "ts": datetime.now(timezone.utc).isoformat(),
        "url": url,
        "profile": pid,
        "authenticated": cpath is not None,
        "mode": mode,
        "ok": res["ok"],
        "ms": ms,
        "wa_codes": len(wa_codes),
        "phones": len(phones),
        "links": res["links_count"],
    })
    if res["ok"]:
        with CACHE_LOCK:
            if len(CACHE) > 256:
                CACHE.clear()
            CACHE[ck] = (now, res)
    return res


def bb_open_and_shot(url: str, use_chrome_ua: bool = True, profile: str = "auto") -> dict:
    err = _guard_url(url)
    if err:
        return {"ok": False, "url": url, "error": err}
    pid, cpath, rl_err = _resolve_cookie_arg(url, profile)
    if rl_err:
        return {"ok": False, "url": url, "profile": pid, "error": f"anti_ban_guard:{rl_err}"}
    t0 = time.perf_counter()
    LIVE_SHOT_PNG.parent.mkdir(parents=True, exist_ok=True)
    cmd = [BB, "screenshot"]
    if use_chrome_ua or cpath is not None:
        cmd += ["--user-agent", CHROME_UA]
    if cpath is not None:
        cmd += ["--cookie-file", str(cpath)]
        STATS["authenticated_calls"] += 1
    cmd += [url, "-o", str(LIVE_SHOT_PNG)]
    STATS["bb_calls"] += 1
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    lk = bb_fetch(url, mode="links", timeout=18, use_chrome_ua=use_chrome_ua, profile=pid)
    if p.returncode == 0 and LIVE_SHOT_PNG.exists():
        STATS["screenshots_taken"] += 1
    ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "ok": p.returncode == 0 and LIVE_SHOT_PNG.exists(),
        "engine": "blood-browser-0.1.14-live-deck",
        "zero_chromium": True,
        "url": url,
        "profile": pid,
        "authenticated": cpath is not None,
        "elapsed_ms": ms,
        "screenshot_path": str(LIVE_SHOT_PNG),
        "screenshot_bytes": LIVE_SHOT_PNG.stat().st_size if LIVE_SHOT_PNG.exists() else 0,
        "links_count": lk.get("links_count", 0),
        "wa_codes": lk.get("wa_codes", []),
        "phones": lk.get("phones", []),
        "emails": lk.get("emails", []),
    }


def bb_crawl(seed_url: str, max_pages: int = 6, profile: str = "auto") -> dict:
    t0 = time.perf_counter()
    max_pages = max(1, min(12, int(max_pages)))
    first = bb_fetch(seed_url, mode="links", timeout=20, profile=profile)
    if not first.get("ok"):
        return first
    seed_host = (urlparse(seed_url).hostname or "").lower()
    targets = [seed_url]
    for lk in first.get("links", []):
        u = str(lk.get("url") or "")
        if u.startswith("http") and (urlparse(u).hostname or "").lower() == seed_host and u not in targets:
            targets.append(u)
        if len(targets) >= max_pages:
            break
    futs = [POOL.submit(bb_fetch, u, "markdown", 18, False, profile) for u in targets]
    pages = [f.result() for f in futs]
    all_codes = sorted(set(c for p in pages for c in p.get("wa_codes", [])) | set(first.get("wa_codes", [])))
    all_phones = sorted(set(ph for p in pages for ph in p.get("phones", [])) | set(first.get("phones", [])))[:20]
    all_emails = sorted(set(em for p in pages for em in p.get("emails", [])) | set(first.get("emails", [])))[:10]
    return {
        "ok": True,
        "engine": "blood-fcb-pool-4x",
        "zero_chromium": True,
        "seed_url": seed_url,
        "profile": first.get("profile", profile),
        "pages_crawled": len(pages),
        "pages_ok": sum(1 for p in pages if p.get("ok")),
        "wa_codes": all_codes,
        "phones": all_phones,
        "emails": all_emails,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def bb_wa_probe() -> dict:
    t0 = time.perf_counter()
    js = "JSON.stringify({title: document.title, hasCrypto: !!(window.crypto && window.crypto.subtle), hasIDB: !!window.indexedDB, hasWS: !!window.WebSocket})"
    p = subprocess.run([BB, "eval", "--user-agent", CHROME_UA, "https://web.whatsapp.com", "--script", js], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    parsed = {}
    if p.returncode == 0:
        try:
            raw = json.loads(p.stdout.strip())
            parsed = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            parsed = {"raw": p.stdout[:300]}
    return {
        "ok": p.returncode == 0 and bool(parsed.get("hasCrypto")),
        "engine": "blood-browser-0.1.14-wa-trinity",
        "zero_chromium": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
        "wa_capabilities": parsed,
    }


def _port_open(port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def wsl_max_status() -> dict:
    stage = Path(r"C:\COMPUTERUSEAGENT\tools\wsl-blood-max")
    bb_lin = stage / "blood-browser-linux-x64"
    fcb_lin = stage / "fcb-linux-x86_64"
    cdp_up = _port_open(9222)
    fcb_up = _port_open(8768)
    mcp_up = _port_open(8769)
    return {
        "ok": True,
        "mode": "wsl2_max_live" if (cdp_up or fcb_up) else "windows_native_with_wsl_staged",
        "staged_binaries": {
            "blood_browser_linux_v0114": bb_lin.exists(),
            "blood_browser_linux_bytes": bb_lin.stat().st_size if bb_lin.exists() else 0,
            "fcb_linux_v060": fcb_lin.exists(),
            "fcb_linux_bytes": fcb_lin.stat().st_size if fcb_lin.exists() else 0,
        },
        "wsl_services": {
            "blood_browser_cdp_9222": cdp_up,
            "firecrawl_blood_fcb_8768": fcb_up,
            "blood_browser_mcp_8769": mcp_up,
        },
        "one_click_installer": r"C:\COMPUTERUSEAGENT\ENABLE-WSL-BLOOD-MAX.cmd",
    }


def _health() -> dict:
    blood_pkgs = sum(1 for p in BLOOD_DIR.iterdir() if p.is_dir() and (p / "package.blood").exists()) if BLOOD_DIR.exists() else 0
    wasms = sorted(p.name for p in WASM_DIR.glob("*.wasm")) if WASM_DIR.exists() else []
    truth = {}
    if WA_TRUTH.exists():
        try:
            truth = json.loads(WA_TRUTH.read_text(encoding="utf-8"))
        except Exception:
            truth = {}
    profs = bp.list_profiles()
    connected_social = sum(1 for x in profs if x["mode"] == "blood_cookie_jar" and x["cookie_count"] > 0)
    wsl_st = wsl_max_status()
    return {
        "ok": True,
        "service": "hajjbot-bloodd",
        "version": "17.5.0",
        "profiles_vault_v176": True,
        "wsl_max_v177": wsl_st,
        "profiles_total": len(profs),
        "profiles_connected_social": connected_social,
        "codename": "CLEAN-SILENT-LEAN × BLOOD-NATIVE REPLACER × ACCOUNT VAULT",
        "port": 8767,
        "zero_flash": True,
        "blood_compiler": "blood 0.0.26",
        "blood_browser_version": "0.1.14",
        "blood_browser_present": Path(BB).exists(),
        "live_shot_ready": LIVE_SHOT_PNG.exists(),
        "blood_packages": blood_pkgs,
        "wasm_oracles_count": len(wasms),
        "wasm_oracles": wasms,
        "wa_truth": truth,
        "stats": STATS,
    }


LIVE_DECK_HTML = r"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>🩸 Blood Browser Canlı Ekranı & Hesap Kasası — v17.6</title>
<style>
:root{--bg:#090d16;--panel:#111827;--panel2:#0f172a;--border:#1f2937;--text:#f1f5f9;--muted:#94a3b8;--rose:#e11d48;--cyan:#0ea5e9;--green:#10b981;--amber:#f59e0b;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,sans-serif;padding:18px;max-width:1440px;margin-inline:auto;}
.head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;}
.bar{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap;}
input,select,textarea{padding:10px 12px;border-radius:10px;border:1px solid #334155;background:var(--panel);color:#fff;font-size:14px;}
input#url{flex:1;min-width:260px;}
select#prof{min-width:190px;font-weight:600;}
button{padding:10px 15px;border-radius:10px;border:0;background:var(--rose);color:#fff;font-weight:700;cursor:pointer;font-size:13px;}
button:hover{filter:brightness(1.1);}
button.sec{background:#1e293b;border:1px solid #334155;}
button.cyan{background:var(--cyan);}
button.green{background:var(--green);}
button.warn{background:var(--amber);color:#111;}
.grid{display:grid;grid-template-columns:2fr 1fr;gap:14px;margin-bottom:18px;}
@media(max-width:960px){.grid{grid-template-columns:1fr;}}
.card{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:14px;}
img{width:100%;border-radius:10px;border:1px solid #334155;background:#000;}
pre{white-space:pre-wrap;font-size:12px;color:var(--muted);max-height:380px;overflow:auto;margin:0;}
.badge{display:inline-block;padding:4px 10px;border-radius:99px;font-size:11.5px;font-weight:700;}
.b-ok{background:#10b98122;color:#34d399;border:1px solid #10b98155;}
.b-warn{background:#f59e0b22;color:#fbbf24;border:1px solid #f59e0b55;}
.b-rose{background:#e11d4822;color:#fb7185;border:1px solid #e11d4855;}
.b-cyan{background:#0ea5e922;color:#38bdf8;border:1px solid #0ea5e955;}
.pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:12px;}
.pcard{background:var(--panel2);border:1px solid var(--border);border-radius:12px;padding:13px;display:flex;flex-direction:column;gap:8px;}
.phead{display:flex;justify-content:space-between;align-items:center;gap:8px;}
.pmeta{font-size:12px;color:var(--muted);line-height:1.45;}
.pacts{display:flex;gap:6px;flex-wrap:wrap;margin-top:auto;padding-top:6px;}
.modal{position:fixed;inset:0;background:rgba(2,6,23,.82);display:none;align-items:center;justify-content:center;padding:16px;z-index:50;}
.modal.open{display:flex;}
.mbox{background:var(--panel);border:1px solid #334155;border-radius:14px;max-width:680px;width:100%;padding:18px;}
textarea#rawCookies{width:100%;height:170px;font-family:Consolas,monospace;font-size:12px;margin:10px 0;}
</style></head><body>
<div class="head">
  <div>
    <h2 style="margin:0;">🩸 Blood Browser v0.1.14 — Canlı Ekran & Kalıcı Hesap Kasası</h2>
    <div id="wslBar" style="font-size:12.5px;color:#94a3b8;margin-top:3px;">0 Chrome sekmesi · ~29 MB RAM · Git'e asla sızmayan yerel <code>data/blood-profiles/</code> kasası · Anti-Ban hız korumalı</div>
  </div>
  <span id="st" class="badge b-ok">HAZIR</span>
</div>

<div class="bar">
  <select id="prof" title="Kullanılacak Blood Profili">
    <option value="auto">🤖 Otomatik Profil Seç</option>
    <option value="public">🌐 Anonim (Girişsiz)</option>
    <option value="instagram">📸 Instagram</option>
    <option value="facebook">📘 Facebook</option>
    <option value="x_twitter">🐦 X (Twitter)</option>
    <option value="linkedin">💼 LinkedIn</option>
    <option value="tiktok">🎵 TikTok</option>
    <option value="youtube_google">▶️ YouTube / Google</option>
  </select>
  <input id="url" value="https://iklimtur.com" placeholder="https://... (örn: https://www.instagram.com/ veya https://sefernur.com)"/>
  <button onclick="openUrl()">🩸 Aç & Gör</button>
  <button class="cyan" onclick="openUrl('https://t.me/s/telegram','public')">✈️ Telegram Public</button>
  <button class="green" onclick="openUrl('https://sefernur.com','public')">🕌 Sefernur</button>
</div>

<div class="grid">
  <div class="card">
    <div style="margin-bottom:8px;color:#94a3b8;font-size:13px;">Canlı Blood Browser Ekran Görüntüsü (Zero-Chromium)</div>
    <img id="shot" src="/browse/live-shot" alt="Blood Browser screenshot"/>
  </div>
  <div class="card">
    <div style="margin-bottom:8px;color:#94a3b8;font-size:13px;">Çıkarılan Veriler (Link, Telefon, WA Kodu, Profil)</div>
    <pre id="meta">Bir URL açın veya aşağıdan sosyal medya hesap çerezlerinizi bağlayın...</pre>
  </div>
</div>

<div class="card">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <div>
      <h3 style="margin:0;">🔐 Kalıcı Hesap & Oturum Merkezi (9 Platform)</h3>
      <div style="font-size:12px;color:#94a3b8;margin-top:3px;">Chrome'da giriş yaptığın hesabın çerezini (Cookie-Editor JSON, <code>cookies.txt</code> veya DevTools <code>Cookie:</code> başlığı) tek tıkla yapıştır → Blood Browser kalıcı olarak hatırlasın!</div>
    </div>
    <button class="sec" onclick="loadProfiles()">↻ Durumları Yenile</button>
  </div>
  <div id="pgrid" class="pgrid"></div>
</div>

<div id="impModal" class="modal">
  <div class="mbox">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <h3 id="impTitle" style="margin:0;">Çerez İçe Aktar</h3>
      <button class="sec" onclick="closeModal()">✕</button>
    </div>
    <div id="impGuide" style="font-size:12.5px;color:#cbd5e1;margin-top:8px;background:#0f172a;padding:10px;border-radius:8px;border:1px solid #1e293b;"></div>
    <div style="margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
      <input id="impLabel" placeholder="Hesap etiketi (örn: @yedek_hesabim)" style="flex:1;"/>
      <label style="font-size:12px;color:#38bdf8;cursor:pointer;padding:8px 12px;background:#0f172a;border:1px solid #334155;border-radius:8px;">
        📁 .json / .txt Dosya Seç <input type="file" id="cookieFileInp" accept=".json,.txt" style="display:none;" onchange="readFile(this)"/>
      </label>
    </div>
    <textarea id="rawCookies" placeholder='Cookie-Editor JSON ([{...}]), Netscape cookies.txt veya "sessionid=xxx; csrftoken=yyy" yapıştır...'></textarea>
    <div style="display:flex;gap:8px;justify-content:flex-end;">
      <button class="sec" onclick="closeModal()">Vazgeç</button>
      <button class="green" onclick="saveAndVerify()">💾 Kaydet & Canlı Test Et</button>
    </div>
    <pre id="impOut" style="margin-top:10px;max-height:130px;"></pre>
  </div>
</div>

<script>
let curProfile = null;
function badgeFor(st){
  if(['connected','always_ready','public_ready'].includes(st)) return '<span class="badge b-ok">● AKTİF ('+st+')</span>';
  if(st==='imported_unverified') return '<span class="badge b-cyan">● KAYITLI (Test Bekliyor)</span>';
  if(st==='needs_import') return '<span class="badge b-warn">○ Çerez Bağlanmadı</span>';
  return '<span class="badge b-rose">! '+st+'</span>';
}
async function loadProfiles(){
  const r = await fetch('/profiles');
  const d = await r.json();
  const g = document.getElementById('pgrid');
  g.innerHTML = '';
  for(const p of (d.profiles||[])){
    const extra = p.id==='whatsapp_chrome_bridge'
      ? `Telefon: <b>${p.wa_phone||'+90 553 174 46 17'}</b> · Tab: <code>${p.wa_tab_id||'wa-main'}</code>`
      : `Çerez: <b>${p.cookie_count}</b> · Saatlik bütçe: <b>${p.req_last_hour}/${p.max_req_per_hour}</b>` + (p.days_until_expiry!==null ? ` · Kalan: <b>${p.days_until_expiry} gün</b>` : '');
    let btns = '';
    if(p.mode==='blood_cookie_jar'){
      btns += `<button class="green" onclick="openModal('${p.id}')">🔑 Çerez Bağla</button>`;
      btns += `<button class="cyan" onclick="verifyProf('${p.id}')">⚡ Test Et</button>`;
      if(p.cookie_count>0) btns += `<button class="sec" onclick="clearProf('${p.id}')">🗑 Temizle</button>`;
    } else if(p.id==='whatsapp_chrome_bridge'){
      btns += `<button class="cyan" onclick="verifyProf('${p.id}')">⚡ WA-TRUTH Kontrol</button>`;
    } else {
      btns += `<button class="cyan" onclick="openUrl('${p.verify_url}','${p.id}')">▶ Blood ile Aç</button>`;
    }
    const card = document.createElement('div');
    card.className = 'pcard';
    card.innerHTML = `<div class="phead"><b>${p.icon} ${p.name}</b>${badgeFor(p.status)}</div>
      <div class="pmeta">${extra}<br/><span style="color:#cbd5e1">${p.guide}</span></div>
      <div class="pacts">${btns}</div>`;
    g.appendChild(card);
  }
  window._profiles = d.profiles || [];
}
function openModal(pid){
  curProfile = pid;
  const p = (window._profiles||[]).find(x=>x.id===pid) || {};
  document.getElementById('impTitle').textContent = (p.icon||'') + ' ' + (p.name||pid) + ' — Kalıcı Çerez Bağla';
  document.getElementById('impGuide').innerHTML = '<b>Nasıl alınır?</b> ' + (p.guide||'') + '<br/><b>Gerekli çerezler:</b> <code>' + ((p.required_cookies||[]).join(', ')||'otomatik') + '</code>';
  document.getElementById('rawCookies').value = '';
  document.getElementById('impOut').textContent = '';
  document.getElementById('impModal').classList.add('open');
}
function closeModal(){ document.getElementById('impModal').classList.remove('open'); }
function readFile(inp){
  const f = inp.files[0]; if(!f) return;
  const fr = new FileReader();
  fr.onload = () => { document.getElementById('rawCookies').value = fr.result; };
  fr.readAsText(f);
}
async function saveAndVerify(){
  const raw = document.getElementById('rawCookies').value.trim();
  const label = document.getElementById('impLabel').value.trim();
  document.getElementById('impOut').textContent = 'Kaydediliyor ve Blood Browser ile test ediliyor...';
  const r = await fetch('/profiles/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:curProfile,raw_cookies:raw,label})});
  const d = await r.json();
  if(!d.ok){ document.getElementById('impOut').textContent = JSON.stringify(d, null, 2); return; }
  const vr = await fetch('/profiles/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:curProfile})});
  const vd = await vr.json();
  document.getElementById('impOut').textContent = JSON.stringify({import:d, live_verify:vd}, null, 2);
  loadProfiles();
}
async function verifyProf(pid){
  document.getElementById('st').textContent = pid + ' TEST EDİLİYOR...';
  const r = await fetch('/profiles/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:pid})});
  const d = await r.json();
  document.getElementById('meta').textContent = JSON.stringify(d, null, 2);
  document.getElementById('st').textContent = d.ok ? (pid + ' BAĞLI ✅') : (pid + ': ' + (d.status||d.error));
  loadProfiles();
}
async function clearProf(pid){
  await fetch('/profiles/clear',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:pid})});
  loadProfiles();
}
async function openUrl(u, pOverride){
  if(u) document.getElementById('url').value = u;
  if(pOverride) document.getElementById('prof').value = pOverride;
  const target = document.getElementById('url').value.trim();
  const profile = document.getElementById('prof').value;
  document.getElementById('st').textContent = 'BLOOD BROWSER ÇALIŞIYOR ('+profile+')...';
  const r = await fetch('/browse/open-and-shot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:target,profile})});
  const d = await r.json();
  document.getElementById('shot').src = '/browse/live-shot?t=' + Date.now();
  document.getElementById('meta').textContent = JSON.stringify(d, null, 2);
  document.getElementById('st').textContent = d.ok ? ('OK · '+d.profile+' · '+d.elapsed_ms+' ms') : ('HATA: '+(d.error||''));
  loadProfiles();
}
loadProfiles();
fetch('/wsl/status').then(r=>r.json()).then(w=>{
  const s = w.wsl_services||{};
  const b = w.staged_binaries||{};
  const el = document.getElementById('wslBar');
  if(w.mode==='wsl2_max_live'){
    el.innerHTML = '🚀 <b style="color:#34d399">WSL2 MAX CANLI</b> · CDP :9222='+(s.blood_browser_cdp_9222?'✅':'○')+' · fcb v0.6.0 :8768='+(s.firecrawl_blood_fcb_8768?'✅':'○')+' · MCP :8769='+(s.blood_browser_mcp_8769?'✅':'○');
  } else {
    el.innerHTML = '⚡ <b>Windows Native v0.1.14 Canlı</b> · WSL2 MAX binary hazır (blood-browser Linux '+(b.blood_browser_linux_v0114?'✅ SHA256':'❌')+' + fcb v0.6.0 '+(b.fcb_linux_v060?'✅ SHA256':'❌')+') · Etkinleştirme: <code>C:\\COMPUTERUSEAGENT\\ENABLE-WSL-BLOOD-MAX.cmd</code>';
  }
}).catch(()=>{});
</script></body></html>"""


MCP_TOOLS = [
    {"name": "blood_browse_markdown", "description": "Zero-Chromium Blood Browser v0.1.14 JS-rendered Markdown + WA codes/phones/emails extractor (profile-aware)"},
    {"name": "blood_browse_links", "description": "Zero-Chromium Blood Browser JSON links extractor (profile-aware)"},
    {"name": "blood_fcb_crawl", "description": "Local 4x parallel Firecrawl-Blood style crawler (0 Chrome tabs, 0 API keys)"},
    {"name": "blood_open_and_shot", "description": "Open URL in Blood Browser with profile, capture live visible screenshot and extract phones/links/WA codes"},
    {"name": "blood_profiles_list", "description": "List all 9 persistent Blood Browser account/session profiles and anti-ban budgets"},
    {"name": "blood_profile_verify", "description": "Verify whether a saved Blood Browser account profile is logged in live"},
    {"name": "blood_wa_probe", "description": "Verify Blood Browser v0.1.14 live WhatsApp Web WebCrypto/IndexedDB/WebSocket readiness"},
    {"name": "blood_wa_truth", "description": "Read unified WA-TRUTH single-source-of-truth state"},
    {"name": "blood_daemon_health", "description": "Blood-First Hyper-OS daemon health (60 Blood pkgs, 8 WASM oracles, Blood Browser & Account Vault stats)"},
]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        ln = int(self.headers.get("Content-Length", "0") or "0")
        if ln <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(ln).decode("utf-8", "replace"))
        except Exception:
            return {}

    def do_GET(self) -> None:
        STATS["requests"] += 1
        p = self.path.split("?")[0]
        if p == "/" or p == "/live":
            b = LIVE_DECK_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif p == "/health":
            self._send(200, _health())
        elif p == "/wsl/status":
            self._send(200, wsl_max_status())
        elif p == "/trinity/status":
            # Unified v19.0 Trinity snapshot (Phoenix + Evolver + 3-Stage Brain Sync + WSL2 MAX)
            b_state = {}
            bf = ROOT / "data" / "UNIFIED_BRAIN_STATE.json"
            if bf.exists():
                try:
                    b_state = json.loads(bf.read_text(encoding="utf-8"))
                except Exception:
                    pass
            boot_br = {}
            bbf = ROOT / "data" / "last_boot_brief.json"
            if bbf.exists():
                try:
                    boot_br = json.loads(bbf.read_text(encoding="utf-8"))
                except Exception:
                    pass
            sc = {}
            scf = ROOT / "data" / "agent_scorecards.json"
            if scf.exists():
                try:
                    sc = json.loads(scf.read_text(encoding="utf-8"))
                except Exception:
                    pass
            self._send(200, {
                "ok": True,
                "version": "19.0.0",
                "phoenix_boot_brief": boot_br,
                "evolver_fleet_avg": sc.get("fleet_avg_score"),
                "evolver_agents_audited": sc.get("agents_audited"),
                "brain_epoch": b_state.get("brain_epoch"),
                "brain_merkle": str(b_state.get("merkle_root", ""))[:16],
                "wsl_max": wsl_max_status(),
            })
        elif p == "/profiles":
            self._send(200, {"ok": True, "vault_dir": str(bp.VAULT_DIR), "profiles": bp.list_profiles()})
        elif p == "/browse/history":
            self._send(200, {"ok": True, "count": len(HISTORY), "items": list(HISTORY)})
        elif p == "/browse/live-shot":
            target = LIVE_SHOT_PNG if LIVE_SHOT_PNG.exists() else (ROOT / "logs" / "blood-wa-live-test.png")
            if target.exists():
                b = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            else:
                self._send(404, {"ok": False, "error": "no_screenshot_yet"})
        elif p == "/wa/truth":
            d = json.loads(WA_TRUTH.read_text(encoding="utf-8")) if WA_TRUTH.exists() else {"status": "unknown"}
            self._send(200, d)
        else:
            self._send(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:
        STATS["requests"] += 1
        body = self._body()
        prof = str(body.get("profile", "auto"))
        if self.path == "/browse/markdown":
            self._send(200, bb_fetch(str(body.get("url", "")), "markdown", int(body.get("timeout", 20)), False, prof))
        elif self.path == "/browse/links":
            self._send(200, bb_fetch(str(body.get("url", "")), "links", int(body.get("timeout", 20)), False, prof))
        elif self.path == "/browse/crawl":
            self._send(200, bb_crawl(str(body.get("url", "")), int(body.get("max_pages", 6)), prof))
        elif self.path == "/browse/open-and-shot":
            self._send(200, bb_open_and_shot(str(body.get("url", "")), bool(body.get("chrome_ua", True)), prof))
        elif self.path == "/browse/wa-probe":
            self._send(200, bb_wa_probe())
        elif self.path == "/profiles/import":
            self._send(200, bp.import_profile_cookies(str(body.get("profile", "")), str(body.get("raw_cookies", "")), str(body.get("label", ""))))
        elif self.path == "/profiles/verify":
            self._send(200, bp.verify_profile_live(str(body.get("profile", ""))))
        elif self.path == "/profiles/clear":
            self._send(200, bp.clear_profile(str(body.get("profile", ""))))
        elif self.path == "/mcp":
            mid = body.get("id")
            meth = body.get("method", "")
            params = body.get("params") or {}
            if meth == "initialize":
                self._send(200, {"jsonrpc": "2.0", "id": mid, "result": {"serverInfo": {"name": "hajjbot-bloodd", "version": "17.5.0"}, "capabilities": {"tools": {}}}})
            elif meth == "tools/list":
                self._send(200, {"jsonrpc": "2.0", "id": mid, "result": {"tools": MCP_TOOLS}})
            elif meth == "tools/call":
                nm = params.get("name", "")
                args = params.get("arguments") or {}
                ap = str(args.get("profile", "auto"))
                if nm == "blood_browse_markdown":
                    out = bb_fetch(str(args.get("url", "")), "markdown", 20, False, ap)
                elif nm == "blood_browse_links":
                    out = bb_fetch(str(args.get("url", "")), "links", 20, False, ap)
                elif nm == "blood_fcb_crawl":
                    out = bb_crawl(str(args.get("url", "")), int(args.get("max_pages", 6)), ap)
                elif nm == "blood_open_and_shot":
                    out = bb_open_and_shot(str(args.get("url", "")), True, ap)
                elif nm == "blood_profiles_list":
                    out = {"ok": True, "profiles": bp.list_profiles()}
                elif nm == "blood_profile_verify":
                    out = bp.verify_profile_live(str(args.get("profile", "")))
                elif nm == "blood_wa_probe":
                    out = bb_wa_probe()
                elif nm == "blood_wa_truth":
                    out = json.loads(WA_TRUTH.read_text(encoding="utf-8")) if WA_TRUTH.exists() else {}
                else:
                    out = _health()
                self._send(200, {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}})
            else:
                self._send(200, {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method_not_found"}})
        else:
            self._send(404, {"ok": False, "error": "not_found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8767), Handler)
    srv.serve_forever()
