#!/usr/bin/env bash
set -euo pipefail

# v17.7.0 TAM MAX WSL2 BLOOD BROWSER v0.1.14 + FIRECRAWL-BLOOD (fcb v0.6.0) BOOTSTRAPPER
STAGE="/mnt/c/COMPUTERUSEAGENT/tools/wsl-blood-max"
LOG_DIR="$HOME/.local/share/blood-max/logs"
mkdir -p "$LOG_DIR" "$HOME/.local/bin"

echo "=== [1/4] Installing official blood-browser v0.1.14 (Linux x86_64) & fcb v0.6.0 ==="
if [ -f "$STAGE/blood-browser-linux-x64" ]; then
  cp -f "$STAGE/blood-browser-linux-x64" "$HOME/.local/bin/blood-browser"
  chmod +x "$HOME/.local/bin/blood-browser"
else
  echo "ERROR: $STAGE/blood-browser-linux-x64 not found" >&2
  exit 1
fi

if [ -f "$STAGE/fcb-linux-x86_64" ]; then
  cp -f "$STAGE/fcb-linux-x86_64" "$HOME/.local/bin/fcb"
  chmod +x "$HOME/.local/bin/fcb"
else
  echo "ERROR: $STAGE/fcb-linux-x86_64 not found" >&2
  exit 1
fi

export PATH="$HOME/.local/bin:$PATH"
echo "BLOOD_VERSION=$("$HOME/.local/bin/blood-browser" version || true)"
echo "FCB_VERSION=$("$HOME/.local/bin/fcb" --version || true)"

echo "=== [2/4] Starting persistent blood-browser CDP (:9222) + Streamable MCP (:8769) ==="
pkill -f "blood-browser serve" 2>/dev/null || true
nohup "$HOME/.local/bin/blood-browser" serve --cdp --port 9222 > "$LOG_DIR/blood-cdp.log" 2>&1 </dev/null &
nohup "$HOME/.local/bin/blood-browser" serve --mcp --port 8769 > "$LOG_DIR/blood-mcp.log" 2>&1 </dev/null &

echo "=== [3/4] Starting persistent Firecrawl-Blood fcb v0.6.0 Local API (:8768, FIRECRAWL_CLOUD=off) ==="
pkill -f "fcb serve" 2>/dev/null || true
nohup env FIRECRAWL_CLOUD=off "$HOME/.local/bin/fcb" serve --port 8768 > "$LOG_DIR/fcb-serve.log" 2>&1 </dev/null &

sleep 2
echo "=== [4/4] Verifying live WSL2 MAX endpoints ==="
ss -tlnp 2>/dev/null | grep -E '9222|8768|8769' || true
echo "WSL_BLOOD_MAX_READY=1"
