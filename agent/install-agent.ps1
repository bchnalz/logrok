<#
  Pasang LOG-ROK Agent di PC klien. Jalankan sebagai Administrator (atau lewat GPO Startup Script / PsExec).
  Aman dijalankan ulang (untuk update agent / ganti server).

  Contoh:
    powershell -ExecutionPolicy Bypass -File install-agent.ps1 -Server http://192.168.1.10:8080 -Token RAHASIA
#>
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][string]$Token,
    [int]$IntervalMinutes = 5,
    [switch]$NoUser,          # jangan kirim nama user yang login
    [switch]$Quiet            # untuk deploy massal: tanpa uji kirim interaktif
)
$ErrorActionPreference = 'Stop'
$Dest = 'C:\ProgramData\LOG-ROK'
$Agent = Join-Path $Dest 'logrok-agent.ps1'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Jalankan sebagai Administrator (klik kanan > Run as administrator).' -ForegroundColor Red; exit 1 }

# 1. Salin agent + konfigurasi
New-Item -ItemType Directory -Path $Dest -Force | Out-Null
Copy-Item -Path (Join-Path $PSScriptRoot 'logrok-agent.ps1') -Destination $Agent -Force
[ordered]@{ server = $Server.TrimEnd('/'); token = $Token; interval = $IntervalMinutes; send_user = -not $NoUser } |
    ConvertTo-Json | Set-Content -Path (Join-Path $Dest 'config.json') -Encoding UTF8

# Hanya SYSTEM & Administrators yang boleh membaca/mengubah folder ini (token tidak terbaca user biasa)
& icacls.exe $Dest /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /T /Q | Out-Null

# 2. Daftarkan 3 tugas terjadwal (jalan sebagai SYSTEM, tersembunyi)
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
function New-Act([string]$mode) {
    New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Agent`" -Mode $mode"
}
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -Hidden

foreach ($n in 'LOG-ROK Startup', 'LOG-ROK Heartbeat', 'LOG-ROK Shutdown') {
    Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
}

# a) saat PC menyala
Register-ScheduledTask -TaskName 'LOG-ROK Startup' -Action (New-Act 'startup') -Principal $principal -Settings $settings `
    -Trigger (New-ScheduledTaskTrigger -AtStartup) -Description 'LOG-ROK: lapor PC nyala + inventaris' | Out-Null

# b) heartbeat tiap N menit
$hb = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
Register-ScheduledTask -TaskName 'LOG-ROK Heartbeat' -Action (New-Act 'heartbeat') -Principal $principal -Settings $settings `
    -Trigger $hb -Description "LOG-ROK: lapor masih nyala tiap $IntervalMinutes menit" | Out-Null

# c) saat shutdown / restart (event 1074 dari User32)
$cls = Get-CimClass -ClassName MSFT_TaskEventTrigger -Namespace 'Root/Microsoft/Windows/TaskScheduler'
$ev = New-CimInstance -CimClass $cls -ClientOnly
$ev.Enabled = $true
$ev.Subscription = '<QueryList><Query Id="0" Path="System"><Select Path="System">*[System[Provider[@Name=''User32''] and (EventID=1074)]]</Select></Query></QueryList>'
$sdSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -Hidden
Register-ScheduledTask -TaskName 'LOG-ROK Shutdown' -Action (New-Act 'shutdown') -Principal $principal -Settings $sdSettings `
    -Trigger $ev -Description 'LOG-ROK: lapor PC dimatikan' | Out-Null

Write-Host "LOG-ROK Agent terpasang di $Dest (server: $Server, heartbeat tiap $IntervalMinutes menit)" -ForegroundColor Green

# 3. Uji kirim sekarang
if ($Quiet) {
    Start-ScheduledTask -TaskName 'LOG-ROK Startup'
} else {
    Write-Host 'Menguji kirim data ke server...'
    & $ps -NoProfile -ExecutionPolicy Bypass -File $Agent -Mode test
    if ($LASTEXITCODE -eq 0) { Write-Host 'BERHASIL. PC ini sudah muncul di dashboard LOG-ROK.' -ForegroundColor Green }
    else { Write-Host "GAGAL kirim. Cek: alamat server, token, firewall/port antar-VLAN. Log: $Dest\agent.log" -ForegroundColor Yellow }
}
