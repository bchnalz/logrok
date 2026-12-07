<#
  LOG-ROK Agent (LOG Rekam Operasional Komputer)
  Dijalankan oleh Task Scheduler sebagai SYSTEM. Tidak ada jendela, tidak perlu interaksi pengguna.

  -Mode startup   : saat PC menyala  -> lapor nyala + inventaris lengkap
  -Mode heartbeat : tiap 5 menit     -> lapor "masih nyala" + kondisi (CPU/RAM/disk C:), inventaris tiap 24 jam
  -Mode shutdown  : saat shutdown    -> lapor mati
  -Mode test      : tampilkan data yang akan dikirim lalu kirim (untuk cek instalasi)

  Yang dikirim: identitas PC (MAC, nama, IP), status nyala/mati, kondisi & inventaris hardware/software.
  Yang TIDAK dikirim: isi file, screenshot, riwayat browsing, ketikan, password.
  Kompatibel: Windows 10/11 (PowerShell 5.1).
#>
param(
    [ValidateSet('startup', 'heartbeat', 'shutdown', 'test')]
    [string]$Mode = 'heartbeat'
)

$ErrorActionPreference = 'SilentlyContinue'
$AgentVersion = '1.0'
$Dir = $PSScriptRoot
if (-not $Dir) { $Dir = 'C:\ProgramData\LOG-ROK' }

function Write-Log([string]$msg) {
    $f = Join-Path $Dir 'agent.log'
    if ((Test-Path $f) -and ((Get-Item $f).Length -gt 200KB)) { Move-Item $f "$f.old" -Force }
    Add-Content -Path $f -Value ('{0:yyyy-MM-dd HH:mm:ss} [{1}] {2}' -f (Get-Date), $Mode, $msg)
    if ($Mode -eq 'test') { Write-Host $msg }
}

$cfgFile = Join-Path $Dir 'config.json'
if (-not (Test-Path $cfgFile)) { Write-Log "config.json tidak ditemukan di $Dir"; exit 1 }
$cfg = Get-Content $cfgFile -Raw | ConvertFrom-Json
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

# ------------------------------------------------------------------ helper
function Get-W([string]$Class, [string]$Namespace = 'root\cimv2', [string]$Filter = '') {
    $p = @{ ClassName = $Class; Namespace = $Namespace; ErrorAction = 'SilentlyContinue' }
    if ($Filter) { $p.Filter = $Filter }
    if (Get-Command Get-CimInstance -ErrorAction SilentlyContinue) { return Get-CimInstance @p }
    $p.Remove('ClassName'); $p.Class = $Class
    return Get-WmiObject @p
}

function ConvertTo-Date($v) {
    if ($null -eq $v -or $v -eq '') { return $null }
    if ($v -is [datetime]) { return $v }
    try { return [Management.ManagementDateTimeConverter]::ToDateTime([string]$v) } catch { return $null }
}

function ConvertTo-IsoUtc($v) {
    $d = ConvertTo-Date $v
    if ($null -eq $d) { return $null }
    return $d.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
}

function Format-Mac([string]$m) {
    $h = ($m -replace '[^0-9A-Fa-f]', '').ToUpper()
    if ($h.Length -ne 12) { return $null }
    return ($h -split '(..)' | Where-Object { $_ }) -join '-'
}

function Get-Text($arr) {
    if (-not $arr) { return '' }
    return (-join ($arr | Where-Object { $_ -ne 0 } | ForEach-Object { [char]$_ })).Trim()
}

