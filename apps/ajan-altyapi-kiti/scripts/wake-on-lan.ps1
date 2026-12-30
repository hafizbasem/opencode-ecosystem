[CmdletBinding()]
param(
    # Hedef NIC'in MAC adresi (orn. AA:BB:CC:DD:EE:FF, AA-BB-CC-DD-EE-FF, AABBCCDDEEFF).
    # Verilmezse settings'ten opsiyonel okunur (asagiya bak); hicbiri yoksa hata verir.
    [string]$MacAddress = '',
    # Varsayilan DRY-RUN'dir: paket kurulur, boyutu/hex'i gosterilir, GONDERILMEZ.
    # Gercek UDP magic-packet gonderimi yalnizca -Send ile olur.
    [switch]$Send,
    # Yayin hedefi (varsayilan tum ag broadcast). Alt ag broadcast'i gerekirse verilebilir.
    [string]$BroadcastAddress = '255.255.255.255',
    # WoL magic-packet UDP portu (klasik deger 9; bazi aglar 7 kullanir).
    [int]$Port = 9
)
# R6 (EKSIKLER-2026 G4/R6): Wake-on-LAN magic-packet gonderimi (best-effort).
# - MacAddress cozme sirasi: -MacAddress > settings (opsiyonel, asagidaki alanlar)
#   > ortam degiskeni AJAN_WOL_MAC. Settings yok/okunemezse script cokmez, sirayi
#   atlayip sonraki kaynaga bakar; hicbiri yoksa kullanim hatasiyla (exit 2) cikar.
#   Settings alan adlari (ileride profilerinden): wakeOnLan.macAddress |
#   wakeOnLan.mac | access.wakeOnLanMacAddress | access.macAddress |
#   machine.macAddress. Bu script profili SEMA olarak degistirmez; sadece okur.
# - Varsayilan DRY-RUN: paket uretilir (6x 0xFF + MAC'in 16 tekrari = 102 bayt),
#   gosterilir ve GONDERILMEZ. -Send olmadan agda hicbir sey uyandirilamaz.
# - -Send: UDP broadcast best-effort gonderim; hata olursa WARN + exit 1 (yoksa 0).
# - On kosullar (bu script saglamaz, hedef makinede olmali): hedef NIC'de
#   "Wake on Magic Packet" acik, BIOS'ta Wake-on-LAN/Power-on by PCI-E etkin,
#   gerekirse AC-power kaybindan sonra acilis (BIOS AC-On) ayri dogrulanir (G4).
# - Transcript/log YAZMAZ; yan etki yalnizca -Send'de UDP paketidir.
# PS 5.1 + 7 uyumlu, ASCII-only. lib.ps1'e yalnizca Get-Settings icin bagimlidir
# (settings okunamazsa best-effort ile devam eder).

$ErrorActionPreference = 'Stop'

function ConvertTo-MacBytes {
    param([string]$Text)
    if ([string]::IsNullOrWhiteSpace($Text)) { return $null }
    $hex = ($Text.Trim() -replace '[\s:\-\.]', '')
    if ($hex -notmatch '^[0-9A-Fa-f]{12}$') { return $null }
    $bytes = New-Object byte[] 6
    for ($i = 0; $i -lt 6; $i++) {
        $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16)
    }
    return ,$bytes
}

function Format-Mac {
    param([byte[]]$Bytes)
    return (($Bytes | ForEach-Object { $_.ToString('X2') }) -join ':')
}

function New-MagicPacket {
    param([byte[]]$MacBytes)
    $packet = New-Object byte[] 102
    for ($i = 0; $i -lt 6; $i++) { $packet[$i] = 0xFF }
    for ($rep = 0; $rep -lt 16; $rep++) {
        [Array]::Copy($MacBytes, 0, $packet, 6 + ($rep * 6), 6)
    }
    return ,$packet
}

