<#
  LOG-ROK Agent (LOG Rekam Operasional Komputer)
  Dijalankan oleh Task Scheduler sebagai SYSTEM. Tidak ada jendela, tidak perlu interaksi pengguna.

  -Mode startup   : saat PC menyala  -> lapor nyala + inventaris lengkap
  -Mode heartbeat : tiap 5 menit     -> lapor "masih nyala" + kondisi (CPU/RAM/disk C:), inventaris tiap 24 jam
  -Mode shutdown  : saat shutdown    -> lapor mati
  -Mode command   : jalankan satu perintah dari server: tampilkan pesan, atau restart dengan hitung mundur
  -Mode test      : tampilkan data yang akan dikirim lalu kirim (untuk cek instalasi)

  Server hanya bisa meminta dua hal itu. Agent tidak menerima perintah atau skrip bebas.

  Yang dikirim: identitas PC (MAC, nama, IP), status nyala/mati, kondisi & inventaris hardware/software.
  Yang TIDAK dikirim: isi file, screenshot, riwayat browsing, ketikan, password.
  Kompatibel: Windows 10/11 (PowerShell 5.1).
#>
param(
    [ValidateSet('startup', 'heartbeat', 'shutdown', 'command', 'test')]
    [string]$Mode = 'heartbeat'
)

$ErrorActionPreference = 'SilentlyContinue'
$AgentVersion = '1.1'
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

# ------------------------------------------------------------------ perintah dari server
$CmdFile = Join-Path $Dir 'command.json'
$CmdTask = 'LOG-ROK Perintah'

