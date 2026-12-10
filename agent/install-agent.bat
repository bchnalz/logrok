@echo off
REM ==== EDIT DUA BARIS INI SEKALI SAJA ====
set SERVER=http://192.168.1.10:8080
set TOKEN=ganti-token-ini
REM =========================================
REM Klik kanan file ini > Run as administrator
REM Catatan pemasangan: C:\ProgramData\LOG-ROK-install.log

net session >nul 2>&1
if errorlevel 1 (
  echo GAGAL: jalankan sebagai Administrator. Klik kanan install-agent.bat, pilih Run as administrator.
  pause
  exit /b 1
)
if not exist "%~dp0install-agent.ps1" goto nofiles
if not exist "%~dp0logrok-agent.ps1" goto nofiles

powershell.exe -NoProfile -Command "if ($PSVersionTable.PSVersion.Major -lt 3) { exit 1 }"
if errorlevel 1 (
  echo GAGAL: PowerShell di PC ini versi 2. Agent butuh PowerShell 3 atau lebih baru.
  echo Windows 7: pasang .NET Framework 4.8, lalu WMF 5.1 [KB3191566], restart, lalu jalankan file ini lagi.
  pause
  exit /b 1
)
powershell.exe -NoProfile -Command "Get-ChildItem -LiteralPath '%~dp0' -Filter *.ps1 | Unblock-File" >nul 2>&1

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-agent.ps1" -Server "%SERVER%" -Token "%TOKEN%"
pause
exit /b

:nofiles
echo GAGAL: file agent tidak lengkap di folder %~dp0
echo Ekstrak dulu SEMUA isi zip ke folder di disk lokal, mis. C:\LOG-ROK-agent, lalu jalankan dari sana.
echo Jangan jalankan langsung dari dalam zip atau dari drive jaringan.
pause
exit /b 1
