#!/usr/bin/env python3
"""Verify all 34/34 Blood 0.0.26 packages using explicit absolute blood.exe path (solves K-114)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

BLOOD = r"C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe"
BLOOD_DIR = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups\blood")


def main() -> int:
    pkgs = sorted(p for p in BLOOD_DIR.iterdir() if p.is_dir() and (p / "package.blood").exists())
    passed = 0
    failed = []
    for p in pkgs:
        r = subprocess.run([BLOOD, "check"], cwd=str(p), capture_output=True, text=True, timeout=25)
        if r.returncode == 0:
            passed += 1
        else:
            failed.append(p.name)
    print(json.dumps({
        "ok": len(failed) == 0 and passed >= 35,
        "pass": passed,
        "fail": len(failed),
        "total": len(pkgs),
        "failed_pkgs": failed,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
