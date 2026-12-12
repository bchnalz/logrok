<#
  LOG-ROK Agent (LOG Rekam Operasional Komputer)
  Dijalankan oleh Task Scheduler sebagai SYSTEM. Tidak ada jendela, tidak perlu interaksi pengguna.

  -Mode startup   : saat PC menyala  -> lapor nyala + inventaris lengkap
  -Mode heartbeat : tiap 5 menit     -> lapor "masih nyala" + kondisi (CPU/RAM/disk C:), inventaris tiap 24 jam
  -Mode shutdown  : saat shutdown    -> lapor mati
  -Mode command   : jalankan satu perintah dari server (daftar tetap, lihat Invoke-ServerCommand)
  -Mode verify    : dipakai saat update: versi baru membuktikan bisa melapor sebelum dipasang
  -Mode test      : tampilkan data yang akan dikirim lalu kirim (untuk cek instalasi)

  Perintah yang diterima hanya dari daftar tetap: pesan, pengumuman, restart, logoff, matikan terjadwal (bisa ditunda pengguna),
  perbaiki printer, perbaiki jaringan, bersihkan disk, Windows Update, ganti nama PC, ganti IP (kembali otomatis bila gagal).
  Isi tiap perintah diperiksa lagi di sini. Agent tidak menerima perintah atau skrip bebas.
  Update agent hanya diterima bila ditandatangani dengan kunci penerbit (pasangan penerbit.xml di folder ini).

  Yang dikirim: identitas PC (MAC, nama, IP), status nyala/mati, kondisi & inventaris hardware/software, statistik kartu jaringan,
  hasil ping, nama program yang terhubung ke jaringan (tanpa isi datanya), flashdisk yang terpasang, laporan dari ikon Lapor ke IT.
  Yang TIDAK dikirim: isi file, isi lalu lintas jaringan, screenshot, riwayat browsing, ketikan, password.
  Kompatibel: Windows 10/11 (PowerShell 5.1).
#>
param(
    [ValidateSet('startup', 'heartbeat', 'shutdown', 'command', 'verify', 'test')]
    [string]$Mode = 'heartbeat'
)

$ErrorActionPreference = 'SilentlyContinue'
$AgentVersion = '1.8'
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
    return $d.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ', [Globalization.CultureInfo]::InvariantCulture)   # tanpa ini ':' mengikuti pemisah jam Windows, bisa jadi titik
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
        IfIndex   = if ($primary) { [int]$primary.InterfaceIndex } else { 0 }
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

# ------------------------------------------------------------------ printer default
# Printer default adalah pengaturan per pengguna, sedangkan agent berjalan sebagai SYSTEM. Jadi dibaca dari registry
# pengguna yang login, lalu diingat di printer.txt karena saat PC baru nyala belum ada yang login.
$PrinterFile = Join-Path $Dir 'printer.txt'

function Get-SavedPrinter {
    if (Test-Path $PrinterFile) { return [string](Get-Content $PrinterFile -TotalCount 1 -Encoding UTF8) }
    return ''
}

function Get-UserPrinter([string]$user) {
    if (-not $user) { return '' }
    try {
        $sid = (New-Object Security.Principal.NTAccount($user)).Translate([Security.Principal.SecurityIdentifier]).Value
        $key = "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows NT\CurrentVersion\Windows"
        $dev = [string](Get-ItemProperty -LiteralPath $key -Name Device -ErrorAction Stop).Device
        return ($dev -replace ',[^,]*,[^,]*$', '').Trim()   # "Nama printer,winspool,Ne07:"
    } catch { return '' }
}

# Simpan printer default pengguna. Hasil: $true bila berubah, supaya inventaris dikirim ulang.
function Update-Printer([string]$user) {
    $p = Get-UserPrinter $user
    if (-not $p -or $p -eq (Get-SavedPrinter)) { return $false }
    Set-Content -Path $PrinterFile -Value $p -Encoding UTF8
    return (Get-SavedPrinter) -eq $p   # gagal menyimpan (mis. disk penuh): jangan kirim ulang terus-menerus
}

# ------------------------------------------------------------------ Reliability Monitor (7 hari)
function Get-Reliability {
    $r = [ordered]@{}
    $m = Get-W Win32_ReliabilityStabilityMetrics | Sort-Object { ConvertTo-Date $_.TimeGenerated } -Descending | Select-Object -First 1
    if ($m) { $r.index = [math]::Round([double]$m.SystemStabilityIndex, 1) }
    $since = [Management.ManagementDateTimeConverter]::ToDmtfDateTime((Get-Date).AddDays(-7))
    $items = foreach ($x in Get-W Win32_ReliabilityRecords -Filter "TimeGenerated >= '$since'") {
        $kind = switch ("$($x.SourceName) $($x.EventIdentifier)") {
            'Application Error 1000' { 'crash' }
            'Application Hang 1002' { 'hang' }
            'Microsoft-Windows-WindowsUpdateClient 20' { 'update' }
        }
        # Kode 9XXXXXXXXXXX- = aplikasi Microsoft Store, bukan Windows Update
        if (-not $kind -or -not $x.ProductName -or ($kind -eq 'update' -and $x.ProductName -match '^9[A-Z0-9]{11}-')) { continue }
        [pscustomobject]@{ kind = $kind; name = [string]$x.ProductName; at = ConvertTo-Date $x.TimeGenerated }
    }
    $r.items = @($items | Group-Object kind, name | Sort-Object Count -Descending | Select-Object -First 15 | ForEach-Object {
        $g = $_.Group[0]
        [ordered]@{ kind = $g.kind; name = $g.name; count = $_.Count
            last = ConvertTo-IsoUtc ($_.Group | Sort-Object at -Descending | Select-Object -First 1).at } })
    return $r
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
        $inv.lic = Get-LicenseSigns @($lic | Where-Object { $_.LicenseStatus -eq 1 })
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
        $def = Get-SavedPrinter
        $inv.printers = @(Get-W Win32_Printer | Where-Object { $_.Name -eq $def -or $_.Name -notmatch '^(Fax|OneNote|Microsoft XPS)' } |
            ForEach-Object { [ordered]@{ name = $_.Name; default = $_.Name -eq $def; network = [bool]$_.Network } })
        # Printer jaringan yang hanya terpasang untuk pengguna itu tidak terlihat oleh SYSTEM
        if ($def -match '^\\\\' -and -not ($inv.printers | Where-Object { $_.default })) {
            $inv.printers += [ordered]@{ name = $def; default = $true; network = $true }
        }
    } catch {}
    try {
        $inv.monitors = @(Get-W WmiMonitorID -Namespace 'root\wmi' | ForEach-Object {
            [ordered]@{ maker = Get-Text $_.ManufacturerName; name = Get-Text $_.UserFriendlyName; serial = Get-Text $_.SerialNumberID } })
    } catch {}

    try { $inv.reliability = Get-Reliability } catch { Write-Log "reliability: $_" }
    try { $inv.apps = Get-Apps } catch { Write-Log "aplikasi: $_" }
    try { $inv.bios_date = ConvertTo-IsoUtc (Get-W Win32_BIOS).ReleaseDate } catch {}
    try { $id = Get-BeDeskId; if ($id) { $inv.bedesk_id = $id } } catch { Write-Log "bedesk: $_" }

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

# ------------------------------------------------------------------ jendela pesan
# Agent berjalan sebagai SYSTEM dan tidak punya layar. Jendela dibuka di layar pengguna, dengan hak pengguna itu sendiri,
# dari folder Program Files yang bisa dibaca tetapi tidak bisa diubah pengguna biasa.
$UiDir = Join-Path $env:ProgramFiles 'LOG-ROK'
$UiScript = @'
param([string]$Data, [string]$Ready, [string]$Tunda)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
$d = [IO.File]::ReadAllText($Data, [Text.Encoding]::UTF8) | ConvertFrom-Json
[xml]$x = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
  Width="520" SizeToContent="Height" ResizeMode="NoResize" WindowStartupLocation="CenterScreen" Topmost="True" ShowActivated="False"
  Background="White" FontFamily="Segoe UI" FontSize="14" Foreground="#1F2937" UseLayoutRounding="True">
  <StackPanel>
    <DockPanel Margin="24,18,24,14">
      <Image x:Name="Logo" Width="56" Height="56" Margin="0,0,14,0" DockPanel.Dock="Left" RenderOptions.BitmapScalingMode="HighQuality"/>
      <StackPanel VerticalAlignment="Center">
        <TextBlock x:Name="Org" FontSize="17" FontWeight="SemiBold" Foreground="#123B6D" TextWrapping="Wrap"/>
        <TextBlock x:Name="Unit" Foreground="#4B5563" TextWrapping="Wrap"/>
      </StackPanel>
    </DockPanel>
    <Border Height="3" Background="#123B6D"/>
    <StackPanel Margin="24,18,24,18">
      <TextBlock x:Name="Head" FontSize="20" FontWeight="SemiBold" TextWrapping="Wrap" Margin="0,0,0,8"/>
      <TextBlock x:Name="Left" FontSize="15" FontWeight="SemiBold" Foreground="#B42318" Margin="0,0,0,8"/>
      <TextBlock x:Name="Body" FontSize="15" LineHeight="22" TextWrapping="Wrap"/>
      <Grid Margin="0,16,0,0">
        <Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
        <TextBlock x:Name="Keys" Foreground="#4B5563" LineHeight="21" Margin="0,0,16,0"/>
        <TextBlock x:Name="Vals" Grid.Column="1" LineHeight="21"/>
      </Grid>
    </StackPanel>
    <Border Background="#F1F4F8" Padding="24,12">
      <DockPanel>
        <Button x:Name="Ok" DockPanel.Dock="Right" Content="Mengerti" MinWidth="104" Height="34" Margin="16,0,0,0" FontWeight="SemiBold"
          Background="#123B6D" Foreground="White" BorderThickness="0" VerticalAlignment="Center"/>
        <Button x:Name="Snooze" DockPanel.Dock="Right" Content="Tunda 1 jam" MinWidth="104" Height="34" Margin="16,0,0,0" FontWeight="SemiBold"
          Background="White" Foreground="#123B6D" BorderBrush="#123B6D" BorderThickness="1" VerticalAlignment="Center" Visibility="Collapsed"/>
        <TextBlock x:Name="Note" FontSize="12.5" Foreground="#4B5563" TextWrapping="Wrap" VerticalAlignment="Center"/>
      </DockPanel>
    </Border>
  </StackPanel>
