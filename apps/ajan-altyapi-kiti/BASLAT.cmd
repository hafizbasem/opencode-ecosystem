@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "KIT_VER=3.2.0"
if exist "%~dp0VERSION" set /p KIT_VER=<"%~dp0VERSION"
title AJAN ALTYAPI KITI v%KIT_VER%

if not "%~1"=="" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" %*
  goto :done
)

set "AUTO_PROF=work"
set "AUTO_NOTE=Yeni cihaz"
for /f "usebackq tokens=1,2 delims=|" %%A in (`powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0scripts\lib.ps1'; $d = Find-ProfileForHost; $n = if ($d.Matched) { 'TANINDI (' + $d.HostName + ' -> ' + $d.Profile + '/' + $d.Label + ')' } else { 'YENI CIHAZ (' + $d.HostName + ', onerilen: ' + $d.SuggestedProfile + ')' }; Write-Output ($d.SuggestedProfile + '|' + $n)"`) do (
  set "AUTO_PROF=%%A"
  set "AUTO_NOTE=%%B"
)

echo === AJAN ALTYAPI KITI v%KIT_VER% ===
echo Cihaz durumu: %AUTO_NOTE%
echo.
echo 1) Tam kurulum / guncelleme (apply.ps1)
echo 2) Dogrulama (verify)
echo 3) Telefon / diger PC + Panel eslestirme (pair.ps1 -Tailscale -ConfigureServe -IncludePanel)
echo 4) Canli durum, filo ve Guardian guvenlik ozeti (ajanctl)
echo 5) Bu cihazi otomatik tani ve profile kaydet (enroll-device.ps1 -MaxAccess)
echo 6) Diger PC (is PC) icin sifir-sir aktarim paketi hazirla (export-kit.ps1 -Zip)
echo 7) Tek tikla Yeni IS PC tam kurulumu: Tani (work -MaxAccess) + Kur + Dogrula
echo.
set "ACT="
set /p "ACT=Islem secin [1-7] (Enter=1): "
if "%ACT%"=="" set "ACT=1"

if "%ACT%"=="3" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0pair.ps1" -Tailscale -ConfigureServe -IncludePanel -QrImage
  goto :done
)
if "%ACT%"=="4" (
  node "%~dp0src\bin\ajanctl.mjs" detect
  node "%~dp0src\bin\ajanctl.mjs" status
  node "%~dp0src\bin\ajanctl.mjs" fleet
  node "%~dp0src\bin\ajanctl.mjs" guardian --tail 10
  goto :done
)
if "%ACT%"=="6" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\export-kit.ps1" -OutDir "%~dp0transfer\AJAN-ALTYAPI-KITI-v%KIT_VER%-IS-PC" -Zip -ZipOnly
  goto :done
)
if "%ACT%"=="7" (
  echo.
  echo [1/2] Bu is bilgisayari otomatik taniniyor ve work profiline kaydediliyor...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\enroll-device.ps1" -Profile work -MaxAccess
  if errorlevel 1 goto :done
  echo.
  echo [2/2] Tam kurulum ve dogrulama basliyor (work profili)...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Profile work
  goto :done
)

set "PROF="
set /p "PROF=Profil secin [work/personal] (Enter=%AUTO_PROF%): "
if "%PROF%"=="" set "PROF=%AUTO_PROF%"

if "%ACT%"=="5" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\enroll-device.ps1" -Profile "%PROF%" -MaxAccess
  goto :done
)
if "%ACT%"=="2" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Profile "%PROF%" -Steps verify -NoPause
  goto :done
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Profile "%PROF%"

:done
echo.
pause
endlocal
