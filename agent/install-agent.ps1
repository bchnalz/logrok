<#
  Pasang LOG-ROK Agent di PC klien. Jalankan sebagai Administrator (atau lewat GPO Startup Script / PsExec).
  Aman dijalankan ulang (untuk update agent / ganti server).
  Bisa di Windows 7 SP1 (perlu WMF 5.1), Windows 8.1, 10 dan 11.
  Catatan langkah dan error ditulis ke C:\ProgramData\LOG-ROK-install.log (tanpa token).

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
$LogFile = Join-Path $env:ProgramData 'LOG-ROK-install.log'
$script:Step = 'persiapan'

function Write-Step([string]$text, [string]$color = '') {
    if ($color) { Write-Host $text -ForegroundColor $color } else { Write-Host $text }
    try { Add-Content -Path $LogFile -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $text" } catch {}
}

# Error apa pun: tampilkan langkah, pesan dan barisnya, lalu berhenti dengan kode 1
trap {
    $line = if ($_.InvocationInfo) { $_.InvocationInfo.ScriptLineNumber } else { '?' }
    Write-Step "GAGAL saat $($script:Step): $($_.Exception.Message) (baris $line)" 'Red'
    Write-Step "Catatan lengkap: $LogFile" 'Yellow'
    exit 1
}

$os = Get-WmiObject Win32_OperatingSystem
Write-Step "=== Pasang LOG-ROK Agent di ${env:COMPUTERNAME}: $($os.Caption) $($os.Version), PowerShell $($PSVersionTable.PSVersion) ==="

$script:Step = 'memeriksa syarat'
if ($PSVersionTable.PSVersion.Major -lt 3) {
    Write-Step 'PowerShell di PC ini terlalu lama (versi 2). Agent butuh PowerShell 3 atau lebih baru.' 'Red'
    Write-Step 'Windows 7: pasang dulu .NET Framework 4.8, lalu Windows Management Framework 5.1 (KB3191566, file Win7AndW2K8R2-KB3191566-x64.zip atau -x86), restart, lalu jalankan installer ini lagi.' 'Yellow'
    exit 1
}
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Step 'Jalankan sebagai Administrator (klik kanan > Run as administrator).' 'Red'; exit 1 }
$src = Join-Path $PSScriptRoot 'logrok-agent.ps1'
if (-not (Test-Path $src)) {
    Write-Step "File logrok-agent.ps1 tidak ada di $PSScriptRoot. Ekstrak dulu seluruh isi zip ke satu folder di disk lokal (mis. C:\LOG-ROK-agent), jangan dijalankan dari dalam zip atau drive jaringan." 'Red'
    exit 1
}

# 1. Salin agent + konfigurasi
$script:Step = 'menyiapkan folder'
New-Item -ItemType Directory -Path $Dest -Force | Out-Null

# Hanya SYSTEM & Administrators yang boleh membaca/mengubah folder ini (token tidak terbaca user biasa).
# Izin dipasang di folder saja (tanpa /T) sebelum file disalin, lalu file mewarisinya.
# Dengan /T, (OI)(CI) ikut dipasang ke file dan membuat daftar izin file kosong (Access denied untuk semua).
& icacls.exe $Dest /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /Q | Out-Null
if ($LASTEXITCODE -ne 0) { throw "icacls gagal mengatur izin folder $Dest (kode $LASTEXITCODE)" }
# Perbaiki file sisa instalasi lama yang izinnya kosong: kembalikan ke izin warisan folder
if (Get-ChildItem -Path $Dest -Force) {
    & icacls.exe "$Dest\*" /reset /T /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "icacls gagal memperbaiki izin file lama di $Dest (kode $LASTEXITCODE)" }
}

$script:Step = 'menyalin agent'
Copy-Item -Path $src -Destination $Agent -Force
# File dari zip unduhan membawa tanda "dari internet"; bila kebijakan PC RemoteSigned, skrip bertanda itu ditolak
Get-ChildItem -Path $Dest -Filter '*.ps1' | ForEach-Object { Unblock-File -Path $_.FullName -ErrorAction SilentlyContinue }
$conf = New-Object Collections.Specialized.OrderedDictionary
$conf['server'] = $Server.TrimEnd('/'); $conf['token'] = $Token; $conf['interval'] = $IntervalMinutes; $conf['send_user'] = -not $NoUser
$conf | ConvertTo-Json | Set-Content -Path (Join-Path $Dest 'config.json') -Encoding UTF8

# Kunci publik penerbit: agent hanya mau memperbarui diri dengan file yang ditandatangani pasangannya
$pub = Join-Path $PSScriptRoot 'penerbit.xml'
if (Test-Path $pub) { Copy-Item -Path $pub -Destination (Join-Path $Dest 'penerbit.xml') -Force }
elseif (-not (Test-Path (Join-Path $Dest 'penerbit.xml'))) { Write-Step 'penerbit.xml tidak ada: agent ini TIDAK bisa update otomatis. Pakai paket dari terbitkan-agent.bat.' 'Yellow' }
Remove-Item (Join-Path $Dest 'update.json') -Force -ErrorAction SilentlyContinue

