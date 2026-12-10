@echo off
REM Terbitkan versi agent baru. Klik dua kali file ini, lalu ikuti petunjuknya.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\terbitkan-agent.ps1"
pause
