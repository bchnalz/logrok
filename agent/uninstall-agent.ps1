# Hapus LOG-ROK Agent dari PC ini. Jalankan sebagai Administrator.
foreach ($n in 'LOG-ROK Startup', 'LOG-ROK Heartbeat', 'LOG-ROK Shutdown', 'LOG-ROK Perintah') {
    # schtasks.exe, karena Unregister-ScheduledTask tidak ada di Windows 7
    & "$env:SystemRoot\System32\schtasks.exe" /Delete /TN $n /F 2>$null | Out-Null
}
Remove-Item (Join-Path $env:ProgramFiles 'LOG-ROK') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item 'C:\ProgramData\LOG-ROK' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item 'C:\ProgramData\LOG-ROK-Lapor' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:PUBLIC 'Desktop\Lapor ke IT.lnk') -Force -ErrorAction SilentlyContinue
# Blokir flashdisk dari LOG-ROK dilepas
$k = 'HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR'
if ((Test-Path $k) -and (Get-ItemProperty $k -Name Start -ErrorAction SilentlyContinue).Start -eq 4) { Set-ItemProperty $k -Name Start -Value 3 -Type DWord }
Write-Host 'LOG-ROK Agent sudah dihapus. (Data PC ini di server tetap tersimpan.)'