# ------------------------------------------------------------------ jaringan & identitas
function Get-NetInfo {
    $cfgs = @(Get-W Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=True')
    $phys = @(Get-W Win32_NetworkAdapter -Filter 'PhysicalAdapter=True' |
        Where-Object { $_.MACAddress -and $_.PNPDeviceID -notmatch '^(ROOT|SW|SWD)\\' })
    $physMacs = @($phys | ForEach-Object { Format-Mac $_.MACAddress } | Where-Object { $_ } | Sort-Object -Unique)

    $primary = $cfgs | Where-Object { $_.DefaultIPGateway -and ($physMacs -contains (Format-Mac $_.MACAddress)) } |
        Sort-Object { [int]$_.IPConnectionMetric } | Select-Object -First 1
    if (-not $primary) { $primary = $cfgs | Where-Object { $_.DefaultIPGateway } | Sort-Object { [int]$_.IPConnectionMetric } | Select-Object -First 1 }
    if (-not $primary) { $primary = $cfgs | Select-Object -First 1 }

    $adapter = $null
    if ($primary) { $adapter = Get-W Win32_NetworkAdapter -Filter "Index=$($primary.Index)" }
    $type = 'Lainnya'
    if ($adapter) {
        if ($adapter.Name -match 'Wi-?Fi|Wireless|WLAN|802\.11') { $type = 'WiFi' }
        elseif ($adapter.AdapterTypeID -eq 0) { $type = 'LAN' }
    }
    $ip = $null; $subnet = $null
    if ($primary) {
        for ($i = 0; $i -lt @($primary.IPAddress).Count; $i++) {
            if (@($primary.IPAddress)[$i] -match '^\d+\.\d+\.\d+\.\d+$') { $ip = @($primary.IPAddress)[$i]; $subnet = @($primary.IPSubnet)[$i]; break }
        }
    }
    return [pscustomobject]@{
        ActiveMac = if ($primary) { Format-Mac $primary.MACAddress } else { $null }
        PhysMacs  = $physMacs
        Ip        = $ip
        Data      = [ordered]@{
            adapter  = if ($adapter) { $adapter.Name } else { $null }
            type     = $type
            subnet   = $subnet
            gateway  = if ($primary) { @($primary.DefaultIPGateway)[0] } else { $null }
            dns      = @(if ($primary) { $primary.DNSServerSearchOrder })
            dhcp     = if ($primary) { [bool]$primary.DHCPEnabled } else { $null }
            all_macs = $physMacs
        }
    }
}

# MAC identitas disimpan di id.txt supaya tetap sama walau PC pindah LAN <-> WiFi.
function Get-Identity($net) {
    $idFile = Join-Path $Dir 'id.txt'
    $saved = $null
    if (Test-Path $idFile) { $saved = (Get-Content $idFile -TotalCount 1).Trim() }
    if ($saved -and ($net.PhysMacs -contains $saved)) { return @{ mac = $saved; prev = $null } }
    $mac = $net.ActiveMac
    if (-not $mac -or ($net.PhysMacs.Count -gt 0 -and $net.PhysMacs -notcontains $mac)) { $mac = $net.PhysMacs | Select-Object -First 1 }
    if (-not $mac) { $mac = $net.ActiveMac }
    if ($mac) { Set-Content -Path $idFile -Value $mac }
    # $saved tidak ada lagi di PC ini -> kartu jaringan diganti, server memindahkan riwayatnya
    return @{ mac = $mac; prev = $saved }
}

# ------------------------------------------------------------------ kondisi (ringan, tiap heartbeat)
function Get-Health($os) {
    $h = [ordered]@{}
    $load = (Get-W Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
    if ($null -ne $load) { $h.cpu_pct = [math]::Round($load) }
    if ($os.TotalVisibleMemorySize) {
        $h.ram_total_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
        $h.ram_pct = [math]::Round((1 - $os.FreePhysicalMemory / $os.TotalVisibleMemorySize) * 100)
    }
    $c = Get-W Win32_LogicalDisk -Filter "DeviceID='C:'"
    if ($c -and $c.Size) {
        $h.c_free_gb = [math]::Round($c.FreeSpace / 1GB, 1)
        $h.c_total_gb = [math]::Round($c.Size / 1GB, 1)
    }
    return $h
}

# ------------------------------------------------------------------ inventaris (harian)
function Get-Inventory($os) {
    $inv = [ordered]@{ collected_at = ConvertTo-IsoUtc (Get-Date) }
    try {
        $cs = Get-W Win32_ComputerSystem
        $bios = Get-W Win32_BIOS
        $inv.manufacturer = $cs.Manufacturer
        $inv.model = $cs.Model
        $inv.domain = $cs.Domain
        $inv.serial = $bios.SerialNumber
        $inv.bios = $bios.SMBIOSBIOSVersion
        $inv.cpu = ((Get-W Win32_Processor | Select-Object -First 1).Name -replace '\s+', ' ').Trim()
        $mem = (Get-W Win32_PhysicalMemory | Measure-Object -Property Capacity -Sum).Sum
        if (-not $mem) { $mem = $cs.TotalPhysicalMemory }
        $inv.ram_gb = [math]::Round($mem / 1GB)
    } catch { Write-Log "hardware: $_" }

    # Disk fisik + kesehatan
    try {
        $disks = @()
        if (Get-Command Get-PhysicalDisk -ErrorAction SilentlyContinue) {
            foreach ($d in Get-PhysicalDisk | Where-Object { $_.BusType -ne 'USB' }) {
                $t = [string]$d.MediaType
                if ($t -eq 'Unspecified' -or -not $t) { $t = if ($d.BusType -eq 'NVMe' -or $d.FriendlyName -match 'SSD|NVMe') { 'SSD' } else { '?' } }
                $disks += [ordered]@{ model = $d.FriendlyName; type = $t; size_gb = [math]::Round($d.Size / 1GB); health = [string]$d.HealthStatus }
            }
        } else {
            foreach ($d in Get-W Win32_DiskDrive | Where-Object { $_.InterfaceType -ne 'USB' }) {
                $t = if ($d.Model -match 'SSD|NVMe') { 'SSD' } else { '?' }
                $disks += [ordered]@{ model = $d.Model; type = $t; size_gb = [math]::Round($d.Size / 1GB); health = $d.Status }
            }
        }
        $inv.disks = @($disks)
    } catch { Write-Log "disk: $_" }

    # Windows
    try {
        $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        $inv.os_name = $os.Caption -replace '^Microsoft ', ''
        $inv.os_version = if ($cv.DisplayVersion) { $cv.DisplayVersion } else { $cv.ReleaseId }
        $inv.os_build = "$($os.BuildNumber).$($cv.UBR)"
        $inv.os_install_date = ConvertTo-IsoUtc $os.InstallDate
    } catch {}

    # Lisensi Windows & Office
    try {
        $lic = @(Get-W SoftwareLicensingProduct -Filter 'PartialProductKey IS NOT NULL')
        $win = @($lic | Where-Object { $_.ApplicationID -eq '55c92734-d682-4d71-983e-d6ec3f16059f' })
        if ($win.Count) { $inv.win_activated = [bool]($win | Where-Object { $_.LicenseStatus -eq 1 }) }
        $offLic = @($lic | Where-Object { $_.Name -match 'Office' })

        $keys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
        $apps = Get-ItemProperty $keys | Where-Object {
            $_.DisplayName -match '^Microsoft (Office|365)' -and $_.DisplayName -notmatch 'MUI|Proofing|Language|Shared|Click-to-Run|Visio Viewer|Access database engine|Tools|Licensing' -and -not $_.SystemComponent
        } | Sort-Object DisplayName -Unique
        $office = @()
        foreach ($a in $apps) {
            $act = $null
            if ($offLic.Count) { $act = [bool]($offLic | Where-Object { $_.LicenseStatus -eq 1 }) }
            $office += [ordered]@{ name = $a.DisplayName; version = $a.DisplayVersion; activated = $act }
        }
        $inv.office = @($office)
    } catch { Write-Log "lisensi: $_" }

    # Antivirus (Windows Security Center)
    try {
        $av = @()
        foreach ($p in Get-W AntiVirusProduct -Namespace 'root\SecurityCenter2') {
            $hex = '{0:X6}' -f [int]$p.productState
            $av += [ordered]@{
                name     = $p.displayName
                enabled  = @('10', '11') -contains $hex.Substring(2, 2)
                uptodate = $hex.Substring(4, 2) -eq '00'
            }
        }
        $inv.antivirus = @($av)
    } catch { Write-Log "antivirus: $_" }

    # Windows Update terakhir (bukan update definisi antivirus)
    try {
        $last = $null
        $sess = New-Object -ComObject Microsoft.Update.Session
        $srch = $sess.CreateUpdateSearcher()
        $n = $srch.GetTotalHistoryCount()
        if ($n -gt 0) {
            $last = $srch.QueryHistory(0, [math]::Min($n, 100)) |
                Where-Object { $_.ResultCode -eq 2 -and $_.Title -notmatch 'Defender|Security Intelligence|antimalware|Malicious Software' } |
                Sort-Object Date -Descending | Select-Object -First 1 -ExpandProperty Date
        }
        if (-not $last) { $last = Get-HotFix | Where-Object { $_.InstalledOn } | Sort-Object InstalledOn -Descending | Select-Object -First 1 -ExpandProperty InstalledOn }
        $inv.last_update = ConvertTo-IsoUtc $last
    } catch { Write-Log "update: $_" }
    $inv.reboot_pending = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
        (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')

    # Printer & monitor
    try {
        $inv.printers = @(Get-W Win32_Printer | Where-Object { $_.Name -notmatch '^(Fax|OneNote|Microsoft XPS)' } |
            ForEach-Object { [ordered]@{ name = $_.Name; default = [bool]$_.Default; network = [bool]$_.Network } })
    } catch {}
    try {
        $inv.monitors = @(Get-W WmiMonitorID -Namespace 'root\wmi' | ForEach-Object {
            [ordered]@{ maker = Get-Text $_.ManufacturerName; name = Get-Text $_.UserFriendlyName; serial = Get-Text $_.SerialNumberID } })
    } catch {}

    # Blue screen & mati mendadak 7 hari terakhir
    $since = (Get-Date).AddDays(-7)
    try {
        $inv.bsod_7d = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 1001; StartTime = $since;
            ProviderName = 'Microsoft-Windows-WER-SystemErrorReporting', 'BugCheck' } -ErrorAction Stop).Count
    } catch { $inv.bsod_7d = 0 }
    try {
        $inv.unexpected_shutdown_7d = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 41; StartTime = $since;
            ProviderName = 'Microsoft-Windows-Kernel-Power' } -ErrorAction Stop).Count
    } catch { $inv.unexpected_shutdown_7d = 0 }
    return $inv
}

