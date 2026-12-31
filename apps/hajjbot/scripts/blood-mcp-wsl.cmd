@echo off
wsl.exe -d Ubuntu -- /home/%USERNAME%/.local/bin/blood-browser mcp %*
