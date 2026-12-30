@echo off
cd /d "C:\COMPUTERUSEAGENT\searxng-local"
"C:\COMPUTERUSEAGENT\searxng-local\.venv\Scripts\python.exe" "C:\COMPUTERUSEAGENT\searxng-local\searx_hydra_server.py" >> "C:\COMPUTERUSEAGENT\searxng-local\searx_hydra.log" 2>> "C:\COMPUTERUSEAGENT\searxng-local\searx_hydra.err.log"