# ------------------------------------------------------------------ kirim
function Send-Report($body, [int]$timeout = 20) {
    $json = $body | ConvertTo-Json -Depth 6 -Compress
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    $uri = ([string]$cfg.server).TrimEnd('/') + '/api/report'
    return Invoke-RestMethod -Uri $uri -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' `
        -Headers @{ 'X-Token' = [string]$cfg.token } -TimeoutSec $timeout -ErrorAction Stop
}

# ------------------------------------------------------------------ main
# Jitter: sebar waktu kirim supaya 1000 PC tidak melapor di detik yang sama.
switch ($Mode) {
    'heartbeat' { Start-Sleep -Seconds (Get-Random -Minimum 0 -Maximum 60) }
    'startup'   { Start-Sleep -Seconds (Get-Random -Minimum 5 -Maximum 45) }
}
$os = Get-W Win32_OperatingSystem
$net = Get-NetInfo
$id = Get-Identity $net
if (-not $id.mac) { Write-Log 'Tidak ada kartu jaringan / MAC.'; exit 1 }
$cs = Get-W Win32_ComputerSystem

$evName = if ($Mode -eq 'test') { 'startup' } else { $Mode }
$body = [ordered]@{
    event         = $evName
    mac           = $id.mac
    prev_mac      = $id.prev
    hostname      = $env:COMPUTERNAME
    ip            = $net.Ip
    os            = ($os.Caption -replace '^Microsoft ', '')
    user          = $cs.UserName
    boot_time     = ConvertTo-IsoUtc $os.LastBootUpTime
    agent_version = $AgentVersion
}
if ($cfg.send_user -eq $false) { $body.Remove('user') }

