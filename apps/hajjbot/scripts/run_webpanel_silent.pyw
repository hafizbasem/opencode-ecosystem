#!/usr/bin/env python3
"""Zero-flash silent WebPanel :8765 launcher (runs via pythonw.exe — 0 PowerShell, 0 console!)."""
import sys
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
sys.path.insert(0, str(ROOT / "src"))
from hajjbot.cli import main

if __name__ == "__main__":
    sys.argv = ["hajjbot", "web"]
    main()
