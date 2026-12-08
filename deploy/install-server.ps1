<#
  Pasang server LOG-ROK di PC Windows yang selalu nyala, berjalan otomatis seperti service.
  Jalankan sebagai Administrator dari folder hasil download/clone repo:
    powershell -ExecutionPolicy Bypass -File deploy\install-server.ps1

  Yang dilakukan:
   1. Cek Python (harus terpasang "for all users", bukan versi Microsoft Store)
   2. Buat config.env (token acak + password dashboard) bila belum ada
   3. Buka port di Windows Firewall untuk semua jaringan/VLAN
   4. Daftarkan tugas "LOG-ROK Server" (jalan saat PC menyala sebagai SYSTEM, restart otomatis bila mati)
   5. Daftarkan tugas "LOG-ROK Backup" (backup database + bersihkan log lama tiap jam 01:00)
   6. Jalankan server dan uji
#>
param([int]$Port = 8080)
$ErrorActionPreference = 'Stop'
$App = Split-Path -Parent $PSScriptRoot

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Jalankan sebagai Administrator.' -ForegroundColor Red; exit 1 }

# 1. Python
$py = $null
foreach ($cand in @((Get-Command py.exe -ErrorAction SilentlyContinue), (Get-Command python.exe -ErrorAction SilentlyContinue))) {
    if ($cand -and $cand.Source -notmatch 'WindowsApps') { $py = $cand.Source; break }
}
if (-not $py) {
    Write-Host 'Python belum terpasang. Download dari https://www.python.org/downloads/windows/ lalu saat install centang' -ForegroundColor Red
    Write-Host '"Add python.exe to PATH" dan pilih "Customize installation > Install Python for all users".' -ForegroundColor Red
    exit 1
}
$pyArgsPrefix = if ($py -match 'py\.exe$') { '-3 ' } else { '' }
$ver = & $py @(if ($pyArgsPrefix) { '-3' }) -c "import sys;print('%d.%d' % sys.version_info[:2])"
if ([version]$ver -lt [version]'3.9') { Write-Host "Python $ver terlalu lama, minimal 3.9" -ForegroundColor Red; exit 1 }
# Tugas berjalan sebagai SYSTEM, dan launcher py.exe tidak menemukan Python milik user. Pakai python.exe langsung.
$py = (& $py @(if ($pyArgsPrefix) { '-3' }) -c "import sys;print(sys.executable)").Trim()
$pyArgsPrefix = ''
Write-Host "Python $ver : $py"

# 2. config.env
$cfg = Join-Path $App 'config.env'
if (-not (Test-Path $cfg)) {
    $bytes = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $token = [Convert]::ToBase64String($bytes).Replace('+', 'A').Replace('/', 'B').TrimEnd('=')
    $sec = Read-Host 'Buat password dashboard (login: admin)' -AsSecureString
    $pass = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    (Get-Content (Join-Path $App 'config.env.example')) `
        -replace '^LOGROK_TOKEN=.*', "LOGROK_TOKEN=$token" `
        -replace '^LOGROK_ADMIN_PASS=.*', "LOGROK_ADMIN_PASS=$pass" `
        -replace '^LOGROK_PORT=.*', "LOGROK_PORT=$Port" | Set-Content $cfg -Encoding UTF8
    & icacls.exe $cfg /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' /Q | Out-Null
    Write-Host 'config.env dibuat.'
}
$token = ((Get-Content $cfg | Where-Object { $_ -match '^LOGROK_TOKEN=' }) -replace '^LOGROK_TOKEN=', '').Trim()

# 3. Firewall (semua profil & semua alamat sumber, supaya PC dari VLAN lain bisa lapor)
Get-NetFirewallRule -DisplayName 'LOG-ROK Server' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'LOG-ROK Server' -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any | Out-Null
Write-Host "Firewall: port TCP $Port dibuka."

# 4 & 5. Tugas terjadwal
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$runArgs = "$pyArgsPrefix`"$App\run_local.py`" $Port"
$srvSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Unregister-ScheduledTask -TaskName 'LOG-ROK Server' -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName 'LOG-ROK Server' -Principal $principal -Settings $srvSettings `
    -Action (New-ScheduledTaskAction -Execute $py -Argument $runArgs -WorkingDirectory $App) `
    -Trigger (New-ScheduledTaskTrigger -AtStartup) -Description 'LOG-ROK server + dashboard' | Out-Null

$bkSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Unregister-ScheduledTask -TaskName 'LOG-ROK Backup' -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName 'LOG-ROK Backup' -Principal $principal -Settings $bkSettings `
    -Action (New-ScheduledTaskAction -Execute $py -Argument "$pyArgsPrefix`"$App\backup.py`"" -WorkingDirectory $App) `
    -Trigger (New-ScheduledTaskTrigger -Daily -At '01:00') -Description 'LOG-ROK backup database harian' | Out-Null

# 6. Jalankan & uji
Stop-ScheduledTask -TaskName 'LOG-ROK Server' -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName 'LOG-ROK Server'
Start-Sleep -Seconds 4
try {
    $r = Invoke-RestMethod "http://127.0.0.1:$Port/api/ping" -TimeoutSec 10
    $ips = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127|169\.254)\.' }).IPAddress -join ', '
    Write-Host ''
    Write-Host "LOG-ROK $($r.version) BERJALAN." -ForegroundColor Green
    Write-Host "  Dashboard : http://<IP-server>:$Port/   (IP PC ini: $ips)"
    Write-Host "  Login     : admin / (password yang tadi dibuat)"
    Write-Host "  Token agent (isi di install-agent.bat): $token"
} catch {
    Write-Host "Server belum menjawab. Coba jalankan manual untuk melihat error:  $py $runArgs" -ForegroundColor Yellow
}
