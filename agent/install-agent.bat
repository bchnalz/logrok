@echo off
REM ==== EDIT DUA BARIS INI SEKALI SAJA ====
set SERVER=http://192.168.1.10:8080
set TOKEN=ganti-token-ini
REM =========================================
REM Klik kanan file ini > Run as administrator
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-agent.ps1" -Server "%SERVER%" -Token "%TOKEN%"
pause
