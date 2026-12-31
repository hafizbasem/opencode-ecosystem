@echo off
wsl.exe -d Ubuntu -- env FIRECRAWL_CLOUD=off /home/%USERNAME%/.local/bin/fcb mcp %*