</Window>
"@
$w = [Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $x))
function G($n) { $w.FindName($n) }
$w.Title = "$($d.unit) - $($d.org)"
(G Org).Text = $d.org; (G Unit).Text = $d.unit; (G Head).Text = $d.title; (G Body).Text = $d.text
try {
    if (-not $d.logo) { throw 'tanpa logo' }
    $b = New-Object Windows.Media.Imaging.BitmapImage
    $b.BeginInit(); $b.CacheOption = 'OnLoad'; $b.StreamSource = New-Object IO.MemoryStream(, [Convert]::FromBase64String($d.logo)); $b.EndInit()
    (G Logo).Source = $b; $w.Icon = $b
} catch { (G Logo).Visibility = 'Collapsed' }
$rows = @(@('Komputer', $env:COMPUTERNAME), @('Petugas', $d.officer), @('Hubungi', $d.contact)) | Where-Object { $_[1] }
(G Keys).Text = @($rows | ForEach-Object { $_[0] }) -join "`n"
(G Vals).Text = @($rows | ForEach-Object { $_[1] }) -join "`n"
(G Note).Text = 'Pesan ini tidak meminta password, pembayaran, atau pemasangan aplikasi.'
(G Ok).Add_Click({ $w.Close() })
if ($Tunda) {
    (G Snooze).Visibility = 'Visible'
    (G Snooze).Add_Click({ try { $e = [Threading.EventWaitHandle]::OpenExisting($Tunda, 'Modify, Synchronize'); [void]$e.Set(); $e.Dispose() } catch {}; $w.Close() })
}
$sw = [Diagnostics.Stopwatch]::StartNew()
$tick = {
    $s = [int]$d.countdown - [int]$sw.Elapsed.TotalSeconds
    if ($d.countdown -gt 0) { (G Left).Text = 'Sisa waktu {0}:{1:00}' -f [math]::Floor([math]::Max(0, $s) / 60), ([math]::Max(0, $s) % 60) }
    if ($d.seconds -gt 0 -and $sw.Elapsed.TotalSeconds -ge $d.seconds) { $w.Close() }
}
if ($d.countdown -le 0) { (G Left).Visibility = 'Collapsed' }
& $tick
$t = New-Object Windows.Threading.DispatcherTimer
$t.Interval = [TimeSpan]::FromSeconds(1); $t.Add_Tick($tick); $t.Start()
$w.Add_ContentRendered({
    if ($Ready) { $e = [Threading.EventWaitHandle]::OpenExisting($Ready, 'Modify, Synchronize'); [void]$e.Set(); $e.Dispose() }
})
[void]$w.ShowDialog()
'@

# Tampilkan pesan di layar semua pengguna yang sedang login (juga lewat Remote Desktop).
# Bila jendela resmi tidak bisa dibuka, pakai kotak pesan bawaan Windows.
# Hasil: users = jumlah pengguna aktif, shown = jumlah layar yang berhasil menampilkan pesan.
$script:From = $null       # perintah yang sedang dijalankan: petugas dan identitas pengirim
$script:Windows = @()      # jendela yang sedang terbuka

function Add-ScreenType {
    if ('LogRok.Wts' -as [type]) { return }
    Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;
namespace LogRok {
  public static class Wts {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Info { public int Id; public string Station; public int State; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Startup { public int cb; public string r1, desktop, title; public int x, y, w, h, cx, cy, fill, flags; public short show, r2; public IntPtr r3, i, o, e; }
    [StructLayout(LayoutKind.Sequential)]
    struct ProcInfo { public IntPtr process, thread; public int pid, tid; }
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSEnumerateSessionsW")]
    static extern bool Enumerate(IntPtr server, int reserved, int version, out IntPtr list, out int count);
    [DllImport("wtsapi32.dll")]
    static extern void WTSFreeMemory(IntPtr p);
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSQuerySessionInformationW")]
    static extern bool Query(IntPtr server, int id, int cls, out IntPtr buf, out int bytes);
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "WTSSendMessageW")]
    static extern bool Send(IntPtr server, int id, string title, int titleBytes, string text, int textBytes, int style, int timeout, out int response, bool wait);
    [DllImport("wtsapi32.dll", SetLastError = true)]
    static extern bool WTSQueryUserToken(int id, out IntPtr token);
    [DllImport("userenv.dll", SetLastError = true)]
    static extern bool CreateEnvironmentBlock(out IntPtr env, IntPtr token, bool inherit);
    [DllImport("userenv.dll")]
    static extern bool DestroyEnvironmentBlock(IntPtr env);
    [DllImport("kernel32.dll")]
    static extern bool CloseHandle(IntPtr h);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "CreateProcessAsUserW")]
    static extern bool CreateProcessAsUser(IntPtr token, string app, System.Text.StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit, int flags, IntPtr env, string dir, ref Startup si, out ProcInfo pi);
    static bool HasUser(int id) {
      IntPtr buf; int n;
      if (!Query(IntPtr.Zero, id, 5, out buf, out n)) return false;
      string u = Marshal.PtrToStringUni(buf);
      WTSFreeMemory(buf);
      return !String.IsNullOrEmpty(u);
    }
    // Sesi pengguna yang sedang login aktif
    public static int[] Sessions() {
      IntPtr list; int count; List<int> ids = new List<int>();
      if (!Enumerate(IntPtr.Zero, 0, 1, out list, out count)) throw new Win32Exception();
      try {
        int size = Marshal.SizeOf(typeof(Info));
        for (int i = 0; i < count; i++) {
          Info s = (Info)Marshal.PtrToStructure(new IntPtr(list.ToInt64() + i * (long)size), typeof(Info));
          if (s.State == 0 && HasUser(s.Id)) ids.Add(s.Id);   // 0 = aktif
        }
      } finally { WTSFreeMemory(list); }
      return ids.ToArray();
    }
    // Kotak pesan bawaan Windows. 0x51040 = ikon informasi, selalu di depan
    public static bool Box(int id, string title, string text, int seconds) {
      int resp;
      return Send(IntPtr.Zero, id, title, title.Length * 2, text, text.Length * 2, 0x51040, seconds, out resp, false);
    }
    // Jalankan program di layar pengguna dengan hak pengguna itu (bukan SYSTEM), tanpa jendela konsol
    public static int Run(int id, string exe, string args) {
      IntPtr token, env = IntPtr.Zero;
      if (!WTSQueryUserToken(id, out token)) throw new Win32Exception();
      try {
        if (!CreateEnvironmentBlock(out env, token, false)) throw new Win32Exception();
        Startup si = new Startup(); ProcInfo pi;
        si.cb = Marshal.SizeOf(typeof(Startup)); si.desktop = "winsta0\\default";
        // 0x08000400 = tanpa konsol + environment Unicode; 0x01000000 = lepas dari tugas terjadwal, dicoba lebih dulu
        foreach (int flags in new int[] { 0x09000400, 0x08000400 }) {
          if (CreateProcessAsUser(token, exe, new System.Text.StringBuilder("\"" + exe + "\" " + args), IntPtr.Zero, IntPtr.Zero, false, flags, env, null, ref si, out pi)) {
            CloseHandle(pi.process); CloseHandle(pi.thread);
            return pi.pid;
          }
        }
        throw new Win32Exception();
      } finally { if (env != IntPtr.Zero) DestroyEnvironmentBlock(env); CloseHandle(token); }
    }
  }
}
'@
}

function Close-Message {
    foreach ($p in $script:Windows) { try { if (-not $p.HasExited) { $p.Kill() } } catch {} }
    $script:Windows = @()
}

