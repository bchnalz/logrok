<#
  Bungkus server LOG-ROK di Windows untuk dipindah ke Linux (CentOS 9).
  Jalankan sebagai Administrator dari folder LOG-ROK:

    powershell -ExecutionPolicy Bypass -File deploy\export-server.ps1          latihan, server Windows tetap jalan
    powershell -ExecutionPolicy Bypass -File deploy\export-server.ps1 -Final   pindah sungguhan, server Windows dihentikan

  Hasil: logrok-migrasi.tar.gz (program + config.env + salinan database). Berisi token & password: jangan dibagikan.
#>
param([switch]$Final, [string]$Out = '')
$ErrorActionPreference = 'Stop'
$App = Split-Path -Parent $PSScriptRoot
if (-not $Out) { $Out = Join-Path $App 'logrok-migrasi.tar.gz' }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'Jalankan sebagai Administrator.' -ForegroundColor Red; exit 1 }
$cfg = Join-Path $App 'config.env'
if (-not (Test-Path $cfg)) { Write-Host "config.env tidak ada di $App" -ForegroundColor Red; exit 1 }

$task = Get-ScheduledTask -TaskName 'LOG-ROK Server' -ErrorAction SilentlyContinue
$py = if ($task) { $task.Actions[0].Execute.Trim('"') } else { (Get-Command python.exe).Source }
$line = Get-Content $cfg | Where-Object { $_ -match '^LOGROK_DB=' } | Select-Object -Last 1
$db = if ($line) { ($line -replace '^LOGROK_DB=', '').Trim().Trim('"').Trim("'") } else { Join-Path $App 'logrok.db' }
if (-not [IO.Path]::IsPathRooted($db)) { $db = Join-Path $App $db }
if (-not (Test-Path $db)) { Write-Host "Database tidak ditemukan: $db" -ForegroundColor Red; exit 1 }

$stage = Join-Path $env:TEMP ('logrok-export-' + [guid]::NewGuid().ToString('N'))
$root = Join-Path $stage 'LOG-ROK'
$stopped = $false
$done = $false
try {
    New-Item -ItemType Directory -Path $stage | Out-Null
    & icacls.exe $stage /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /Q | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $root 'migrasi') -Force | Out-Null
    foreach ($d in 'logrok', 'tests', 'tools', 'deploy') { Copy-Item (Join-Path $App $d) $root -Recurse }
    foreach ($f in 'run_local.py', 'backup.py', 'config.env.example', 'README.md') { Copy-Item (Join-Path $App $f) $root }
    if (Test-Path (Join-Path $App 'rilis')) { Copy-Item (Join-Path $App 'rilis') $root -Recurse }   # rilis agent yang sudah ditandatangani
    Get-ChildItem $root -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
    Copy-Item $cfg (Join-Path $root 'migrasi\config.env')

    if ($Final -and $task) {
        Disable-ScheduledTask -TaskName 'LOG-ROK Server' | Out-Null
        $stopped = $true
        Stop-ScheduledTask -TaskName 'LOG-ROK Server'
        Start-Sleep -Seconds 3
        Write-Host 'Server Windows dihentikan dan tidak akan jalan lagi saat restart.'
    }
    # Salinan konsisten lewat fitur backup SQLite (termasuk data yang masih di file WAL)
    $code = 'import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.execute(''PRAGMA journal_mode=DELETE''); print(''Database:'', b.execute(''SELECT COUNT(*) FROM computers'').fetchone()[0], ''PC''); b.close(); a.close()'
    & $py -c $code $db (Join-Path $root 'migrasi\logrok.db')
    if ($LASTEXITCODE -ne 0) { throw 'Salin database gagal.' }

    if (Test-Path $Out) { Remove-Item $Out -Force }
    & "$env:SystemRoot\System32\tar.exe" -czf $Out -C $stage 'LOG-ROK'
    if ($LASTEXITCODE -ne 0) { throw 'Membuat arsip gagal.' }
    & icacls.exe $Out /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' /Q | Out-Null
    $done = $true
    Write-Host "SELESAI: $Out" -ForegroundColor Green
    Write-Host 'Arsip berisi token dan password. Kirim lewat scp, lalu hapus setelah migrasi beres.'
} finally {
    if ($stopped -and -not $done) {
        Enable-ScheduledTask -TaskName 'LOG-ROK Server' | Out-Null
        Start-ScheduledTask -TaskName 'LOG-ROK Server'
        Write-Host 'Ekspor gagal, server Windows dinyalakan lagi.' -ForegroundColor Yellow
    }
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
}
