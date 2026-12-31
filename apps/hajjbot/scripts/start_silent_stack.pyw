#!/usr/bin/env python3
"""v17.5.0 Zero-Flash Unified Boot Stack (0 ms console window via pythonw + CREATE_NO_WINDOW)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
BIN = ROOT / "bin"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.6):
            return True
    except OSError:
        return False


def launch(cmd: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> None:
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=FLAGS,
    )


def main() -> int:
    # 0. Invoke Immortal Phoenix Cold-Boot binary (0ms flash GUI subsystem!) if present
    phoenix = BIN / "hajjbot-phoenix.exe"
    if phoenix.exists():
        launch([str(phoenix), "--cold-boot"], ROOT)

    pyw = str(Path(sys.executable).with_name("pythonw.exe"))
    if not Path(pyw).exists():
        pyw = sys.executable

    # 1. Rust hajjbotd :8766
    if not port_open(8766):
        hd = BIN / "hajjbotd.exe"
        if not hd.exists():
            hd = ROOT / "rust" / "target" / "release" / "hajjbotd.exe"
        if hd.exists():
            launch([str(hd), "--port", "8766"], ROOT)

    # 2. Blood Browser Live Deck & Guard Daemon :8767
    if not port_open(8767):
        bd = ROOT / "scripts" / "hajjbot_bloodd.py"
        if bd.exists():
            launch([pyw, str(bd)], ROOT)

    # 3. HajjBot WebPanel :8765
    if not port_open(8765):
        wp = ROOT / "scripts" / "run_webpanel_silent.pyw"
        if wp.exists():
            launch([pyw, str(wp)], ROOT, {"PYTHONPATH": str(ROOT / "src")})

    # 4. SearXNG Hydra Local Search :8888 (zero-flash!)
    if not port_open(8888):
        sx_dir = Path(r"C:\COMPUTERUSEAGENT\searxng-local")
        sx_py = sx_dir / ".venv" / "Scripts" / "pythonw.exe"
        if not sx_py.exists():
            sx_py = sx_dir / ".venv" / "Scripts" / "python.exe"
        sx_srv = sx_dir / "searx_hydra_server.py"
        if sx_py.exists() and sx_srv.exists():
            launch([str(sx_py), str(sx_srv)], sx_dir)

    # 5. WSL2 MAX Blood Browser (:9222 CDP + :8769 MCP) + Firecrawl-Blood fcb (:8768) if Ubuntu WSL is installed
    if not port_open(9222) and not port_open(8768):
        try:
            chk = subprocess.run(
                ["wsl.exe", "-l", "-q"],
                capture_output=True,
                timeout=3,
                creationflags=FLAGS,
            )
            if chk.returncode == 0 and b"Ubuntu" in chk.stdout.replace(b"\x00", b""):
                launch(
                    ["wsl.exe", "-d", "Ubuntu", "--", "bash", "/mnt/c/COMPUTERUSEAGENT/whatsapp-groups/scripts/wsl_blood_bootstrap.sh"],
                    ROOT,
                )
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