# Buka jendela di satu sesi. Hasil $true hanya bila jendelanya benar-benar sudah tampil.
function Open-Window([int]$session, [string]$file, [string]$tunda = '') {
    $name = 'Global\LOGROK-' + [guid]::NewGuid().ToString('N')
    $sec = New-Object Security.AccessControl.EventWaitHandleSecurity
    foreach ($a in @('S-1-5-18', 'FullControl'), @('S-1-5-11', 'Modify, Synchronize')) {
        $sec.AddAccessRule((New-Object Security.AccessControl.EventWaitHandleAccessRule((New-Object Security.Principal.SecurityIdentifier $a[0]), $a[1], 'Allow')))
    }
    $new = $false
    $ready = New-Object Threading.EventWaitHandle($false, 'ManualReset', $name, [ref]$new, $sec)
    try {
        $exe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $id = [LogRok.Wts]::Run($session, $exe, "-NoProfile -NonInteractive -STA -ExecutionPolicy Bypass -File `"$(Join-Path $UiDir 'pesan.ps1')`" -Data `"$file`" -Ready $name$(if ($tunda) { " -Tunda $tunda" })")
        $p = [Diagnostics.Process]::GetProcessById($id)
        for ($n = 0; $n -lt 80; $n++) {   # PC lambat: tunggu sampai 40 detik
            if ($ready.WaitOne(500)) { $script:Windows += $p; return $true }
            if ($p.HasExited) { break }
        }
        if (-not $p.HasExited) { $p.Kill() }
    } finally { $ready.Dispose() }
    return $false
}

function Show-Message([string]$title, [string]$text, [int]$seconds = 0, [int]$countdown = 0, [string]$tunda = '') {
    Add-ScreenType
    Close-Message
    $f = $script:From
    $d = [ordered]@{ org = [string]$f.org; unit = [string]$f.unit; contact = [string]$f.contact; officer = [string]$f.officer; logo = [string]$f.logo
        title = $title; text = $text; seconds = $seconds; countdown = $countdown }
    if (-not $d.org) { $d.org = 'RSUD' }
    if (-not $d.unit) { $d.unit = 'Unit IT' }
    $file = Join-Path $UiDir 'pesan.json'
    $ui = $false
    try {
        [void](New-Item -ItemType Directory -Path $UiDir -Force -ErrorAction Stop)
        [IO.File]::WriteAllText((Join-Path $UiDir 'pesan.ps1'), $UiScript, [Text.Encoding]::ASCII)
        [IO.File]::WriteAllText($file, ($d | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
        $ui = $true
    } catch { Write-Log "Jendela pesan tidak bisa disiapkan: $($_.Exception.Message)" }
    $users = @([LogRok.Wts]::Sessions())
    $shown = 0; $wpf = 0
    foreach ($s in $users) {
        $ok = $false
        if ($ui) {
            try { $ok = Open-Window $s $file $tunda } catch { Write-Log "Jendela pesan gagal: $($_.Exception.Message)" }
            if ($ok) { $wpf++ }
            if (-not $ok) { Write-Log 'Jendela pesan tidak tampil, memakai kotak pesan Windows.' }
        }
        if (-not $ok) {
            $by = "Petugas: $($d.officer)"
            if ($d.contact) { $by += "`nHubungi: $($d.contact)" }
            $ok = [LogRok.Wts]::Box($s, "$($d.unit) - $($d.org)", "$title`n`n$text`n`n$by", $seconds)
        }
        if ($ok) { $shown++ }
    }
    return @{ users = $users.Count; shown = $shown; ui = $wpf }
}

function Invoke-Restart {
    # Jeda 15 detik memberi waktu agent melapor mati. Dengan jeda, Windows menutup aplikasi secara paksa.
    & "$env:SystemRoot\System32\shutdown.exe" /r /t 15 /d p:4:1 /c 'LOG-ROK: restart oleh petugas IT.'
    return $LASTEXITCODE -eq 0
}

function Invoke-PowerOff {
    & "$env:SystemRoot\System32\shutdown.exe" /s /t 15 /d p:0:0 /c 'LOG-ROK: dimatikan sesuai jadwal hemat listrik.'
    return $LASTEXITCODE -eq 0
}

function Invoke-Logoff {
    Add-ScreenType
    $n = 0
    foreach ($s in @([LogRok.Wts]::Sessions())) { & "$env:SystemRoot\System32\logoff.exe" $s; if ($LASTEXITCODE -eq 0) { $n++ } }
    return $n
}

# Simpan perintah dari balasan heartbeat, lalu jalankan di tugas terpisah karena heartbeat dibatasi 4 menit.
function Save-Command($command, [string]$mac) {
    try {
        $c = [ordered]@{ id = [int]$command.id; kind = [string]$command.kind; minutes = [int]$command.minutes
            message = [string]$command.message; mac = $mac; officer = [string]$command.officer; org = [string]$command.org
            unit = [string]$command.unit; contact = [string]$command.contact; logo = [string]$command.logo; args = $command.args
            at = (Get-Date).ToUniversalTime().ToString('o') }
        $c | ConvertTo-Json -Depth 4 | Set-Content -Path $CmdFile -Encoding UTF8 -ErrorAction Stop
        # schtasks.exe, karena Start-ScheduledTask tidak ada di Windows 7
        $null = & "$env:SystemRoot\System32\schtasks.exe" /Run /TN $CmdTask 2>&1
        if ($LASTEXITCODE -ne 0) { throw "tugas $CmdTask tidak bisa dimulai (kode $LASTEXITCODE)" }
    } catch {
        Write-Log "Perintah tidak bisa dijalankan: $($_.Exception.Message)"
        Remove-Item $CmdFile -Force -ErrorAction SilentlyContinue
        try { Send-State @{ id = $command.id; mac = $mac } 'gagal' 'agent tidak bisa memulai perintah' | Out-Null } catch {}
    }
}

# ------------------------------------------------------------------ perbaikan cepat
function Get-FreeGB { $c = Get-W Win32_LogicalDisk -Filter "DeviceID='C:'"; if ($c) { return [double]$c.FreeSpace / 1GB } return 0 }

function Remove-Old([string]$path, [int]$days) {
    $limit = (Get-Date).AddDays(-$days)
    Get-ChildItem $path -Force -Recurse -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer -and $_.LastWriteTime -lt $limit } |
        Remove-Item -Force -ErrorAction SilentlyContinue
}

function Repair-Printer {
    Stop-Service Spooler -Force -ErrorAction Stop
    $spool = Join-Path $env:SystemRoot 'System32\spool\PRINTERS'
    $n = @(Get-ChildItem $spool -File -ErrorAction SilentlyContinue).Count
    Get-ChildItem $spool -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    Start-Service Spooler -ErrorAction Stop
    return "Print Spooler dinyalakan ulang, $n file antrean dihapus."
}

function Repair-Network($a) {
    $done = @()
    & "$env:SystemRoot\System32\ipconfig.exe" /flushdns | Out-Null; $done += 'cache DNS dibersihkan'
    $n = Get-NetInfo
    if ($n.Data.dhcp) { & "$env:SystemRoot\System32\ipconfig.exe" /renew | Out-Null; $done += 'IP diminta ulang dari DHCP' }
    if ($a.winsock -eq $true) {
        & "$env:SystemRoot\System32\netsh.exe" winsock reset | Out-Null
        $done += 'Winsock di-reset (berlaku setelah restart)'
    }
    return ($done -join ', ') + '.'
}

function Clear-Disk($a) {
    $before = Get-FreeGB
    Remove-Old (Join-Path $env:SystemRoot 'Temp') 2
    foreach ($u in Get-ChildItem 'C:\Users' -Directory -Force -ErrorAction SilentlyContinue) { Remove-Old (Join-Path $u.FullName 'AppData\Local\Temp') 2 }
    try {
        Stop-Service wuauserv -Force -ErrorAction Stop
        Get-ChildItem (Join-Path $env:SystemRoot 'SoftwareDistribution\Download') -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    } catch {} finally { Start-Service wuauserv -ErrorAction SilentlyContinue }
    $extra = ''
    if ($a.recycle -eq $true) {
        foreach ($d in Get-W Win32_LogicalDisk -Filter 'DriveType=3') {
            Get-ChildItem "$($d.DeviceID)\`$Recycle.Bin\*\*" -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }
        $extra = ', Recycle Bin dikosongkan'
    }
    $after = Get-FreeGB
    return ('Sisa disk C: {0:N1} GB -> {1:N1} GB (kembali {2:N1} GB){3}.' -f $before, $after, [math]::Max(0, $after - $before), $extra)
}

function Start-Update {
    $uso = Join-Path $env:SystemRoot 'System32\UsoClient.exe'
    $out = @()
    if (Test-Path $uso) { Start-Process $uso -ArgumentList 'StartInteractiveScan' -WindowStyle Hidden; $out += 'Windows Update mulai mencari update' }
    else { $out += 'UsoClient tidak ada di PC ini' }
    & "$env:SystemRoot\System32\gpupdate.exe" /target:computer /force /wait:60 | Out-Null
    $out += 'kebijakan diperbarui'
    return ($out -join ', ') + '.'
}

function Rename-Pc($a) {
    $name = ([string]$a.nama).ToUpper()
    if ($name -notmatch '^(?!-)(?![0-9]+$)[A-Z0-9-]{1,15}(?<!-)$') { throw "nama tidak valid: $name" }
    if ($name -eq $env:COMPUTERNAME) { return "Nama sudah $name." }
    Rename-Computer -NewName $name -Force -ErrorAction Stop -WarningAction SilentlyContinue
    return "Nama diganti $($env:COMPUTERNAME) -> $name, berlaku setelah restart."
}

# ------------------------------------------------------------------ ganti IP, dengan kembali otomatis
function Test-Ip([string]$v) { return $v -match '^((25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$' }

function Get-IpSetting([int]$if) {
    $ip = Get-NetIPAddress -InterfaceIndex $if -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -First 1
    return [ordered]@{
        dhcp    = (Get-NetIPInterface -InterfaceIndex $if -AddressFamily IPv4).Dhcp -eq 'Enabled'
        ip      = if ($ip) { $ip.IPAddress } else { '' }
        prefix  = if ($ip) { [int]$ip.PrefixLength } else { 24 }
        gateway = [string](Get-NetRoute -InterfaceIndex $if -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Select-Object -First 1).NextHop
        dns     = @((Get-DnsClientServerAddress -InterfaceIndex $if -AddressFamily IPv4).ServerAddresses)
        dnsAuto = -not (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$((Get-NetAdapter -InterfaceIndex $if).InterfaceGuid)" -Name NameServer -ErrorAction SilentlyContinue).NameServer
    }
}

function Set-IpSetting([int]$if, $s) {
    Remove-NetRoute -InterfaceIndex $if -DestinationPrefix '0.0.0.0/0' -Confirm:$false -ErrorAction SilentlyContinue
    Remove-NetIPAddress -InterfaceIndex $if -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
    if ($s.dhcp) {
        Set-NetIPInterface -InterfaceIndex $if -Dhcp Enabled -ErrorAction Stop
        & "$env:SystemRoot\System32\ipconfig.exe" /renew | Out-Null
    } else {
        Set-NetIPInterface -InterfaceIndex $if -Dhcp Disabled -ErrorAction Stop
        $p = @{ InterfaceIndex = $if; IPAddress = $s.ip; PrefixLength = [int]$s.prefix; ErrorAction = 'Stop' }
        if ($s.gateway) { $p.DefaultGateway = $s.gateway }
        New-NetIPAddress @p | Out-Null
    }
    if ($s.dnsAuto -or -not @($s.dns).Count) { Set-DnsClientServerAddress -InterfaceIndex $if -ResetServerAddresses -ErrorAction SilentlyContinue }
    else { Set-DnsClientServerAddress -InterfaceIndex $if -ServerAddresses @($s.dns) -ErrorAction Stop }
}

function Set-NewIp($cmd) {
    $a = $cmd.args
    $if = (Get-NetInfo).IfIndex
    if (-not $if) { throw 'kartu jaringan utama tidak ditemukan' }
    if ($a.mode -eq 'dhcp') { $new = [ordered]@{ dhcp = $true; dns = @(); dnsAuto = $true } }
    else {
        $dns = @($a.dns | Where-Object { Test-Ip $_ })
        if (-not (Test-Ip $a.ip) -or -not (Test-Ip $a.gateway) -or [int]$a.prefix -lt 8 -or [int]$a.prefix -gt 30 -or -not $dns.Count) { throw 'setelan IP tidak valid' }
        $new = [ordered]@{ dhcp = $false; ip = [string]$a.ip; prefix = [int]$a.prefix; gateway = [string]$a.gateway; dns = $dns; dnsAuto = $false }
    }
    $old = Get-IpSetting $if
    Write-Log "Ganti IP ($($cmd.id)): lama $($old | ConvertTo-Json -Compress)"
    try {
        Set-IpSetting $if $new
        Start-Sleep -Seconds 4
        if (-not $new.dhcp) {
            $st = (Get-NetIPAddress -InterfaceIndex $if -IPAddress $new.ip -ErrorAction SilentlyContinue).AddressState
            if ([string]$st -eq 'Duplicate') { throw "IP $($new.ip) sudah dipakai perangkat lain" }
        }
        # Server harus bisa dihubungi dengan setelan baru dalam 2 menit
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $ok = $false
        while (-not $ok -and $sw.Elapsed.TotalSeconds -lt 120) {
            try { [void](Send-State $cmd 'cek'); $ok = $true } catch { Start-Sleep -Seconds 5 }
        }
        if (-not $ok) { throw 'server LOG-ROK tidak bisa dihubungi dengan setelan baru' }
    } catch {
        $why = $_.Exception.Message
        Write-Log "Ganti IP gagal ($why), setelan lama dikembalikan."
        try { Set-IpSetting $if $old } catch { Write-Log "Mengembalikan setelan lama gagal: $($_.Exception.Message)" }
        throw "$why. Setelan lama dikembalikan"
    }
    $now = (Get-NetInfo).Ip
    return $(if ($new.dhcp) { "Kembali ke DHCP, IP sekarang $now." } else { "IP sekarang $now/$($new.prefix), gateway $($new.gateway)." })
}

function Invoke-ServerCommand {
    if (-not (Test-Path $CmdFile)) { return }
    $cmd = Get-Content $CmdFile -Raw | ConvertFrom-Json
    Remove-Item $CmdFile -Force -ErrorAction SilentlyContinue   # satu perintah hanya dijalankan satu kali
    if (Test-Path $CmdFile) { Write-Log 'command.json tidak bisa dihapus, perintah diabaikan.'; return }
    $age = (Get-Date).ToUniversalTime() - ([datetime]$cmd.at).ToUniversalTime()
    if ($age.TotalMinutes -gt 5 -or $age.TotalMinutes -lt -1) { Write-Log "Perintah $($cmd.id) sudah lama, diabaikan."; return }
    $tasks = 'printer', 'jaringan', 'disk', 'update', 'nama', 'ip'
    if ($cmd.kind -notin (@('pesan', 'umum', 'restart', 'logoff', 'matikan') + $tasks)) { Write-Log "Jenis perintah tidak dikenal: $($cmd.kind)"; return }
    $script:From = $cmd
    $deadline = $null
    try {
        if (-not (Send-State $cmd 'mulai').go) { Write-Log "Perintah $($cmd.id) dibatalkan."; return }

        if ($cmd.kind -in 'pesan', 'umum') {
            $text = [string]$cmd.message
            if ($text.Length -gt 300) { $text = $text.Substring(0, 300) }
            $title = if ($cmd.kind -eq 'umum' -and $cmd.args.judul) { [string]$cmd.args.judul } elseif ($cmd.kind -eq 'umum') { 'Pengumuman' } else { 'Pengingat restart komputer' }
            $m = Show-Message $title $text
            if ($m.shown -gt 0) { Send-State $cmd 'tampil' '' $true | Out-Null; Write-Log "Pesan $($cmd.id) tampil." }
            else { Send-State $cmd 'gagal' $(if ($m.users) { 'pesan gagal tampil' } else { 'tidak ada pengguna yang login' }) | Out-Null }
            return
        }

        if ($cmd.kind -in $tasks) {
            Write-Log "Perintah $($cmd.id): $($cmd.kind)"
            $res = switch ($cmd.kind) {
                'printer' { Repair-Printer }
                'jaringan' { Repair-Network $cmd.args }
                'disk' { Clear-Disk $cmd.args }
                'update' { Start-Update }
                'nama' { Rename-Pc $cmd.args }
                'ip' { Set-NewIp $cmd }
            }
            Write-Log "Perintah $($cmd.id) selesai: $res"
            Send-State $cmd 'selesai' ([string]$res) | Out-Null
            return
        }

        # restart / logoff / matikan: peringatan dengan hitung mundur, izin terakhir dari server
        $min = [int]$cmd.minutes
        if ($min -lt 5 -or $min -gt 15) { throw "hitung mundur tidak wajar: $min menit" }
        $deadline = (Get-Date).AddMinutes($min)
        $act = @{ restart = 'di-restart'; logoff = 'di-logoff'; matikan = 'dimatikan' }[[string]$cmd.kind]
        $stopText = @{ restart = 'Restart dibatalkan'; logoff = 'Logoff dibatalkan'; matikan = 'Komputer tidak jadi dimatikan' }[[string]$cmd.kind]
        $body = if ($cmd.kind -eq 'matikan') {
            "Sesuai jadwal hemat listrik, komputer ini akan dimatikan. Mohon simpan semua dokumen sekarang.`n`nMasih bekerja? Tekan Tunda 1 jam."
        } elseif ($cmd.kind -eq 'logoff') {
            "Pengguna yang sedang login akan dikeluarkan. Mohon simpan semua dokumen dan tutup aplikasi sekarang. Pekerjaan yang belum disimpan akan hilang.`n`nBelum siap? Segera hubungi petugas agar dibatalkan."
        } else {
            "Mohon simpan semua dokumen dan tutup aplikasi sekarang. Pekerjaan yang belum disimpan akan hilang.`n`nBelum siap? Segera hubungi petugas agar restart dibatalkan."
        }
        $snooze = $null
        if ($cmd.kind -eq 'matikan') { $snooze = New-UserEvent }
        $sname = if ($snooze) { $snooze.Name } else { '' }
        $m = Show-Message ('Komputer ini akan {0} pukul {1:HH:mm}' -f $act, $deadline) $body ($min * 60) ($min * 60) $sname
        if ($m.shown -lt $m.users) { Send-State $cmd 'gagal' 'peringatan tidak tampil, dibatalkan' | Out-Null; return }
        # Tanpa jendela resmi, pengguna tidak bisa menekan Tunda: jangan matikan
        if ($snooze -and $m.ui -lt $m.users) { Close-Message; Send-State $cmd 'gagal' 'jendela dengan tombol Tunda tidak bisa ditampilkan, PC tidak dimatikan' | Out-Null; return }
        if (-not (Send-State $cmd 'tampil' '' ($m.users -gt 0)).go) {
            Show-Message $stopText 'Petugas membatalkannya. Anda bisa melanjutkan pekerjaan.' 120 | Out-Null; return
        }
        Write-Log "Perintah $($cmd.id): $($cmd.kind) pukul $($deadline.ToString('HH:mm:ss'))"
        # Pakai penghitung waktu, bukan jam, supaya perubahan jam Windows tidak mempercepatnya.
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $total = $min * 60
        $reminded = $false
        $lastCheck = -99
        while ($sw.Elapsed.TotalSeconds -lt $total) {
            if ($snooze -and $snooze.Handle.WaitOne(1000)) {
                Send-State $cmd 'tunda' | Out-Null
                Write-Log "Perintah $($cmd.id): ditunda pengguna 1 jam."
                Show-Message 'Ditunda 1 jam' 'Komputer tidak dimatikan sekarang. Pengingat muncul lagi sekitar 1 jam lagi.' 30 | Out-Null
                return
            } elseif (-not $snooze) { Start-Sleep -Seconds 1 }
            if ($sw.Elapsed.TotalSeconds - $lastCheck -lt 15) { continue }
            $lastCheck = $sw.Elapsed.TotalSeconds
            $go = $true
            try { $go = (Send-State $cmd 'cek').go } catch {}   # jaringan putus sesaat: izin terakhir tetap wajib
            if (-not $go) {
                Write-Log "Perintah $($cmd.id) dibatalkan."
                Show-Message $stopText 'Petugas membatalkannya. Anda bisa melanjutkan pekerjaan.' 120 | Out-Null
                return
            }
            if (-not $reminded -and ($total - $sw.Elapsed.TotalSeconds) -le 75) {
                $reminded = $true
                $left = [int][math]::Max(1, $total - $sw.Elapsed.TotalSeconds)
                Show-Message ("Komputer akan $act sekitar 1 menit lagi") 'Mohon simpan pekerjaan Anda sekarang.' $left $left $sname | Out-Null
            }
        }
        # Izin terakhir dari server. Tanpa jawaban "go", tidak ada yang dilakukan.
        if (-not (Send-State $cmd 'siap').go) {
            Write-Log "Perintah $($cmd.id): server tidak mengizinkan."
            Show-Message $stopText 'Petugas membatalkannya. Anda bisa melanjutkan pekerjaan.' 120 | Out-Null
            return
        }
        Write-Log "Perintah $($cmd.id): $($cmd.kind) sekarang."
        Close-Message
        switch ($cmd.kind) {
            'restart' { if (-not (Invoke-Restart)) { throw 'shutdown.exe gagal dijalankan' } }
            'matikan' { if (-not (Invoke-PowerOff)) { throw 'shutdown.exe gagal dijalankan' } }
            'logoff' { Write-Log "Logoff $(Invoke-Logoff) sesi." }
        }
    } catch {
        Write-Log "Perintah $($cmd.id) gagal: $($_.Exception.Message)"
        try { Send-State $cmd 'gagal' $_.Exception.Message | Out-Null } catch {}
        if ($deadline) { try { Show-Message 'Dibatalkan' 'Dibatalkan karena gangguan koneksi ke server. Anda bisa melanjutkan pekerjaan.' 120 | Out-Null } catch {} }
    }
}

# Tanda dari jendela pengguna (tombol Tunda) ke agent: event global yang hanya bisa di-"set" oleh pengguna yang login.
function New-UserEvent {
    $name = 'Global\LOGROK-tunda-' + [guid]::NewGuid().ToString('N')
    $sec = New-Object Security.AccessControl.EventWaitHandleSecurity
    foreach ($a in @('S-1-5-18', 'FullControl'), @('S-1-5-11', 'Modify, Synchronize')) {
        $sec.AddAccessRule((New-Object Security.AccessControl.EventWaitHandleAccessRule((New-Object Security.Principal.SecurityIdentifier $a[0]), $a[1], 'Allow')))
    }
    $new = $false
    $h = New-Object Threading.EventWaitHandle($false, 'ManualReset', $name, [ref]$new, $sec)
    return @{ Name = $name; Handle = $h }
}

# ------------------------------------------------------------------ data tambahan (agent 1.5)
# Statistik kartu jaringan: hanya angka penghitung, bukan isi lalu lintas.
function Add-NetStats($net, $bootAt) {
    if (-not $net.IfIndex) { return }
    try {
        $a = Get-NetAdapter -InterfaceIndex $net.IfIndex -ErrorAction Stop
        $st = Get-NetAdapterStatistics -Name $a.Name -ErrorAction Stop
        $s = [ordered]@{
            rx = [long]$st.ReceivedBytes; tx = [long]$st.SentBytes
            pkts_in = [long]($st.ReceivedUnicastPackets + $st.ReceivedMulticastPackets + $st.ReceivedBroadcastPackets)
            err_in = [long]$st.ReceivedPacketErrors; err_out = [long]$st.OutboundPacketErrors; disc_in = [long]$st.ReceivedDiscardedPackets
            link_mbps = [math]::Round([double]$a.ReceiveLinkSpeed / 1000000)
            boot = if ($bootAt) { ConvertTo-Unix $bootAt } else { 0 }
        }
        $net.Data.stats = $s
    } catch { Write-Log "statistik jaringan: $($_.Exception.Message)" }
    if ($net.Data.type -eq 'WiFi') {
        try {
            $w = [ordered]@{}
            foreach ($line in (& "$env:SystemRoot\System32\netsh.exe" wlan show interfaces)) {
                if ($line -match '^\s*SSID\s*:\s*(.+)$') { $w.ssid = $Matches[1].Trim() }
                elseif ($line -match '^\s*[^:]+:\s*(\d{1,3})\s*%\s*$') { $w.signal = [int]$Matches[1] }
            }
            if ($w.Count) { $net.Data.wifi = $w }
        } catch {}
    }
}

# Ping singkat: gateway, server LOG-ROK, dan alamat yang diatur petugas. 2 kali per alamat, batas 1 detik.
function Get-PingResult($net) {
    $out = [ordered]@{}
    $list = @()
    if ($net.Data.gateway) { $list += , @('gateway', [string]$net.Data.gateway) }
    try { $list += , @('server', ([Uri][string]$cfg.server).Host) } catch {}
    foreach ($t in @((Get-AgentConfig).ping)) { if ($t -match '^[A-Za-z0-9][A-Za-z0-9.\-]{0,62}$') { $list += , @([string]$t, [string]$t) } }
    $p = New-Object Net.NetworkInformation.Ping
    foreach ($x in $list | Select-Object -First 7) {
        $ok = @()
        for ($i = 0; $i -lt 2; $i++) {
            try { $r = $p.Send($x[1], 1000); if ($r.Status -eq 'Success') { $ok += $r.RoundtripTime } } catch {}
        }
        $o = [ordered]@{ loss = (2 - $ok.Count) * 50 }
        if ($ok.Count) { $o.ms = [math]::Round(($ok | Measure-Object -Average).Average) }
        $out[$x[0]] = $o
    }
    $p.Dispose()
    return $out
}

# Program yang sedang terhubung ke luar PC: nama program, jumlah koneksi, port tujuan. Tanpa alamat dan isi data.
function Get-Connections {
    try {
        $c = @(Get-NetTCPConnection -State Established -ErrorAction Stop | Where-Object { $_.RemoteAddress -notmatch '^(127\.|::1$|0\.0\.0\.0)' })
    } catch { return @() }
    $names = @{}
    foreach ($p in Get-Process -ErrorAction SilentlyContinue) { $names[[int]$p.Id] = $p.ProcessName }
    return @($c | Group-Object OwningProcess | ForEach-Object {
        $n = $names[[int]$_.Name]; if (-not $n) { $n = "PID $($_.Name)" }
        [pscustomobject]@{ p = $n; n = $_.Count; ports = @($_.Group | ForEach-Object { [int]$_.RemotePort } | Sort-Object -Unique | Select-Object -First 8) }
    } | Group-Object p | ForEach-Object {
        [ordered]@{ p = $_.Name; n = ($_.Group | Measure-Object n -Sum).Sum; ports = @($_.Group | ForEach-Object { $_.ports } | Sort-Object -Unique | Select-Object -First 8) }
    } | Sort-Object { -$_.n } | Select-Object -First 15)
}

function Get-UsbDisks {
    return @(Get-W Win32_DiskDrive -Filter "InterfaceType='USB'" | ForEach-Object {
        [ordered]@{ model = [string]$_.Model; serial = ([string]$_.SerialNumber).Trim(); size_gb = [math]::Round([double]$_.Size / 1GB, 1) } })
}

# Tanda lisensi tidak resmi: jalur aktivasi (saluran & server KMS), sisa aktivator bajakan, dan file hosts yang memblokir aktivasi.
function Get-LicenseSigns($active) {
    $out = [ordered]@{}
    $act = @()
    foreach ($p in $active) {
        $prod = if ($p.ApplicationID -eq '55c92734-d682-4d71-983e-d6ec3f16059f') { 'Windows' } elseif ($p.Name -match 'Office') { 'Office' } else { continue }
        $ch = if ([string]$p.Description -match '(\w+) channel') { $Matches[1] } else { '' }
        $kms = @($p.KeyManagementServiceMachine, $p.DiscoveredKeyManagementServiceMachineName) | Where-Object { $_ } | Select-Object -First 1
        $a = [ordered]@{ prod = $prod; ch = $ch }
        if ($kms) { $a.kms = [string]$kms }
        $act += $a
    }
    foreach ($k in 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SoftwareProtectionPlatform', 'HKLM:\SOFTWARE\Microsoft\OfficeSoftwareProtectionPlatform') {
        $v = (Get-ItemProperty $k -Name KeyManagementServiceName -ErrorAction SilentlyContinue).KeyManagementServiceName
        # Setelan KMS di registry hanya berarti bila produknya memang aktif lewat KMS (bukan sisa setelan lama)
        $kp = @($act | Where-Object { $_.prod -eq $(if ($k -match 'Office') { 'Office' } else { 'Windows' }) -and $_.ch -match 'KMS' -and -not $_.kms })
        foreach ($a in $kp) { $a.kms = [string]$v }
    }
    $out.act = @($act)
    $tr = @()
    $w = $env:SystemRoot
    foreach ($f in "$w\SECOH-QAD.exe", "$w\SECOH-QAD.dll", "$w\System32\SppExtComObjHook.dll", "$w\System32\SppExtComObjPatcher.exe", "$w\KMSAutoS",
                   "$w\AAct_Tools", "$w\AutoKMS", "$env:ProgramData\KMSAutoS", "$env:ProgramData\KMSAuto", "$env:ProgramFiles\KMSpico", "${env:ProgramFiles(x86)}\KMSpico") {
        if ($f -and (Test-Path -LiteralPath $f)) { $tr += Split-Path $f -Leaf }
    }
    Get-ChildItem "$w\System32\Tasks" -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match 'AutoKMS|AutoPico|KMSAuto|KMS_VL|KMSpico|AAct|SECOH|Activation-Renewal|Online_KMS' } |
        ForEach-Object { $tr += "tugas $($_.Name)" }
    Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services' -ErrorAction SilentlyContinue |
        Where-Object { $_.PSChildName -match '^(KMSELDI|Service KMSELDI|KMSpico|KMSAuto|KMSEmulator)' } | ForEach-Object { $tr += "layanan $($_.PSChildName)" }
    $out.traces = @($tr | Select-Object -Unique -First 10)
    $hv = @()
    foreach ($line in (Get-Content "$w\System32\drivers\etc\hosts" -ErrorAction SilentlyContinue)) {
        if ($line -notmatch '^\s*(127\.\d+\.\d+\.\d+|0\.0\.0\.0)\s+(\S+)') { continue }
        $h = $Matches[2].ToLower()
        if ($h -match 'adobe') { $hv += 'Adobe' } elseif ($h -match 'autodesk') { $hv += 'Autodesk' } elseif ($h -match 'corel') { $hv += 'Corel' }
        elseif ($h -match 'wondershare') { $hv += 'Wondershare' } elseif ($h -match 'tonec|internetdownloadmanager') { $hv += 'IDM' }
        elseif ($h -match 'activation|licensing|genuine') { $hv += $h }
    }
    $out.hosts = @($hv | Select-Object -Unique -First 5)
    return $out
}

# Pemakaian CPU rata-rata sejak laporan sebelumnya (bukan angka sesaat) dan program yang paling banyak memakainya.
# Penghitung mentah Windows disimpan di cpu.json; selisihnya dengan laporan berikutnya = rata-rata selama jeda itu.
function Get-CpuLoad {
    $file = Join-Path $Dir 'cpu.json'
    $raw = Get-W Win32_PerfRawData_PerfOS_Processor -Filter "Name='_Total'"
    if (-not $raw) { return $null }
    $cur = [ordered]@{ idle = [double]$raw.PercentProcessorTime; ts = [double]$raw.Timestamp_Sys100NS; procs = [ordered]@{} }
    foreach ($p in Get-Process -ErrorAction SilentlyContinue) {
        $t = $p.TotalProcessorTime
        if ($p.Id -gt 4 -and $t) { $cur.procs["$($p.Id)"] = @($p.ProcessName, [math]::Round($t.TotalSeconds, 2)) }
    }
    $prev = $null
    try { $prev = Get-Content $file -Raw -ErrorAction Stop | ConvertFrom-Json } catch {}
    try { [IO.File]::WriteAllText($file, ($cur | ConvertTo-Json -Depth 4 -Compress)) } catch {}
    if (-not $prev) { return $null }
    $span = $cur.ts - [double]$prev.ts
    $sec = $span / 1e7
    if ($span -le 0 -or $sec -gt 7200) { return $null }   # PC sempat restart / sleep lama: mulai lagi
    $avg = [math]::Max(0, [math]::Min(100, 100 * (1 - ($cur.idle - [double]$prev.idle) / $span)))
    $cores = [Environment]::ProcessorCount
    $use = @{}
    foreach ($k in $cur.procs.Keys) {
        $old = $prev.procs.PSObject.Properties[$k]
        if (-not $old -or $old.Value[0] -ne $cur.procs[$k][0]) { continue }
        $d = $cur.procs[$k][1] - [double]$old.Value[1]
        if ($d -gt 0) { $use[$cur.procs[$k][0]] += $d }
    }
    $top = @($use.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 3 | ForEach-Object {
        $pct = [math]::Round(100 * $_.Value / ($sec * $cores), 1)
        if ($pct -ge 3) { [ordered]@{ n = $_.Key; p = $pct } } })
    return [ordered]@{ avg = [math]::Round($avg); top = $top; sec = [math]::Round($sec) }
}

# Catatan cetak dari log PrintService Windows (event 307 per dokumen, 805 berisi jumlah salinan dan warna).
# Nama dokumen tidak diambil karena sering memuat nama pasien. Log ini mati secara bawaan, jadi dinyalakan sekali.
$PrintState = Join-Path $Dir 'cetak.txt'
function Get-PrintJobs {
    $name = 'Microsoft-Windows-PrintService/Operational'
    $log = Get-WinEvent -ListLog $name -ErrorAction Stop
    if (-not $log.IsEnabled) {
        $log.IsEnabled = $true; $log.SaveChanges()
        Write-Log 'Catatan cetak Windows dinyalakan'
        return $null
    }
    $last = 0
    try { $last = [long](Get-Content $PrintState -TotalCount 1 -ErrorAction Stop) } catch {}
    $ev = @(Get-WinEvent -LogName $name -FilterXPath "*[System[(EventID=307 or EventID=805) and EventRecordID>$last]]" -Oldest -MaxEvents 400 -ErrorAction SilentlyContinue)
    if (-not $ev.Count) { return $null }
    $render = @{}
    $jobs = @()
    foreach ($x in $ev) {
        $p = $x.Properties
        if ($x.Id -eq 805) { $render[[string]$p[0].Value] = @([int]$p[7].Value, [int]$p[3].Value); continue }
        $id = [string]$p[0].Value
        $r = $render[$id]
        $j = [ordered]@{ t = ConvertTo-Unix $x.TimeCreated; u = [string]$p[2].Value; pr = [string]$p[4].Value; pg = [int]$p[7].Value
                         c = if ($r -and $r[0] -gt 1) { $r[0] } else { 1 } }
        if ($r -and $r[1] -eq 2) { $j.col = $true }
        $src = ([string]$p[3].Value).TrimStart('\')
        if ($src -and $src -ne $env:COMPUTERNAME) { $j.pc = $src }   # dicetak lewat printer yang dibagikan PC ini
        $jobs += $j
    }
    return @{ jobs = $jobs; last = $ev[-1].RecordId }
}

# ID remote BeDesk. ID di file konfigurasinya terenkripsi, jadi ditanya lewat "BeDesk.exe --get-id" (paling lama 15 detik).
function Get-BeDeskId {
    $svc = Get-W Win32_Service -Filter "Name='BeDesk'"
    $exe = if ($svc -and $svc.PathName -match '^"?([^"]+?\.exe)') { $Matches[1] } else { "$env:ProgramFiles\BeDesk\BeDesk.exe" }
    if (-not (Test-Path -LiteralPath $exe)) { return $null }
    $out = "$Dir\bedesk.txt"   # bukan TEMP: alamat TEMP pengguna bisa memakai nama pendek yang sudah tidak ada
    try {
        $p = Start-Process -FilePath $exe -ArgumentList '--get-id' -NoNewWindow -PassThru -RedirectStandardOutput $out
        if (-not $p.WaitForExit(15000)) { try { $p.Kill() } catch {}; return $null }
        $id = ((Get-Content -LiteralPath $out -Raw -ErrorAction SilentlyContinue) -replace '\s', '')
        if ($id -match '^\d{6,12}$') { return $id }
        return $null
    } finally { Remove-Item -LiteralPath $out -Force -ErrorAction SilentlyContinue }
}

# Aplikasi terpasang (untuk inventaris dan deteksi aplikasi terlarang): mesin dan per pengguna yang profilnya sedang dimuat.
function Get-Apps {
    $keys = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
    foreach ($u in Get-ChildItem 'Registry::HKEY_USERS' -ErrorAction SilentlyContinue) {
        if ($u.PSChildName -match '^S-1-5-21-[\d-]+$') { $keys += "Registry::HKEY_USERS\$($u.PSChildName)\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" }
    }
    return @(Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and -not $_.SystemComponent -and -not $_.ParentKeyName } |
        Sort-Object DisplayName -Unique | Select-Object -First 400 | ForEach-Object {
            $o = [ordered]@{ n = [string]$_.DisplayName; v = [string]$_.DisplayVersion }
            if ($_.Publisher) { $pub = ([string]$_.Publisher).Trim(); $o.p = $pub.Substring(0, [math]::Min(80, $pub.Length)) }
            $o })
}

# ------------------------------------------------------------------ pengaturan dari server
$CfgFile = Join-Path $Dir 'pengaturan.json'
$LaporDir = Join-Path $env:ProgramData 'LOG-ROK-Lapor'   # pengguna boleh menaruh file di sini, tetapi tidak bisa membacanya
$LaporLink = Join-Path $env:PUBLIC 'Desktop\Lapor ke IT.lnk'

function Get-AgentConfig {
    try { return Get-Content $CfgFile -Raw -ErrorAction Stop | ConvertFrom-Json } catch { return [pscustomobject]@{ ping = @(); usb_block = $false; lapor = $false } }
}

function Set-AgentConfig($c) {
    try { ($c | ConvertTo-Json -Compress) | Set-Content -Path $CfgFile -Encoding UTF8 } catch {}
    # Nama instansi untuk jendela Lapor ke IT (dibaca pengguna, jadi disimpan di Program Files yang tidak bisa mereka ubah)
    try {
        $idf = Join-Path $UiDir 'identitas.json'
        $idj = (@{ org = [string]$c.org; unit = [string]$c.unit } | ConvertTo-Json -Compress)
        if ($c.unit -and (-not (Test-Path $idf) -or [IO.File]::ReadAllText($idf) -ne $idj)) {
            [void](New-Item -ItemType Directory -Path $UiDir -Force); [IO.File]::WriteAllText($idf, $idj, (New-Object Text.UTF8Encoding $false))
        }
    } catch {}
    # Flashdisk: driver penyimpanan USB dimatikan (4) atau normal (3). Keyboard, mouse, printer USB tidak terpengaruh.
    try {
        $k = 'HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR'
        $want = if ($c.usb_block -eq $true) { 4 } else { 3 }
        if ((Test-Path $k) -and [int](Get-ItemProperty $k -Name Start -ErrorAction Stop).Start -ne $want) {
            Set-ItemProperty $k -Name Start -Value $want -Type DWord -ErrorAction Stop
            Write-Log $(if ($want -eq 4) { 'Flashdisk diblokir.' } else { 'Blokir flashdisk dilepas.' })
        }
    } catch { Write-Log "Pengaturan flashdisk gagal: $($_.Exception.Message)" }
    try { Set-ReportIcon ($c.lapor -eq $true) } catch { Write-Log "Ikon Lapor ke IT gagal: $($_.Exception.Message)" }
}

function Set-ReportIcon([bool]$on) {
    if (-not $on) {
        if (Test-Path $LaporLink) { Remove-Item $LaporLink -Force; Write-Log 'Ikon Lapor ke IT dihapus.' }
        return
    }
    if (-not (Test-Path $LaporDir)) {
        [void](New-Item -ItemType Directory -Path $LaporDir -Force)
        # SYSTEM & Administrators penuh; Users hanya boleh menambah file; pembuat file boleh menulis file miliknya sendiri
        & icacls.exe $LaporDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(WD)' '*S-1-3-0:(OI)(IO)(F)' /Q | Out-Null
    }
    [void](New-Item -ItemType Directory -Path $UiDir -Force)
    $f = Join-Path $UiDir 'lapor.ps1'
    $body = $LaporScript.Replace('@@DIR@@', $LaporDir)
    if (-not (Test-Path $f) -or [IO.File]::ReadAllText($f) -ne $body) { [IO.File]::WriteAllText($f, $body, [Text.Encoding]::ASCII) }
    if (-not (Test-Path $LaporLink)) {
        $sh = New-Object -ComObject WScript.Shell
        $l = $sh.CreateShortcut($LaporLink)
        $l.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $l.Arguments = "-NoProfile -NonInteractive -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$f`""
        $l.IconLocation = "$env:SystemRoot\System32\shell32.dll,23"
        $l.Description = 'Laporkan masalah komputer ke petugas IT'
        $l.Save()
        Write-Log 'Ikon Lapor ke IT dibuat.'
    }
}

# Laporan pengguna yang menunggu dikirim. Paling banyak 5 per laporan; sisanya (lebih dari 20) dibuang supaya tidak membanjiri.
function Get-Tickets {
    if (-not (Test-Path $LaporDir)) { return @() }
    $files = @(Get-ChildItem $LaporDir -Filter '*.json' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime)
    $files | Select-Object -Skip 20 | Remove-Item -Force -ErrorAction SilentlyContinue
    $out = @()
    foreach ($f in $files | Select-Object -First 5) {
        try {
            if ($f.Length -gt 8KB) { throw 'terlalu besar' }
            $t = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8) | ConvertFrom-Json
            $owner = try { (Get-Acl $f.FullName).Owner } catch { '' }
            $out += [pscustomobject]@{ file = $f.FullName; data = [ordered]@{ user = $owner; contact = ([string]$t.contact).Substring(0, [math]::Min(80, ([string]$t.contact).Length)); text = ([string]$t.text).Substring(0, [math]::Min(1000, ([string]$t.text).Length)) } }
        } catch { Remove-Item $f.FullName -Force -ErrorAction SilentlyContinue }
    }
    return $out
}

$LaporScript = @'
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
$dir = '@@DIR@@'
$info = @{ org = ''; unit = 'Unit IT' }
try { $i = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'identitas.json'), [Text.Encoding]::UTF8) | ConvertFrom-Json; $info.org = $i.org; $info.unit = $i.unit } catch {}
[xml]$x = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
  Width="480" SizeToContent="Height" ResizeMode="NoResize" WindowStartupLocation="CenterScreen" Background="White" FontFamily="Segoe UI" FontSize="14" Foreground="#1F2937">
  <StackPanel>
    <StackPanel Margin="24,18,24,12"><TextBlock x:Name="Org" FontSize="17" FontWeight="SemiBold" Foreground="#123B6D" TextWrapping="Wrap"/><TextBlock x:Name="Unit" Foreground="#4B5563"/></StackPanel>
    <Border Height="3" Background="#123B6D"/>
    <StackPanel x:Name="Form" Margin="24,16,24,8">
      <TextBlock FontSize="19" FontWeight="SemiBold" Margin="0,0,0,10" Text="Lapor masalah komputer"/>
      <TextBlock Text="Apa masalahnya?" Margin="0,0,0,4"/>
      <TextBox x:Name="Text" Height="96" TextWrapping="Wrap" AcceptsReturn="True" MaxLength="1000" VerticalScrollBarVisibility="Auto" Padding="4"/>
      <TextBlock Text="Nama dan nomor yang bisa dihubungi" Margin="0,12,0,4"/>
      <TextBox x:Name="Contact" MaxLength="80" Padding="4"/>
      <TextBlock x:Name="Err" Foreground="#B42318" Margin="0,8,0,0" TextWrapping="Wrap" Visibility="Collapsed"/>
    </StackPanel>
    <TextBlock x:Name="Done" Margin="24,16,24,16" FontSize="15" TextWrapping="Wrap" Visibility="Collapsed"
      Text="Laporan terkirim. Petugas IT menerimanya dalam sekitar 5 menit, lengkap dengan nama komputer ini."/>
    <Border Background="#F1F4F8" Padding="24,12">
      <DockPanel>
        <Button x:Name="Send" DockPanel.Dock="Right" Content="Kirim" MinWidth="104" Height="34" FontWeight="SemiBold" Background="#123B6D" Foreground="White" BorderThickness="0"/>
        <TextBlock Text="Komputer: $env:COMPUTERNAME" Foreground="#4B5563" VerticalAlignment="Center"/>
      </DockPanel>
    </Border>
  </StackPanel>