if ($Mode -ne 'shutdown') {
    $body.health = Get-Health $os
    $body.net = $net.Data
    $stamp = Join-Path $Dir 'inventory.stamp'
    $invDue = ($Mode -in 'startup', 'test') -or -not (Test-Path $stamp) -or ((Get-Item $stamp).LastWriteTime -lt (Get-Date).AddHours(-24))
    if ($invDue) { $body.inventory = Get-Inventory $os }
}

if ($Mode -eq 'test') {
    Write-Host '--- Data yang dikirim ---'
    Write-Host ($body | ConvertTo-Json -Depth 6)
}

$tries = switch ($Mode) { 'startup' { 8 } 'shutdown' { 1 } default { 2 } }
for ($i = 1; $i -le $tries; $i++) {
    try {
        $res = Send-Report $body $(if ($Mode -eq 'shutdown') { 5 } else { 20 })
        if ($body.Contains('inventory')) { Set-Content -Path (Join-Path $Dir 'inventory.stamp') -Value (Get-Date -Format o) }
        elseif ($res.need_inventory) { Remove-Item (Join-Path $Dir 'inventory.stamp') -ErrorAction SilentlyContinue }
        if ($Mode -in 'startup', 'test') { Write-Log "OK terkirim ke $($cfg.server) sebagai $($id.mac) ($($net.Ip))" }
        exit 0
    } catch {
        Write-Log "Gagal kirim (percobaan $i/$tries): $($_.Exception.Message)"
        if ($i -lt $tries) { Start-Sleep -Seconds 15 }   # saat boot, jaringan kadang belum siap
    }
}
exit 2