# Kebijakan skrip yang dipaksa lewat Group Policy mengalahkan -ExecutionPolicy Bypass
foreach ($scope in 'MachinePolicy', 'UserPolicy') {
    $pol = Get-ExecutionPolicy -Scope $scope
    if (@('AllSigned', 'Restricted') -contains $pol) {
        Write-Step "Group Policy memaksa kebijakan skrip '$pol' ($scope): agent tidak akan bisa jalan. Ubah GPO 'Turn on Script Execution' untuk PC ini." 'Red'
    }
}

# 2. Daftarkan 4 tugas terjadwal (jalan sebagai SYSTEM, tersembunyi).
# Lewat schtasks.exe dan XML, karena perintah ScheduledTasks PowerShell tidak ada di Windows 7.
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
function Esc([string]$s) { return [Security.SecurityElement]::Escape($s) }
function Register-LogrokTask([string]$name, [string]$mode, [string]$triggers, [int]$minutes, [bool]$catchUp, [string]$desc) {
    $script:Step = "mendaftarkan tugas '$name'"
    $args_ = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Agent`" -Mode $mode"
    $xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>$(Esc $desc)</Description></RegistrationInfo>
  <Triggers>$triggers</Triggers>
  <Principals><Principal id="Author"><UserId>S-1-5-18</UserId><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>$(([string]$catchUp).ToLower())</StartWhenAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <Hidden>true</Hidden>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT$($minutes)M</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author"><Exec><Command>$(Esc $ps)</Command><Arguments>$(Esc $args_)</Arguments></Exec></Actions>
</Task>
"@
    # Bukan di TEMP: di sebagian PC alamat TEMP memakai nama pendek (C:\Users\USERPC~1) yang sudah tidak ada
    $file = "$Dest\tugas-$mode.xml"
    [IO.File]::WriteAllText($file, $xml, [Text.Encoding]::Unicode)
    $ErrorActionPreference = 'Continue'   # teks error schtasks di stderr jangan dianggap pengecualian
    try {
        $out = & schtasks.exe /Create /TN $name /XML $file /F 2>&1
        if ($LASTEXITCODE -ne 0) { $msg = (@($out) | ForEach-Object { ([string]$_).Trim() } | Where-Object { $_ }) -join ' '; throw "schtasks: $msg" }
    } finally { Remove-Item $file -Force -ErrorAction SilentlyContinue }
}

# format 's' selalu memakai titik dua; 'HH:mm' mengikuti pemisah jam Windows (bisa titik) dan ditolak Penjadwal Tugas
$start = (Get-Date).Date.ToString('s')
$query = '<QueryList><Query Id="0" Path="System"><Select Path="System">*[System[Provider[@Name=''User32''] and (EventID=1074)]]</Select></Query></QueryList>'

# a) saat PC menyala
Register-LogrokTask 'LOG-ROK Startup' 'startup' '<BootTrigger><Enabled>true</Enabled></BootTrigger>' 4 $true 'LOG-ROK: lapor PC nyala + inventaris'
# b) heartbeat tiap N menit, tanpa batas waktu
Register-LogrokTask 'LOG-ROK Heartbeat' 'heartbeat' "<TimeTrigger><Repetition><Interval>PT$($IntervalMinutes)M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition><StartBoundary>$start</StartBoundary><Enabled>true</Enabled></TimeTrigger>" 4 $true "LOG-ROK: lapor masih nyala tiap $IntervalMinutes menit"
# c) saat shutdown / restart (event 1074 dari User32)
Register-LogrokTask 'LOG-ROK Shutdown' 'shutdown' "<EventTrigger><Enabled>true</Enabled><Subscription>$(Esc $query)</Subscription></EventTrigger>" 1 $false 'LOG-ROK: lapor PC dimatikan'
# d) pesan / restart dari petugas. Tanpa jadwal: hanya dimulai oleh heartbeat saat server punya perintah untuk PC ini
Register-LogrokTask 'LOG-ROK Perintah' 'command' '' 30 $false 'LOG-ROK: tampilkan pesan atau restart atas permintaan petugas IT'

$script:Step = 'selesai memasang'
Write-Step "LOG-ROK Agent terpasang di $Dest (server: $Server, heartbeat tiap $IntervalMinutes menit)" 'Green'

# 3. Uji kirim sekarang
if ($Quiet) {
    & schtasks.exe /Run /TN 'LOG-ROK Startup' | Out-Null
} else {
    $script:Step = 'menguji kirim'
    Write-Step 'Menguji kirim data ke server...'
    & $ps -NoProfile -ExecutionPolicy Bypass -File $Agent -Mode test
    if ($LASTEXITCODE -eq 0) { Write-Step 'BERHASIL. PC ini sudah muncul di dashboard LOG-ROK.' 'Green' }
    else {
        Write-Step "GAGAL kirim (kode $LASTEXITCODE). Agent sudah terpasang dan akan terus mencoba tiap $IntervalMinutes menit." 'Yellow'
        Write-Step "Cek alamat server, token, firewall/port antar-VLAN. Alasan gagalnya ada di $Dest\agent.log (buka sebagai Administrator)." 'Yellow'
        try { Get-Content (Join-Path $Dest 'agent.log') -Tail 8 | ForEach-Object { Write-Step "  log: $_" } } catch {}
    }
}