</Window>
"@
$w = [Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $x))
function G($n) { $w.FindName($n) }
$w.Title = 'Lapor ke IT'
(G Org).Text = $info.org; (G Unit).Text = $info.unit
if (-not $info.org) { (G Org).Visibility = 'Collapsed' }
(G Send).Add_Click({
    if ((G Done).Visibility -eq 'Visible') { $w.Close(); return }
    $t = (G Text).Text.Trim()
    if ($t.Length -lt 3) { (G Err).Text = 'Tuliskan masalahnya dulu.'; (G Err).Visibility = 'Visible'; return }
    try {
        $d = @{ text = $t; contact = (G Contact).Text.Trim() } | ConvertTo-Json -Compress
        [IO.File]::WriteAllText((Join-Path $dir ([guid]::NewGuid().ToString('N') + '.json')), $d, (New-Object Text.UTF8Encoding $false))
        (G Form).Visibility = 'Collapsed'; (G Done).Visibility = 'Visible'; (G Send).Content = 'Tutup'
    } catch { (G Err).Text = 'Laporan tidak bisa disimpan. Hubungi petugas IT lewat telepon.'; (G Err).Visibility = 'Visible' }
})
[void]$w.ShowDialog()
'@


if ($Mode -eq 'command') { Invoke-ServerCommand; exit 0 }

