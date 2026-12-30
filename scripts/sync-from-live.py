#!/usr/bin/env python3
"""
OpenCode Ecosystem — Clean Zero-Leak Monorepo Exporter & Sanitizer.

Copies all OpenCode-related software from the live C:\\COMPUTERUSEAGENT workspace
and %USERPROFILE%\\.config\\opencode into this clean GitHub-ready monorepo,
strictly excluding build artifacts, runtime SQLite DBs, logs, secrets, and PII.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

LIVE_ROOT = Path(r"C:\COMPUTERUSEAGENT")
OPENCODE_HOME = Path(os.environ.get("USERPROFILE", r"C:\Users\BasemAska")) / ".config" / "opencode"
ARTIFACTS_DIR = Path(
    r"C:\Users\BasemAska\.gemini\antigravity\brain\f8b61976-4855-4b45-9ba3-ad342df8365f"
)
REPO_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIR_NAMES = {
    ".git",
    "target",
    "target_stage",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    ".mypy_cache",
}

SKIP_FILE_EXTS = {
    ".exe",
    ".dll",
    ".pdb",
    ".so",
    ".dylib",
    ".rlib",
    ".rmeta",
    ".sqlite",
    ".sqlite3",
    ".sqlite3-wal",
    ".sqlite3-shm",
    ".db",
    ".db-wal",
    ".db-shm",
    ".log",
    ".zip",
    ".7z",
    ".tar",
    ".gz",
    ".wasm",
    ".pyc",
    ".pyo",
}

SKIP_FILE_PATTERNS = [
    re.compile(r"\.bak", re.I),
    re.compile(r"^\.env(\..+)?$", re.I),
    re.compile(r"^auth\.json$", re.I),
    re.compile(r"^secrets?\.", re.I),
    re.compile(r"^result\.json$", re.I),
    re.compile(r"^join-loop-progress\.log$", re.I),
]

TEXT_EXTS = {
    ".md", ".txt", ".json", ".jsonc", ".toml", ".yaml", ".yml", ".py", ".rs",
    ".blood", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".cmd", ".bat", ".sh",
    ".html", ".css", ".svg", ".tpl", ".cfg", ".ini", ".example",
}

# Patterns redacted automatically in copied docs/templates (and verified by secret-scan.py)
REDACT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}"), "sk-or-v1-<REDACTED_OPENROUTER_KEY>"),
    (re.compile(r"sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}"), "sk-<REDACTED_API_KEY>"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "ghp_<REDACTED_GITHUB_TOKEN>"),
    (re.compile(r"tskey-[A-Za-z0-9_-]{16,}"), "tskey-<REDACTED_TAILSCALE_KEY>"),
    (re.compile(r"AIza[0-9A-Za-z_-]{30,}"), "AIza<REDACTED_GOOGLE_KEY>"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._-]{24,}"), r"\1<REDACTED_BEARER_TOKEN>"),
    (re.compile(r"https://chat\.whatsapp\.com/[A-Za-z0-9]{20,24}"), "https://chat.whatsapp.com/<REDACTED_INVITE_CODE>"),
    (re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"), "100.x.x.x"),
    (re.compile(r"\b[a-z0-9-]+\.tail[a-z0-9]+\.ts\.net\b", re.I), "<machine>.tailnet.ts.net"),
    (re.compile(r"\b[a-f0-9]{12,}\.opentunnel\.xyz\b", re.I), "<tunnel-id>.opentunnel.xyz"),
]


def should_skip_file(path: Path) -> bool:
    if path.suffix.lower() in SKIP_FILE_EXTS:
        return True
    for pat in SKIP_FILE_PATTERNS:
        if pat.search(path.name):
            return True
    return False


def sanitize_text(text: str, redact_invite_urls: bool = False) -> str:
    out = text
    for pat, repl in REDACT_RULES:
        if not redact_invite_urls and "chat\\.whatsapp\\.com" in pat.pattern:
            continue
        out = pat.sub(repl, out)
    return out


def copy_tree_clean(
    src: Path,
    dst: Path,
    *,
    exclude_top_dirs: set[str] | None = None,
    exclude_top_files: set[str] | None = None,
    redact_docs: bool = False,
) -> int:
    exclude_top_dirs = exclude_top_dirs or set()
    exclude_top_files = exclude_top_files or set()
    if not src.exists():
        print(f"  [WARN] Source missing, skipping: {src}")
        return 0
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0

    for root, dirs, files in os.walk(src):
        rel_root = Path(root).relative_to(src)
        # Filter directories in-place
        kept_dirs = []
        for d in dirs:
            if d in SKIP_DIR_NAMES:
                continue
            if rel_root == Path(".") and d in exclude_top_dirs:
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs

        target_dir = dst / rel_root
        target_dir.mkdir(parents=True, exist_ok=True)

        for fname in files:
            if rel_root == Path(".") and fname in exclude_top_files:
                continue
            sfile = Path(root) / fname
            if should_skip_file(sfile):
                continue
            dfile = target_dir / fname
            if sfile.suffix.lower() in TEXT_EXTS:
                try:
                    raw = sfile.read_text(encoding="utf-8")
                    cleaned = sanitize_text(
                        raw,
                        redact_invite_urls=(redact_docs or sfile.suffix.lower() in {".md", ".txt"}),
                    )
                    dfile.write_text(cleaned, encoding="utf-8", newline="\n")
                except UnicodeDecodeError:
                    shutil.copy2(sfile, dfile)
            else:
                shutil.copy2(sfile, dfile)
            copied += 1
    return copied


def sanitize_json_obj(obj, parent_key: str = ""):
    secret_key_re = re.compile(
        r"(key|token|secret|password|passwd|auth|cookie|credential|webhook|phone|chat_id|session_secret)",
        re.I,
    )
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if secret_key_re.search(str(k)) and isinstance(v, str) and v.strip():
                if not v.startswith("${") and not v.startswith("<"):
                    out[k] = f"<SET_{str(k).upper()}>"
                else:
                    out[k] = v
            else:
                out[k] = sanitize_json_obj(v, str(k))
        return out
    if isinstance(obj, list):
        return [sanitize_json_obj(x, parent_key) for x in obj]
    if isinstance(obj, str):
        return sanitize_text(obj, redact_invite_urls=True)
    return obj


def export_sanitized_json(src: Path, dst: Path) -> bool:
    if not src.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
        clean = sanitize_json_obj(data)
        dst.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except json.JSONDecodeError:
        # JSONC (with comments) — sanitize via regex + key-value line redaction
        cleaned = sanitize_text(raw, redact_invite_urls=True)
        cleaned = re.sub(
            r'("(?:apiKey|api_key|token|secret|password|authToken|panel_token)"\s*:\s*")([^"]+)(")',
            r'\1<REDACTED_SET_VIA_ENV>\3',
            cleaned,
            flags=re.I,
        )
        dst.write_text(cleaned, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    stats: dict[str, int] = {}
    print(f"[SYNC] Exporting clean OpenCode ecosystem -> {REPO_ROOT}")

    # 1. HajjBot v11.5.0 (Rust 52 crates, Blood 22 pkgs, Browser JS, Python engine, Scripts, Config, Tests, WASM-src)
    stats["apps/hajjbot"] = copy_tree_clean(
        LIVE_ROOT / "whatsapp-groups",
        REPO_ROOT / "apps" / "hajjbot",
        exclude_top_dirs={"data", "logs", "inbox", "lists", "reports"},
        exclude_top_files={
            "config.json",
            "result.json",
            "join-loop-progress.log",
            "ANTIGRAVITY-DEVIR.md",
            "ANTIGRAVITY-EK-GOREV.md",
            "ANTIGRAVITY-GOREV.md",
            "ANTIGRAVITYBULGULAR.md",
            "SORUNLAR-VE-EKSIKLER.md",
        },
        redact_docs=False,
    )
    if export_sanitized_json(
        LIVE_ROOT / "whatsapp-groups" / "config.json",
        REPO_ROOT / "apps" / "hajjbot" / "config.example.json",
    ):
        stats["apps/hajjbot"] += 1
    abi_src = LIVE_ROOT / "whatsapp-groups" / "data" / "wasm" / "blood_hot_scorers_abi.rs"
    if abi_src.exists():
        abi_dst = REPO_ROOT / "apps" / "hajjbot" / "data" / "wasm" / "blood_hot_scorers_abi.rs"
        abi_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(abi_src, abi_dst)
        stats["apps/hajjbot"] += 1

    # 2. SearXNG Hydra v8.0.0
    stats["apps/searxng-hydra"] = copy_tree_clean(
        LIVE_ROOT / "searxng-local",
        REPO_ROOT / "apps" / "searxng-hydra",
        exclude_top_dirs={".venv"},
    )

    # 3. Ajan Altyapi Kiti v3.2.0
    stats["apps/ajan-altyapi-kiti"] = copy_tree_clean(
        LIVE_ROOT / "AJAN-ALTYAPI-KITI-v3.2.0-IS-PC",
        REPO_ROOT / "apps" / "ajan-altyapi-kiti",
        exclude_top_dirs={"env", "logs", "runtime", "rendered"},
    )

    # 4. OpenCode Config Ecosystem (20 Agents, 21 Commands, 2 Plugins, 62 Skills, Sanitized Templates)
    for sub in ("agents", "commands", "plugins", "skills"):
        stats[f"opencode/{sub}"] = copy_tree_clean(
            OPENCODE_HOME / sub,
            REPO_ROOT / "opencode" / sub,
            redact_docs=True,
        )

    tpl_dir = REPO_ROOT / "opencode" / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)
    tpl_count = 0
    for cfg_name, out_name in [
        ("opencode.json", "opencode.example.json"),
        ("opencode.jsonc", "opencode.example.jsonc"),
        ("cli.json", "cli.example.json"),
        ("service.json", "service.example.json"),
    ]:
        if export_sanitized_json(OPENCODE_HOME / cfg_name, tpl_dir / out_name):
            tpl_count += 1
    if (OPENCODE_HOME / "AGENTS.md").exists():
        (tpl_dir / "AGENTS.md").write_text(
            sanitize_text((OPENCODE_HOME / "AGENTS.md").read_text(encoding="utf-8"), redact_invite_urls=True),
            encoding="utf-8",
            newline="\n",
        )
        tpl_count += 1
    stats["opencode/templates"] = tpl_count

    # 5. Assets & Root Scripts
    stats["assets/hajjbot-icons"] = copy_tree_clean(
        LIVE_ROOT / "hajjbot-assets",
        REPO_ROOT / "assets" / "hajjbot-icons",
    )
    if (LIVE_ROOT / "scripts" / "stack-health.ps1").exists():
        shutil.copy2(
            LIVE_ROOT / "scripts" / "stack-health.ps1",
            REPO_ROOT / "scripts" / "stack-health.ps1",
        )

    # 6. Sanitized Workspace & Master Architecture Docs
    ws_docs = REPO_ROOT / "docs" / "workspace"
    ws_docs.mkdir(parents=True, exist_ok=True)
    ws_count = 0
    for doc_name in ("AGENTS.md", "AJANLAR-DOSYASI.md", "OPENCODE-YUKSELTME.md"):
        src_doc = LIVE_ROOT / doc_name
        if src_doc.exists():
            cleaned = sanitize_text(src_doc.read_text(encoding="utf-8"), redact_invite_urls=True)
            (ws_docs / doc_name).write_text(cleaned, encoding="utf-8", newline="\n")
            ws_count += 1
    stats["docs/workspace"] = ws_count

    plan_docs = REPO_ROOT / "docs" / "plans"
    plan_docs.mkdir(parents=True, exist_ok=True)
    plan_names = [
        "ANA-PLAN-RUST-OPENCODE-2026.md",
        "ALT-PLAN-1-RUST-CORE-DB-MCP.md",
        "ALT-PLAN-2-KESIF-DOGRULAMA-MOTORU.md",
        "ALT-PLAN-3-CHROME-CDP-WHATSAPP-WIN32.md",
        "ALT-PLAN-4-OPENCODE-AJAN-ORKESTRASYON.md",
        "ALT-PLAN-5-KONTROL-DUZLEMI-UI-FILO-QA.md",
        "PLAN-v8.0-APEX-OMNI-DISCOVERY-15X.md",
        "DENETIM-6SAAT-VE-PLAN-v8.5.md",
        "DENETIM-1007-VE-PLAN-v9.0.md",
        "DENETIM-1148-VE-PLAN-v9.5.md",
        "DENETIM-1814-VE-PLAN-v10.0.md",
        "DENETIM-2139-VE-PLAN-v11.0.md",
        "EK-PLAN-v11.5-HYPER-RUST-BLOOD-2026.md",
        "CANLI-KUSURLAR-VE-IYILESTIRME-PLANI-v5.0.md",
    ]
    plan_count = 0
    for pname in plan_names:
        sp = ARTIFACTS_DIR / pname
        if sp.exists():
            cleaned = sanitize_text(sp.read_text(encoding="utf-8"), redact_invite_urls=True)
            # Strip absolute local user-profile file:/// links into clean relative links
            cleaned = re.sub(
                r"file:///C:/Users/[^/]+/\.gemini/antigravity/brain/[a-f0-9-]+/",
                "./",
                cleaned,
                flags=re.I,
            )
            (plan_docs / pname).write_text(cleaned, encoding="utf-8", newline="\n")
            plan_count += 1
    stats["docs/plans"] = plan_count

    total = sum(stats.values())
    print(json.dumps({"ok": True, "total_files_exported": total, "breakdown": stats}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
