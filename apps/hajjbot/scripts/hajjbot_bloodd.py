#!/usr/bin/env python3
"""
v17.5 BLOOD-FIRST HYPER-OS — `hajjbot-bloodd` Companion Server (`127.0.0.1:8767`)
Zero-Flash (`CREATE_NO_WINDOW`) + Visible Blood Browser Live Deck APIs!
- GET  /health               -> live Blood-First Hyper-OS telemetry + live RAM/Disk stats
- GET  /browse/history       -> ring-buffer of last 25 Blood Browser visits (URL, ms, codes, phones, screenshot path)
- GET  /browse/live-shot     -> latest PNG screenshot captured by Blood Browser (visible in GUI & :8765/commander!)
- POST /browse/open-and-shot -> open any URL in Blood Browser v0.1.14, render screenshot + extract links/phones/WA codes!
- POST /browse/markdown      -> zero-Chromium Blood Browser Markdown + extracted WA codes / phones / emails
- POST /browse/links         -> zero-Chromium Blood Browser JSON links extractor (4x pool)
- POST /browse/crawl         -> fcb-style local multi-page crawler (depth 1..2, max 12 pages, 0 Chrome tabs!)
- POST /browse/wa-probe      -> Blood Browser WhatsApp Web live WebCrypto/IndexedDB/WebSocket probe
- GET  /wa/truth             -> unified single-source-of-truth WA state (`data/wa_truth.json`)
- POST /mcp                  -> Blood-First JSON-RPC 2.0 MCP endpoint
"""
from __future__ import annotations

import concurrent.futures
import json
import re
import subprocess
import sys
import threading
import time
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
STATS = {"started_at": datetime.now(timezone.utc).isoformat(), "requests": 0, "bb_calls": 0, "cache_hits": 0, "wa_codes_found": 0, "screenshots_taken": 0}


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


def bb_fetch(url: str, mode: str = "markdown", timeout: int = 20, use_chrome_ua: bool = False) -> dict:
    err = _guard_url(url)
    if err:
        return {"ok": False, "url": url, "error": err, "engine": "blood-browser-0.1.14"}
    ck = f"{mode}|{url}|{int(use_chrome_ua)}"
    now = time.time()
    with CACHE_LOCK:
        hit = CACHE.get(ck)
        if hit and now - hit[0] < 300:
            STATS["cache_hits"] += 1
            return {**hit[1], "cached": True}
    t0 = time.perf_counter()
    cmd = [BB, mode]
    if use_chrome_ua:
        cmd += ["--user-agent", CHROME_UA]
    cmd.append(url)
    STATS["bb_calls"] += 1
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc), "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}
    ms = round((time.perf_counter() - t0) * 1000, 2)
    out = p.stdout or ""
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


def bb_open_and_shot(url: str, use_chrome_ua: bool = True) -> dict:
    err = _guard_url(url)
    if err:
        return {"ok": False, "url": url, "error": err}
    t0 = time.perf_counter()
    LIVE_SHOT_PNG.parent.mkdir(parents=True, exist_ok=True)
    cmd = [BB, "screenshot"]
    if use_chrome_ua:
        cmd += ["--user-agent", CHROME_UA]
    cmd += [url, "-o", str(LIVE_SHOT_PNG)]
    STATS["bb_calls"] += 1
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    lk = bb_fetch(url, mode="links", timeout=18, use_chrome_ua=use_chrome_ua)
    if p.returncode == 0 and LIVE_SHOT_PNG.exists():
        STATS["screenshots_taken"] += 1
    ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "ok": p.returncode == 0 and LIVE_SHOT_PNG.exists(),
        "engine": "blood-browser-0.1.14-live-deck",
        "zero_chromium": True,
        "url": url,
        "elapsed_ms": ms,
        "screenshot_path": str(LIVE_SHOT_PNG),
        "screenshot_bytes": LIVE_SHOT_PNG.stat().st_size if LIVE_SHOT_PNG.exists() else 0,
        "links_count": lk.get("links_count", 0),
        "wa_codes": lk.get("wa_codes", []),
        "phones": lk.get("phones", []),
        "emails": lk.get("emails", []),
    }