# ------------------------------------------------------------------ catatan waktu nyala
# PC mencatat sendiri kapan ia nyala, walau server atau jaringan mati. Catatan disusulkan saat terhubung lagi,
# jadi server tidak perlu menebak. Satu baris = satu masa nyala: mulai, terakhir, jam boot (detik UTC), 1 = dimatikan normal.
$Journal = Join-Path $Dir 'nyala.txt'

# Detik sejak 1970 (UTC). Tanpa ToUnixTimeSeconds, yang baru ada di .NET 4.6 (Windows 7 sering masih 4.5).
function ConvertTo-Unix($t) { return [long][math]::Floor(([DateTimeOffset]$t).UtcDateTime.Subtract([datetime]'1970-01-01').TotalSeconds) }
function Get-Unix { ConvertTo-Unix ([DateTimeOffset]::UtcNow) }

# Baca, ubah, simpan dalam satu kunci file, karena heartbeat dan shutdown bisa berjalan bersamaan.
function Edit-Journal([scriptblock]$change) {
    $fs = $null
    for ($n = 0; $n -lt 30 -and -not $fs; $n++) {
        try { $fs = [IO.File]::Open($Journal, 'OpenOrCreate', 'ReadWrite', 'None') } catch { Start-Sleep -Milliseconds 100 }
    }
    if (-not $fs) { Write-Log 'Catatan waktu nyala tidak bisa dibuka.'; return @() }
    try {
        $buf = New-Object byte[] $fs.Length
        [void]$fs.Read($buf, 0, $buf.Length)
        $rows = @([Text.Encoding]::ASCII.GetString($buf) -split "`n" | Where-Object { $_ -match '^\d+ \d+ \d+ [01]$' } | ForEach-Object {
            $v = $_ -split ' '
            [pscustomobject]@{ s = [long]$v[0]; e = [long]$v[1]; b = [long]$v[2]; off = [int]$v[3] }
        })
        $rows = @(& $change $rows | Select-Object -Last 200)
        $text = (@($rows | ForEach-Object { "$($_.s) $($_.e) $($_.b) $($_.off)" }) -join "`n") + "`n"
        $buf = [Text.Encoding]::ASCII.GetBytes($text)
        $fs.Position = 0
        $fs.Write($buf, 0, $buf.Length)
        $fs.SetLength($buf.Length)
        $fs.Flush($true)
        return $rows
    } catch {
        Write-Log "Catatan waktu nyala gagal disimpan: $($_.Exception.Message)"
        return @()
    } finally { $fs.Dispose() }
}

