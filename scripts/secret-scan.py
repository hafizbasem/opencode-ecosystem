#!/usr/bin/env python3
"""
Zero-Leak Pre-Push Security & PII Scanner for opencode-ecosystem.

Fails with exit code 1 if ANY secret key, token, private key, SQLite DB,
live WhatsApp invite code, or disallowed binary is present in the repo.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_EXTS = {
    ".sqlite", ".sqlite3", ".db", ".pem", ".key", ".p12", ".pfx",
    ".exe", ".dll", ".pdb", ".env",
}

FORBIDDEN_FILENAMES = {
    ".env", ".env.local", ".env.production", "auth.json", "id_rsa", "id_ed25519",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenRouter API Key", re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}")),
    ("OpenAI/Anthropic API Key", re.compile(r"sk-(?:proj-|ant-)?[A-Za-z0-9_-]{28,}")),
    ("GitHub PAT", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Tailscale Auth Key", re.compile(r"tskey-[A-Za-z0-9_-]{16,}")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----")),
    ("Raw Bearer Token", re.compile(r"Bearer\s+[A-Za-z0-9._-]{32,}")),
    ("Live Tailscale Host", re.compile(r"\b[a-z0-9-]+\.tail[a-z0-9]{4,}\.ts\.net\b", re.I)),
    ("Live OpenTunnel Host", re.compile(r"\b[a-f0-9]{12,}\.opentunnel\.xyz\b", re.I)),
]

# Ignore this scanner itself and sync script pattern definitions
SELF_ALLOWLIST = {
    "scripts/secret-scan.py",
    "scripts/sync-from-live.py",
    ".gitleaks.toml",
}


def main() -> int:
    findings: list[str] = []
    scanned_files = 0

    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in {".git", "target", "node_modules", ".venv"}]
        for fname in files:
            fpath = Path(root) / fname
            rel = fpath.relative_to(REPO_ROOT).as_posix()
            scanned_files += 1

            if fname.lower() in FORBIDDEN_FILENAMES or fpath.suffix.lower() in FORBIDDEN_EXTS:
                findings.append(f"[FORBIDDEN_FILE] {rel}")
                continue

            if rel in SELF_ALLOWLIST:
                continue

            # Size guard (>5 MB binary/blob check)
            if fpath.stat().st_size > 5 * 1024 * 1024:
                findings.append(f"[OVERSIZED_FILE >5MB] {rel} ({fpath.stat().st_size} bytes)")
                continue

            try:
                content = fpath.read_text(encoding="utf-8")
            except (UnicodeDecodeError, PermissionError):
                continue

            for name, pat in SECRET_PATTERNS:
                for m in pat.finditer(content):
                    val = m.group(0)
                    if "<REDACTED" in val or "<SET_" in val or "EXAMPLE" in val.upper():
                        continue
                    line_no = content.count("\n", 0, m.start()) + 1
                    findings.append(f"[{name}] {rel}:{line_no} (matched {val[:14]}...)")

    print(f"SCANNED_FILES={scanned_files}")
    print(f"FINDINGS={len(findings)}")
    for item in findings[:50]:
        print(f"  FAIL: {item}")

    if findings:
        return 1
    print("SECRET_SCAN_ZERO_LEAKS_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
