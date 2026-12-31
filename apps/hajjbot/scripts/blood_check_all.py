#!/usr/bin/env python3
"""Verify all 60/60 Blood 0.0.26 packages using explicit absolute blood.exe path."""
from __future__ import annotations

import json
import subprocess
if hasattr(subprocess, 'CREATE_NO_WINDOW'):
    _orig_sp_run = subprocess.run
    def _silent_sp_run(*a, **kw):
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
        return _orig_sp_run(*a, **kw)
    subprocess.run = _silent_sp_run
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
        "ok": len(failed) == 0 and passed >= 60,
        "pass": passed,
        "fail": len(failed),
        "total": len(pkgs),
        "failed_pkgs": failed,
    }))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