function Add-Journal([long]$boot) {
    $now = Get-Unix
    $every = [int]$cfg.interval
    if ($every -lt 1) { $every = 5 }
    $gap = ($every * 2 + 2) * 60   # lebih lama dari ini tanpa catatan = PC mati atau sleep
    Edit-Journal {
        param($rows)
        # Buang yang lebih dari 14 hari, dan yang "dari masa depan" (jam PC baru dimundurkan)
        $rows = @($rows | Where-Object { $_.e -ge $now - 14 * 86400 -and $_.e -le $now + 60 })
        $last = $null
        if ($rows.Count) { $last = $rows[-1] }
        $same = $last -and [math]::Abs($last.b - $boot) -le 120
        if ($same -and $last.off -and $Mode -ne 'shutdown' -and $now - $last.e -lt 90) { return $rows }   # heartbeat yang tersisa saat shutdown
        if ($same -and -not $last.off -and $now - $last.e -le $gap) { $last.e = [math]::Max($last.e, $now) }
        else {
            $last = [pscustomobject]@{ s = $now; e = $now; b = $boot; off = 0 }
            $rows += $last
        }
        if ($Mode -eq 'shutdown') { $last.off = 1 }
        return $rows
    }
}

# Server sudah menerima catatan sampai detik $until: sisakan sambungannya saja.
function Clear-Journal([long]$until) {
    [void](Edit-Journal {
        param($rows)
        foreach ($r in $rows) {
            if ($r.e -le $until -and ($r.off -or $r -ne $rows[-1])) { continue }
            if ($r.s -lt $until) { $r.s = $until }
            $r
        }
    })
}