function Send-State($cmd, [string]$state, [string]$detail = '', [bool]$users = $false) {
    $json = @{ mac = $cmd.mac; id = $cmd.id; state = $state; detail = $detail; users = $users } | ConvertTo-Json -Compress
    $uri = ([string]$cfg.server).TrimEnd('/') + '/api/command'
    return Invoke-RestMethod -Uri $uri -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($json)) -ContentType 'application/json; charset=utf-8' `
        -Headers @{ 'X-Token' = [string]$cfg.token } -TimeoutSec 10 -ErrorAction Stop
}

# Tampilkan kotak pesan di layar semua pengguna yang sedang login (juga lewat Remote Desktop).
# Hasil: users = jumlah pengguna aktif, shown = jumlah layar yang berhasil menampilkan pesan.
function Show-Message([string]$text, [int]$seconds = 0) {
    if (-not ('LogRok.Wts' -as [type])) {
        Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace LogRok {
  public static class Wts {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Info { public int Id; public string Station; public int State; }
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSEnumerateSessionsW")]
    static extern bool Enumerate(IntPtr server, int reserved, int version, out IntPtr list, out int count);
    [DllImport("wtsapi32.dll")]
    static extern void WTSFreeMemory(IntPtr p);
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSQuerySessionInformationW")]
    static extern bool Query(IntPtr server, int id, int cls, out IntPtr buf, out int bytes);
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSSendMessageW")]
    static extern bool Send(IntPtr server, int id, string title, int titleBytes, string text, int textBytes, int style, int timeout, out int response, bool wait);
    static bool HasUser(int id) {
      IntPtr buf; int n;
      if (!Query(IntPtr.Zero, id, 5, out buf, out n)) return false;
      string u = Marshal.PtrToStringUni(buf);
      WTSFreeMemory(buf);
      return !String.IsNullOrEmpty(u);
    }
    // Hasil: { pengguna login aktif, pesan yang berhasil tampil }
    public static int[] Show(string title, string text, int seconds) {
      IntPtr list; int count; int users = 0, shown = 0;
      if (!Enumerate(IntPtr.Zero, 0, 1, out list, out count)) throw new System.ComponentModel.Win32Exception();
      try {
        int size = Marshal.SizeOf(typeof(Info));
        for (int i = 0; i < count; i++) {
          Info s = (Info)Marshal.PtrToStructure(new IntPtr(list.ToInt64() + i * (long)size), typeof(Info));
          if (s.State != 0 || !HasUser(s.Id)) continue;   // 0 = aktif
          users++;
          int resp;
          // 0x51030 = ikon peringatan, selalu di depan, tampil paling atas
          if (Send(IntPtr.Zero, s.Id, title, title.Length * 2, text, text.Length * 2, 0x51030, seconds, out resp, false)) shown++;
        }
      } finally { WTSFreeMemory(list); }
      return new int[] { users, shown };
    }
  }
}
'@
    }
    $r = [LogRok.Wts]::Show('IT RSUD - LOG-ROK', $text, $seconds)
    return @{ users = $r[0]; shown = $r[1] }
}

function Invoke-Restart {
    # Jeda 15 detik memberi waktu agent melapor mati. Dengan jeda, Windows menutup aplikasi secara paksa.
    & "$env:SystemRoot\System32\shutdown.exe" /r /t 15 /d p:4:1 /c 'LOG-ROK: restart oleh petugas IT.'
    return $LASTEXITCODE -eq 0
}

# Simpan perintah dari balasan heartbeat, lalu jalankan di tugas terpisah karena heartbeat dibatasi 4 menit.
function Save-Command($command, [string]$mac) {
    try {
        $c = [ordered]@{ id = [int]$command.id; kind = [string]$command.kind; minutes = [int]$command.minutes
            message = [string]$command.message; mac = $mac; at = (Get-Date).ToUniversalTime().ToString('o') }
        $c | ConvertTo-Json | Set-Content -Path $CmdFile -Encoding UTF8 -ErrorAction Stop
        Start-ScheduledTask -TaskName $CmdTask -ErrorAction Stop
    } catch {
        Write-Log "Perintah tidak bisa dijalankan: $($_.Exception.Message)"
        Remove-Item $CmdFile -Force -ErrorAction SilentlyContinue
        try { Send-State @{ id = $command.id; mac = $mac } 'gagal' 'agent tidak bisa memulai perintah' | Out-Null } catch {}
    }
}

function Invoke-ServerCommand {
    if (-not (Test-Path $CmdFile)) { return }
    $cmd = Get-Content $CmdFile -Raw | ConvertFrom-Json
    Remove-Item $CmdFile -Force -ErrorAction SilentlyContinue   # satu perintah hanya dijalankan satu kali
    if (Test-Path $CmdFile) { Write-Log 'command.json tidak bisa dihapus, perintah diabaikan.'; return }
    $age = (Get-Date).ToUniversalTime() - ([datetime]$cmd.at).ToUniversalTime()
    if ($age.TotalMinutes -gt 5 -or $age.TotalMinutes -lt -1) { Write-Log "Perintah $($cmd.id) sudah lama, diabaikan."; return }
    if ($cmd.kind -notin 'pesan', 'restart') { Write-Log "Jenis perintah tidak dikenal: $($cmd.kind)"; return }
    try {
        if (-not (Send-State $cmd 'mulai').go) { Write-Log "Perintah $($cmd.id) dibatalkan."; return }

        if ($cmd.kind -eq 'pesan') {
            $text = [string]$cmd.message
            if ($text.Length -gt 300) { $text = $text.Substring(0, 300) }
            $m = Show-Message $text
            if ($m.shown -gt 0) { Send-State $cmd 'tampil' '' $true | Out-Null; Write-Log "Pesan $($cmd.id) tampil." }
            else { Send-State $cmd 'gagal' $(if ($m.users) { 'pesan gagal tampil' } else { 'tidak ada pengguna yang login' }) | Out-Null }
            return
        }

        $min = [int]$cmd.minutes
        if ($min -lt 5 -or $min -gt 15) { throw "hitung mundur tidak wajar: $min menit" }
        $deadline = (Get-Date).AddMinutes($min)
        $m = Show-Message ("Petugas IT akan me-restart komputer ini pukul {0:HH:mm} ({1} menit lagi).`n`nSimpan semua dokumen dan tutup aplikasi SEKARANG. Pekerjaan yang belum disimpan akan hilang.`n`nBelum siap? Segera hubungi petugas IT." -f $deadline, $min) ($min * 60)
        # Ada pengguna tetapi peringatan tidak tampil: jangan restart.
        if ($m.shown -lt $m.users) { Send-State $cmd 'gagal' 'peringatan tidak tampil, restart dibatalkan' | Out-Null; return }
        if (-not (Send-State $cmd 'tampil' '' ($m.users -gt 0)).go) {
            Show-Message 'Restart dibatalkan oleh petugas IT.' 120 | Out-Null; return
        }
        Write-Log "Perintah $($cmd.id): restart pukul $($deadline.ToString('HH:mm:ss'))"
        # Pakai penghitung waktu, bukan jam, supaya perubahan jam Windows tidak mempercepat restart.
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $total = $min * 60
        $reminded = $false
        while ($sw.Elapsed.TotalSeconds -lt $total) {
            Start-Sleep -Seconds ([int][math]::Max(1, [math]::Min(15, $total - $sw.Elapsed.TotalSeconds)))
            $go = $true
            try { $go = (Send-State $cmd 'cek').go } catch {}   # jaringan putus sesaat: izin terakhir tetap wajib
            if (-not $go) {
                Write-Log "Perintah $($cmd.id) dibatalkan."
                Show-Message 'Restart dibatalkan oleh petugas IT. Anda bisa melanjutkan pekerjaan.' 120 | Out-Null
                return
            }
            if (-not $reminded -and ($total - $sw.Elapsed.TotalSeconds) -le 75) {
                $reminded = $true
                Show-Message 'Komputer ini akan restart sekitar 1 menit lagi. Simpan pekerjaan Anda SEKARANG.' 60 | Out-Null
            }
        }
        # Izin terakhir dari server. Tanpa jawaban "go", PC tidak di-restart.
        if (-not (Send-State $cmd 'siap').go) {
            Write-Log "Perintah $($cmd.id): server tidak mengizinkan restart."
            Show-Message 'Restart dibatalkan oleh petugas IT.' 120 | Out-Null
            return
        }
        Write-Log "Perintah $($cmd.id): restart sekarang."
        if (-not (Invoke-Restart)) { throw 'shutdown.exe gagal dijalankan' }
    } catch {
        Write-Log "Perintah $($cmd.id) gagal: $($_.Exception.Message)"
        try { Send-State $cmd 'gagal' $_.Exception.Message | Out-Null } catch {}
        if ($deadline) { try { Show-Message 'Restart dibatalkan karena gangguan koneksi ke server IT.' 120 | Out-Null } catch {} }
    }
}

if ($Mode -eq 'command') { Invoke-ServerCommand; exit 0 }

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
        if ($Mode -eq 'heartbeat' -and $res.command) { Save-Command $res.command $id.mac }
        if ($Mode -in 'startup', 'test') { Write-Log "OK terkirim ke $($cfg.server) sebagai $($id.mac) ($($net.Ip))" }
        exit 0
    } catch {
        Write-Log "Gagal kirim (percobaan $i/$tries): $($_.Exception.Message)"
        if ($i -lt $tries) { Start-Sleep -Seconds 15 }   # saat boot, jaringan kadang belum siap
    }
}
exit 2