# --- MAC adresi cozme (parametre > settings > ortam degiskeni) ---
$macSource = ''
$macText = ''
if (-not [string]::IsNullOrWhiteSpace($MacAddress)) {
    $macText = $MacAddress
    $macSource = '-MacAddress parametresi'
} else {
    $settingCandidates = @(
        @{ Path = 'access.wakeOnLan.macAddress' },
        @{ Path = 'wakeOnLan.macAddress' },
        @{ Path = 'wakeOnLan.mac' },
        @{ Path = 'access.wakeOnLanMacAddress' },
        @{ Path = 'access.macAddress' },
        @{ Path = 'machine.macAddress' }
    )
    try {
        . (Join-Path $PSScriptRoot 'lib.ps1')
        $s = Get-Settings -ErrorAction Stop
        if ($s) {
            if (-not $PSBoundParameters.ContainsKey('BroadcastAddress') -and $s.access -and $s.access.wakeOnLan -and $s.access.wakeOnLan.broadcast) {
                $BroadcastAddress = [string]$s.access.wakeOnLan.broadcast
            }
            if (-not $PSBoundParameters.ContainsKey('Port') -and $s.access -and $s.access.wakeOnLan -and $s.access.wakeOnLan.port) {
                $Port = [int]$s.access.wakeOnLan.port
            }
            foreach ($cand in $settingCandidates) {
                $val = $null
                try {
                    $parts = $cand.Path.Split('.')
                    $obj = $s
                    foreach ($p in $parts) {
                        if ($obj -and $obj.PSObject.Properties.Name -contains $p) { $obj = $obj.$p } else { $obj = $null; break }
                    }
                    if ($obj) { $val = [string]$obj }
                } catch { $val = $null }
                if (-not [string]::IsNullOrWhiteSpace($val)) {
                    $macText = $val
                    $macSource = ("settings ({0})" -f $cand.Path)
                    break
                }
            }
        }
    } catch {
        Write-Host "  [BILGI] settings okunamadi; sonraki MAC kaynagina bakiliyor."
    }
    if ([string]::IsNullOrWhiteSpace($macText) -and $env:AJAN_WOL_MAC) {
        $macText = $env:AJAN_WOL_MAC
        $macSource = 'ortam degiskeni AJAN_WOL_MAC'
    }
}

Write-Host "=== WAKE-ON-LAN (R6) ===" -ForegroundColor Cyan
Write-Host ("Tarih: " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))

if ([string]::IsNullOrWhiteSpace($macText)) {
    Write-Host "[HATA] MAC adresi bulunamadi: -MacAddress verilmedi, settings'te uygun alan yok, AJAN_WOL_MAC bos." -ForegroundColor Red
    Write-Host "  Kullanim: .\scripts\wake-on-lan.ps1 -MacAddress AA:BB:CC:DD:EE:FF [-Send] [-BroadcastAddress 192.168.1.255] [-Port 9]"
    Write-Host "  Ornek dry-run: .\scripts\wake-on-lan.ps1 -MacAddress AA:BB:CC:DD:EE:FF"
    exit 2
}

$macBytes = ConvertTo-MacBytes $macText
if ($null -eq $macBytes) {
    Write-Host ("[HATA] MAC adresi parse edilemedi: '{0}' (kaynak: {1}). Beklenen: 12 hex karakter (AA:BB:CC:DD:EE:FF / AA-BB-.. / AABBCCDDEEFF)." -f $macText, $macSource) -ForegroundColor Red
    exit 2
}

$packet = New-MagicPacket $macBytes
$packetHex = (($packet | ForEach-Object { $_.ToString('X2') }) -join '')
$hexPreview = $packetHex
if ($hexPreview.Length -gt 80) { $hexPreview = $hexPreview.Substring(0, 80) + '...' }

Write-Host ("MAC       : {0} (kaynak: {1})" -f (Format-Mac $macBytes), $macSource)
Write-Host ("Yayin     : {0}:{1}" -f $BroadcastAddress, $Port)
Write-Host ("Paket     : {0} bayt (6x FF + MAC x16)" -f $packet.Length)
Write-Host ("Paket hex : {0}" -f $hexPreview)

if (-not $Send) {
    Write-Host "[DRY-RUN] Paket hazirlandi, GONDERILMEDI. Gercek gonderim icin ayni komutu -Send ile kosun." -ForegroundColor Yellow
    Write-Host "  .\scripts\wake-on-lan.ps1 -MacAddress $(Format-Mac $macBytes) -Send"
    exit 0
}

# --- Gercek gonderim (best-effort UDP broadcast) ---
$client = New-Object System.Net.Sockets.UdpClient
try {
    $client.EnableBroadcast = $true
    $sent = $client.Send($packet, $packet.Length, $BroadcastAddress, $Port)
    Write-Host ("[OK] Magic-packet gonderildi: {0} bayt -> {1}:{2}" -f $sent, $BroadcastAddress, $Port) -ForegroundColor Green
    Write-Host "  Not: Paket best-effort'tir; hedef NIC/BIOS WoL ayari kapaliysa makine uyanmaz. Hedefi ag uzerinden dogrulayin."
    exit 0
} catch {
    Write-Host ("[HATA] Magic-packet gonderilemedi: " + $_.Exception.Message) -ForegroundColor Red
    Write-Host "  (best-effort: script cokmedi; broadcast/izin/agyolu sorununu kontrol edin ve tekrar deneyin)"
    exit 1
} finally {
    try { $client.Close() } catch {}
}