# ------------------------------------------------------------------ update agent
$PubFile = Join-Path $Dir 'penerbit.xml'
$UpdFile = Join-Path $Dir 'update.json'    # catatan update yang gagal

# Unduh rilis dari server, lalu periksa tanda tangannya. Hasil: isi file dan versinya. Melempar error bila tidak sah.
function Get-Release {
    $uri = ([string]$cfg.server).TrimEnd('/') + '/api/agent'
    $rel = Invoke-RestMethod -Uri $uri -Headers @{ 'X-Token' = [string]$cfg.token } -TimeoutSec 20 -ErrorAction Stop
    $bytes = [Convert]::FromBase64String([string]$rel.script)
    $sig = [Convert]::FromBase64String([string]$rel.signature)
    $rsa = [Security.Cryptography.RSA]::Create()
    $rsa.FromXmlString([IO.File]::ReadAllText($PubFile))
    $ok = $rsa.VerifyData($bytes, $sig, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    if ($ok -ne $true) { throw 'tanda tangan tidak sah' }
    $m = [regex]::Match([Text.Encoding]::ASCII.GetString($bytes), "(?m)^\`$AgentVersion = '(\d+\.\d+(?:\.\d+)?)'")
    if (-not $m.Success) { throw 'versi tidak terbaca' }
    return @{ bytes = $bytes; version = $m.Groups[1].Value }
}

function Get-UpdateError {
    try { $u = Get-Content $UpdFile -Raw -ErrorAction Stop | ConvertFrom-Json } catch { return $null }
    if (-not $u.version -or [version]$u.version -le [version]$AgentVersion) { Remove-Item $UpdFile -Force; return $null }
    return $u
}

function Update-Agent([string]$offer) {
    $self = Join-Path $Dir 'logrok-agent.ps1'
    $new = Join-Path $Dir 'logrok-agent.baru.ps1'
    if (-not (Test-Path $PubFile) -or -not (Test-Path $self)) { return }
    $u = Get-UpdateError
    if ($u -and $u.version -eq $offer -and ([long]$u.at + 6 * 3600) -gt (Get-Unix) -and [long]$u.at -le (Get-Unix)) { return }   # coba lagi tiap 6 jam
    try {
        $rel = Get-Release
        # Versi harus naik, supaya rilis lama yang sah tidak bisa dipakai untuk menurunkan versi
        if ($rel.version -ne $offer -or [version]$rel.version -le [version]$AgentVersion) { throw "versi $($rel.version) tidak sesuai" }
        [IO.File]::WriteAllBytes($new, $rel.bytes)
        $bad = $null
        [void][Management.Automation.Language.Parser]::ParseFile($new, [ref]$null, [ref]$bad)
        if ($bad) { throw 'skrip rusak' }
        # Coba dulu: versi baru harus bisa melapor dan mengambil update berikutnya
        $exe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $p = Start-Process $exe -ArgumentList "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$new`" -Mode verify" -WindowStyle Hidden -PassThru -ErrorAction Stop
        $null = $p.Handle
        if (-not $p.WaitForExit(90000)) { $p.Kill(); throw 'versi baru tidak selesai dicoba dalam 90 detik' }
        if ($p.ExitCode -ne 0) { throw "versi baru gagal dicoba (kode $($p.ExitCode))" }
        [IO.File]::Replace($new, $self, (Join-Path $Dir 'logrok-agent.lama.ps1'))
        Remove-Item $UpdFile -Force
        Write-Log "Agent diperbarui: $AgentVersion -> $($rel.version)"
    } catch {
        $msg = $_.Exception.Message
        Write-Log "Update ke $offer gagal: $msg"
        @{ version = $offer; error = $msg; at = Get-Unix } | ConvertTo-Json | Set-Content -Path $UpdFile -Encoding UTF8
        Remove-Item $new -Force
    }
}

# ------------------------------------------------------------------ main
# Jitter: sebar waktu kirim supaya 1000 PC tidak melapor di detik yang sama.
switch ($Mode) {
    'heartbeat' { Start-Sleep -Seconds (Get-Random -Minimum 0 -Maximum 60) }
    'startup'   { Start-Sleep -Seconds (Get-Random -Minimum 5 -Maximum 45) }
}
$os = Get-W Win32_OperatingSystem
$bootAt = ConvertTo-Date $os.LastBootUpTime
$rows = @()
if ($bootAt) { try { $rows = @(Add-Journal (ConvertTo-Unix $bootAt)) } catch { Write-Log "jurnal: $($_.Exception.Message)" } }
$net = Get-NetInfo
$id = Get-Identity $net
if (-not $id.mac) { Write-Log 'Tidak ada kartu jaringan / MAC.'; exit 1 }
$cs = Get-W Win32_ComputerSystem

$evName = switch ($Mode) { 'test' { 'startup' } 'verify' { 'heartbeat' } default { $Mode } }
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
if ($Mode -eq 'verify') { $body.verify = $true }
$upd = Get-UpdateError
if ($upd) { $body.update_error = "$($upd.version): $($upd.error)" }

# Satu pengumpul data yang gagal (mis. fitur yang tidak ada di Windows lama) tidak boleh menggagalkan laporan
function Try-Get([string]$what, [scriptblock]$sb) {
    try { return & $sb } catch { Write-Log "${what}: $($_.Exception.Message)" }   # gagal: tanpa keluaran, jadi @() tetap kosong
}
$tickets = @()
$prints = $null
if ($Mode -ne 'shutdown') {
    $body.health = Try-Get 'kondisi' { Get-Health $os }
    if (($Mode -in 'heartbeat', 'test') -and $body.health) {
        $cpu = Try-Get 'cpu' { Get-CpuLoad }
        if ($cpu) { $body.health.cpu_pct = $cpu.avg; $body.health.cpu_sec = $cpu.sec; $body.health.cpu_top = @($cpu.top) }
    }
    $body.net = $net.Data
    $stamp = Join-Path $Dir 'inventory.stamp'
    $newPrinter = $Mode -ne 'verify' -and (Try-Get 'printer' { Update-Printer $cs.UserName })
    $invDue = $Mode -ne 'verify' -and ($newPrinter -or ($Mode -in 'startup', 'test') -or -not (Test-Path $stamp) -or ((Get-Item $stamp).LastWriteTime -lt (Get-Date).AddHours(-24)))
    if ($invDue) { $body.inventory = Try-Get 'inventaris' { Get-Inventory $os } }
    if ($Mode -ne 'verify') {
        Try-Get 'statistik jaringan' { Add-NetStats $net $bootAt } | Out-Null
        $body.usb = @(Try-Get 'flashdisk' { Get-UsbDisks })
        if ($Mode -in 'heartbeat', 'test') {
            $body.ping = Try-Get 'ping' { Get-PingResult $net }
            $body.conn = @(Try-Get 'koneksi' { Get-Connections })
            $prints = Try-Get 'cetak' { Get-PrintJobs }
            if ($prints) { $body.prints = @($prints.jobs) }
            $tickets = @(Try-Get 'lapor' { Get-Tickets })
            if ($tickets.Count) { $body.tickets = @($tickets | ForEach-Object { $_.data }) }
        }
    }
}

if ($Mode -eq 'test') {
    Write-Host '--- Data yang dikirim ---'
    Write-Host ($body | ConvertTo-Json -Depth 6)
}

$tries = switch ($Mode) { 'startup' { 8 } 'shutdown' { 1 } 'verify' { 1 } default { 2 } }
for ($i = 1; $i -le $tries; $i++) {
    try {
        if ($rows.Count) {
            # Waktu dikirim sebagai "berapa detik yang lalu", supaya jam PC yang meleset tidak berpengaruh
            $now = Get-Unix
            $body.log = @($rows | ForEach-Object { "$([math]::Max(0, $now - $_.s)) $([math]::Max(0, $now - $_.e)) $($_.b) $($_.off)" }) -join ';'
        }
        $res = Send-Report $body $(if ($Mode -eq 'shutdown') { 5 } else { 20 })
        if ($body.Contains('inventory')) { Set-Content -Path (Join-Path $Dir 'inventory.stamp') -Value (Get-Date -Format o) }
        elseif ($res.need_inventory) { Remove-Item (Join-Path $Dir 'inventory.stamp') -ErrorAction SilentlyContinue }
        if ($rows.Count -and $res.log) { Clear-Journal $rows[-1].e }
        if ($tickets) { $tickets | ForEach-Object { Remove-Item $_.file -Force -ErrorAction SilentlyContinue } }
        if ($prints) { Set-Content -Path $PrintState -Value $prints.last }
        if ($res.cfg -and $Mode -in 'heartbeat', 'startup', 'test') { Set-AgentConfig $res.cfg }
        if ($Mode -eq 'heartbeat' -and $res.command) { Save-Command $res.command $id.mac }
        elseif ($Mode -eq 'heartbeat' -and $res.agent) { Update-Agent ([string]$res.agent) }
        if ($Mode -eq 'verify' -and (Get-Release).version -ne $AgentVersion) { throw 'rilis di server berbeda' }
        if ($Mode -in 'startup', 'test') { Write-Log "OK terkirim ke $($cfg.server) sebagai $($id.mac) ($($net.Ip))" }
        exit 0
    } catch {
        Write-Log "Gagal kirim (percobaan $i/$tries): $($_.Exception.Message)"
        if ($i -lt $tries) { Start-Sleep -Seconds 15 }   # saat boot, jaringan kadang belum siap
    }
}
exit 2