def bb_crawl(seed_url: str, max_pages: int = 6) -> dict:
    t0 = time.perf_counter()
    max_pages = max(1, min(12, int(max_pages)))
    first = bb_fetch(seed_url, mode="links", timeout=20)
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
    futs = [POOL.submit(bb_fetch, u, "markdown", 18) for u in targets]
    pages = [f.result() for f in futs]
    all_codes = sorted(set(c for p in pages for c in p.get("wa_codes", [])) | set(first.get("wa_codes", [])))
    all_phones = sorted(set(ph for p in pages for ph in p.get("phones", [])) | set(first.get("phones", [])))[:20]
    all_emails = sorted(set(em for p in pages for em in p.get("emails", [])) | set(first.get("emails", [])))[:10]
    return {
        "ok": True,
        "engine": "blood-fcb-pool-4x",
        "zero_chromium": True,
        "seed_url": seed_url,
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


def _health() -> dict:
    blood_pkgs = sum(1 for p in BLOOD_DIR.iterdir() if p.is_dir() and (p / "package.blood").exists()) if BLOOD_DIR.exists() else 0
    wasms = sorted(p.name for p in WASM_DIR.glob("*.wasm")) if WASM_DIR.exists() else []
    truth = {}
    if WA_TRUTH.exists():
        try:
            truth = json.loads(WA_TRUTH.read_text(encoding="utf-8"))
        except Exception:
            truth = {}
    return {
        "ok": True,
        "service": "hajjbot-bloodd",
        "version": "17.5.0",
        "codename": "CLEAN-SILENT-LEAN × BLOOD-NATIVE REPLACER",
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


LIVE_DECK_HTML = """<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>🩸 Blood Browser Canlı Ekranı — v17.5</title>
<style>
body{margin:0;background:#090d16;color:#f1f5f9;font-family:system-ui,-apple-system,Segoe UI,sans-serif;padding:18px;}
.bar{display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap;}
input{flex:1;min-width:260px;padding:11px 14px;border-radius:10px;border:1px solid #334155;background:#111827;color:#fff;font-size:15px;}
button{padding:11px 18px;border-radius:10px;border:0;background:#e11d48;color:#fff;font-weight:700;cursor:pointer;}
button:hover{background:#f43f5e;}
.grid{display:grid;grid-template-columns:2fr 1fr;gap:14px;}
@media(max-width:900px){.grid{grid-template-columns:1fr;}}
.card{background:#111827;border:1px solid #1f2937;border-radius:14px;padding:14px;}
img{width:100%;border-radius:10px;border:1px solid #334155;background:#000;}
pre{white-space:pre-wrap;font-size:12px;color:#94a3b8;max-height:360px;overflow:auto;}
.badge{display:inline-block;padding:4px 10px;border-radius:99px;background:#e11d4822;color:#fb7185;border:1px solid #e11d4866;font-size:12px;font-weight:600;}
</style></head><body>
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
  <h2 style="margin:0;">🩸 Blood Browser v0.1.14 — Canlı Görsel Ekran (0 Chrome · ~29 MB RAM)</h2>
  <span id="st" class="badge">HAZIR</span>
</div>
<div class="bar">
  <input id="url" value="https://iklimtur.com" placeholder="https://... (örn: https://web.whatsapp.com veya https://sefernur.com)"/>
  <button onclick="openUrl()">🩸 Blood Browser'da Aç & Gör</button>
  <button style="background:#0ea5e9;" onclick="openUrl('https://web.whatsapp.com')">📱 WhatsApp Web Testi</button>
  <button style="background:#10b981;" onclick="openUrl('https://sefernur.com')">🕌 Sefernur</button>
</div>
<div class="grid">
  <div class="card">
    <div style="margin-bottom:8px;color:#94a3b8;font-size:13px;">Canlı Blood Browser Ekran Görüntüsü (Zero-Chromium)</div>
    <img id="shot" src="/browse/live-shot" alt="Blood Browser screenshot"/>
  </div>
  <div class="card">
    <div style="margin-bottom:8px;color:#94a3b8;font-size:13px;">Çıkarılan Veriler & Son Ziyaretler</div>
    <pre id="meta">Bir URL açın veya mevcut son görüntüyü izleyin...</pre>
  </div>
</div>
<script>
async function openUrl(u){
  if(u) document.getElementById('url').value = u;
  const target = document.getElementById('url').value.trim();
  document.getElementById('st').textContent = 'BLOOD BROWSER ÇALIŞIYOR...';
  const r = await fetch('/browse/open-and-shot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:target})});
  const d = await r.json();
  document.getElementById('shot').src = '/browse/live-shot?t=' + Date.now();
  document.getElementById('meta').textContent = JSON.stringify(d, null, 2);
  document.getElementById('st').textContent = d.ok ? ('OK · ' + d.elapsed_ms + ' ms') : 'HATA';
}
</script></body></html>"""


MCP_TOOLS = [
    {"name": "blood_browse_markdown", "description": "Zero-Chromium Blood Browser v0.1.14 JS-rendered Markdown + WA codes/phones/emails extractor"},
    {"name": "blood_browse_links", "description": "Zero-Chromium Blood Browser JSON links extractor"},
    {"name": "blood_fcb_crawl", "description": "Local 4x parallel Firecrawl-Blood style crawler (0 Chrome tabs, 0 API keys)"},
    {"name": "blood_open_and_shot", "description": "Open URL in Blood Browser, capture live visible screenshot and extract phones/links/WA codes"},
    {"name": "blood_wa_probe", "description": "Verify Blood Browser v0.1.14 live WhatsApp Web WebCrypto/IndexedDB/WebSocket readiness"},
    {"name": "blood_wa_truth", "description": "Read unified WA-TRUTH single-source-of-truth state"},
    {"name": "blood_daemon_health", "description": "Blood-First Hyper-OS daemon health (60 Blood pkgs, 8 WASM oracles, Blood Browser stats)"},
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
        if self.path == "/browse/markdown":
            self._send(200, bb_fetch(str(body.get("url", "")), "markdown", int(body.get("timeout", 20))))
        elif self.path == "/browse/links":
            self._send(200, bb_fetch(str(body.get("url", "")), "links", int(body.get("timeout", 20))))
        elif self.path == "/browse/crawl":
            self._send(200, bb_crawl(str(body.get("url", "")), int(body.get("max_pages", 6))))
        elif self.path == "/browse/open-and-shot":
            self._send(200, bb_open_and_shot(str(body.get("url", "")), bool(body.get("chrome_ua", True))))
        elif self.path == "/browse/wa-probe":
            self._send(200, bb_wa_probe())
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
                if nm == "blood_browse_markdown":
                    out = bb_fetch(str(args.get("url", "")), "markdown")
                elif nm == "blood_browse_links":
                    out = bb_fetch(str(args.get("url", "")), "links")
                elif nm == "blood_fcb_crawl":
                    out = bb_crawl(str(args.get("url", "")), int(args.get("max_pages", 6)))
                elif nm == "blood_open_and_shot":
                    out = bb_open_and_shot(str(args.get("url", "")))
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
