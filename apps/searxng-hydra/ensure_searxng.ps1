$listen = Get-NetTCPConnection -LocalPort 8888 -State Listen -ErrorAction SilentlyContinue
if (-not $listen) {
  $dir = "C:\COMPUTERUSEAGENT\searxng-local"
  $py = "$dir\.venv\Scripts\python.exe"
  $srv = "$dir\searx_hydra_server.py"
  Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = "`"$py`" `"$srv`""; CurrentDirectory = $dir } | Out-Null
}
