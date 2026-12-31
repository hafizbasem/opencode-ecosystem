#!/usr/bin/env python3
"""Phase 8: Zero-Chrome Blood-Browser v0.1.14 parallel discovery wave for SOSYAL-DERIN & SOSYAL-META (0 Chrome tabs!)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
HJ = ROOT / "rust/target/release/hj.exe"
BLOODD = "http://127.0.0.1:8767/browse/crawl"
SEEDS = [
    "https://sefernur.com/blog",
    "https://www.iklimtur.com/umre-turlari",
    "https://www.diyanet.gov.tr/tr-TR",
]


def main() -> int:
    t0 = time.perf_counter()
    # Pick 1 rotating seed per tick to stay super fast (<5s, 0 Chrome tabs!)
    idx = int(time.time() // 300) % len(SEEDS)
    seed = SEEDS[idx]
    pages_crawled = 0
    raw_codes = []
    try:
        req = urllib.request.Request(
            BLOODD,
            data=json.dumps({"url": seed, "max_pages": 3}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=25) as r:
            res = json.loads(r.read().decode("utf-8"))
            pages_crawled = int(res.get("pages_crawled", 0))
            raw_codes = list(res.get("wa_codes", []))
    except Exception:
        pass

    accepted = 0
    if raw_codes and HJ.exists():
        text = "\n".join(f"https://chat.whatsapp.com/{c}" for c in raw_codes)
        p = subprocess.run([str(HJ), "--compact", "ingest-smart", "--text", text, "--source", "blood-browser-v16", "--apply"], capture_output=True, text=True, timeout=20)
        if p.returncode == 0 and "accepted_tr" in p.stdout:
            try:
                d = json.loads(p.stdout[p.stdout.find("{"):p.stdout.rfind("}") + 1])
                accepted = int(d.get("accepted_tr", 0))
            except Exception:
                pass

    print(json.dumps({
        "ok": True,
        "engine": "blood-browser-v0.1.14",
        "zero_chromium": True,
        "tabs_opened_chrome": 0,
        "seed": seed,
        "pages_crawled": pages_crawled,
        "raw_codes": len(raw_codes),
        "accepted_tr": accepted,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
