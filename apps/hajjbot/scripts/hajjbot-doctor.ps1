<#
.SYNOPSIS
  HajjBot Tek-Komut 18-Degismezli Kok Teshis & Guvenli Oto-Onarim Doktoru (Round 6 A23).
#>
[CmdletBinding()]
param(
  [switch]$Fix
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$wa = Join-Path $Root "scripts\wa.ps1"
$argsList = @("doctor")
if ($Fix) { $argsList += "--fix" }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $wa @argsList
exit $LASTEXITCODE
