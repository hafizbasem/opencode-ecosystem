#!/usr/bin/env python3
"""
ADHAM AI AGENT v4.0 — Open Zero-Masking Portal Publisher & Local SearXNG Web Enricher.
Publishes `C:\\COMPUTERUSEAGENT\\adham-ai-offers` to `hafizbasem/adham-ai-offers` via gh.cmd Git Data API.
PERMANENT RULE: ZERO MASKING, ZERO HIDING, ZERO PIN!
"""
from __future__ import annotations

import base64
import concurrent.futures
import json
import shutil
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
import sys
import urllib.parse
import urllib.request
from pathlib import Path

GH_CMD = r"C:\Users\BasemAska\.gemini\config\plugins\github\skills\github\scripts\gh.cmd"
REPO = "hafizbasem/adham-ai-offers"
REPO_DIR = Path(r"C:\COMPUTERUSEAGENT\adham-ai-offers")
WEBP_SRC = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\adham-offers\webp")
HJ_EXE = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\rust\target\release\hj.exe")


def gh_api(method: str, endpoint: str, payload: dict | None = None) -> dict:
    cmd = [GH_CMD, "api", "-X", method, endpoint]
    inp = None
    if payload is not None:
        cmd += ["--input", "-"]
        inp = json.dumps(payload).encode("utf-8")
    p = subprocess.run(cmd, input=inp, capture_output=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"gh api {method} {endpoint} failed ({p.returncode}): {p.stderr.decode('utf-8', 'replace')}")
    txt = p.stdout.decode("utf-8").strip()
    return json.loads(txt) if txt else {}


def enrich_via_searx(query: str) -> dict:
    """Query local SearXNG :8888 (0-CAPTCHA) for company/hotel verification info."""
    url = f"http://127.0.0.1:8888/search?q={urllib.parse.quote(query)}&format=json&language=tr"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ADHAM-AI-Agent/4.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        hits = []
        for item in (d.get("results") or [])[:4]:
            hits.append({
                "title": (item.get("title") or "")[:140],
                "url": item.get("url") or "",
                "snippet": (item.get("content") or "")[:240],
            })
        return {"ok": True, "query": query, "count": len(hits), "hits": hits}
    except Exception as e:
        return {"ok": False, "query": query, "error": str(e), "hits": []}


def ensure_repo_and_pages() -> dict:
    """Ensure hafizbasem/adham-ai-offers exists and GitHub Pages (Actions) is enabled."""
    created = False
    try:
        gh_api("GET", f"repos/{REPO}")
    except RuntimeError:
        gh_api("POST", "user/repos", {
            "name": "adham-ai-offers",
            "description": "ADHAM AI AGENT - وكيل الذكاء الاصطناعي | أرشيف عروض العمرة والحج (RTL Arabic Mobile PWA)",
            "homepage": "https://hafizbasem.github.io/adham-ai-offers/",
            "private": False,
            "auto_init": True,
        })
        created = True
    return {"ok": True, "repo": REPO, "created": created}


def sync_and_publish(commit_message: str = "sync(adham): update offers portal") -> dict:
    # 1. Copy WebP assets to docs/media/
    media_dst = REPO_DIR / "docs" / "media"
    media_dst.mkdir(parents=True, exist_ok=True)
    if WEBP_SRC.exists():
        for wf in WEBP_SRC.glob("*.webp"):
            shutil.copy2(wf, media_dst / wf.name)

    # 2. Export zero-masking offers.json via Rust hj.exe
    if HJ_EXE.exists():
        subprocess.run([str(HJ_EXE), "--compact", "adham", "adham_publish_portal"], check=True)

    # 3. Hard zero-masking check
    offers_json = (REPO_DIR / "docs" / "data" / "offers.json").read_text(encoding="utf-8")
    for bad in ("REDACTED", "[HIDDEN]", "****", "+90 ***"):
        if bad in offers_json:
            raise RuntimeError(f"ZERO_MASK_VIOLATION: {bad}")

    # 4. Collect all repo files (excluding .git)
    files: list[str] = []
    for p in sorted(REPO_DIR.rglob("*")):
        if ".git" in p.parts or p.is_dir():
            continue
        files.append(p.relative_to(REPO_DIR).as_posix())

    ensure_repo_and_pages()
    ref = gh_api("GET", f"repos/{REPO}/git/ref/heads/main")
    parent_sha = ref["object"]["sha"]
    parent_commit = gh_api("GET", f"repos/{REPO}/git/commits/{parent_sha}")
    base_tree = parent_commit["tree"]["sha"]

    def _up(rel: str) -> tuple[str, str]:
        b64 = base64.b64encode((REPO_DIR / rel).read_bytes()).decode("ascii")
        res = gh_api("POST", f"repos/{REPO}/git/blobs", {"content": b64, "encoding": "base64"})
        return rel, res["sha"]

    entries = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for rel, sha in ex.map(_up, files):
            entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": sha})

    new_tree = gh_api("POST", f"repos/{REPO}/git/trees", {"tree": entries})
    new_commit = gh_api("POST", f"repos/{REPO}/git/commits", {
        "message": commit_message,
        "tree": new_tree["sha"],
        "parents": [parent_sha],
    })
    gh_api("PATCH", f"repos/{REPO}/git/refs/heads/main", {"sha": new_commit["sha"], "force": False})

    # Enable GitHub Pages via workflow (idempotent)
    pages_status = "existing"
    try:
        gh_api("POST", f"repos/{REPO}/pages", {"build_type": "workflow"})
        pages_status = "enabled_workflow"
    except RuntimeError as e:
        if "409" in str(e) or "already" in str(e).lower():
            try:
                gh_api("PUT", f"repos/{REPO}/pages", {"build_type": "workflow"})
                pages_status = "updated_workflow"
            except RuntimeError:
                pages_status = "already_enabled"
        else:
            pages_status = f"warn:{str(e)[:120]}"

    return {
        "ok": True,
        "repo": REPO,
        "commit": new_commit["sha"][:10],
        "files_published": len(files),
        "pages_status": pages_status,
        "portal_url": "https://hafizbasem.github.io/adham-ai-offers/",
        "zero_masking_verified": True,
    }


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "enrich":
        print(json.dumps(enrich_via_searx(" ".join(sys.argv[2:])), ensure_ascii=False, indent=2))
    else:
        msg = sys.argv[1] if len(sys.argv) > 1 else "sync(adham): update offers portal"
        print(json.dumps(sync_and_publish(msg), ensure_ascii=False, indent=2))
