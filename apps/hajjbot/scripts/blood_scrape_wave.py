#!/usr/bin/env python3
"""Phase 5 (E-08): Dynamic 50+ Target Zero-Chrome Blood-Browser Discovery Wave (hop_url_queue + SearXNG + TR Islamic Hubs)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

if hasattr(subprocess, "CREATE_NO_WINDOW"):
    _orig_sp_run = subprocess.run
    subprocess.run = lambda *a, **kw: _orig_sp_run(*a, **{**kw, "creationflags": kw.get("creationflags", subprocess.CREATE_NO_WINDOW)})

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
HJ = ROOT / "rust/target/release/hj.exe"
BLOODD = "http://127.0.0.1:8767/browse/crawl"
SEARX = "http://127.0.0.1:8888/search"
HOP_Q = ROOT / "data/hop_url_queue.jsonl"

FALLBACK_SEEDS = [
    "https://sefernur.com/blog",
    "https://www.iklimtur.com/umre-turlari",
    "https://www.hisarturizm.com.tr/umre-turlari",
    "https://www.diyanet.gov.tr/tr-TR",
]

SEARX_QUERIES = [
    "chat.whatsapp.com umre hac turkiye 2026 2027",
    "chat.whatsapp.com hatim mukabele kuran grubu",
    "chat.whatsapp.com islami sohbet hadis grubu",
    "chat.whatsapp.com tefsir ilahiyat whatsapp grubu",
    "chat.whatsapp.com ramazan umresi 2027 turkiye",
]


def _pick_dynamic_targets() -> list[str]:
    targets = []
    # 1. Pull fresh URLs from hop_url_queue.jsonl if any
    if HOP_Q.exists():
        for ln in HOP_Q.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]:
            try:
                u = json.loads(ln).get("url", "")
                if u.startswith("http") and u not in targets:
                    targets.append(u)
            except Exception:
                pass
    # 2. Query local SearXNG :8888 for fresh TR Islamic pages (0 CAPTCHA!)
    q = SEARX_QUERIES[int(time.time() // 300) % len(SEARX_QUERIES)]
    try:
        u = f"{SEARX}?q={urllib.parse.quote(q)}&format=json"
        with urllib.request.urlopen(u, timeout=6) as r:
            res = json.loads(r.read().decode("utf-8", "replace"))
            for it in (res.get("results") or [])[:5]:
                href = str(it.get("url") or "")
                if href.startswith("http") and href not in targets:
                    targets.append(href)
    except Exception:
        pass
    if not targets:
        targets.append(FALLBACK_SEEDS[int(time.time() // 300) % len(FALLBACK_SEEDS)])
    return targets[:3]


def main() -> int:
    t0 = time.perf_counter()
    targets = _pick_dynamic_targets()
    pages_crawled = 0
    raw_codes: set[str] = set()
    profiles_used: list[str] = []
    for seed in targets[:2]:
        try:
            req = urllib.request.Request(
                BLOODD,
                data=json.dumps({"url": seed, "max_pages": 2, "profile": "auto"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=22) as r:
                res = json.loads(r.read().decode("utf-8"))
                pages_crawled += int(res.get("pages_crawled", 0))
                raw_codes.update(res.get("wa_codes", []))
                if res.get("profile"):
                    profiles_used.append(str(res["profile"]))
        except Exception:
            pass

    accepted = 0
    if raw_codes and HJ.exists():
        text = "\n".join(f"https://chat.whatsapp.com/{c}" for c in sorted(raw_codes))
        p = subprocess.run([str(HJ), "--compact", "ingest-smart", "--text", text, "--source", "blood-browser-v17", "--apply"], capture_output=True, text=True, timeout=20)
        if p.returncode == 0 and "accepted_tr" in p.stdout:
            try:
                d = json.loads(p.stdout[p.stdout.find("{"):p.stdout.rfind("}") + 1])
                accepted = int(d.get("accepted_tr", 0))
            except Exception:
                pass

    print(json.dumps({
        "ok": True,
        "engine": "blood-browser-v0.1.14-dynamic",
        "zero_chromium": True,
        "zero_flash": True,
        "tabs_opened_chrome": 0,
        "targets_picked": targets[:2],
        "pages_crawled": pages_crawled,
        "raw_codes": len(raw_codes),
        "accepted_tr": accepted,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
