# Hapus LOG-ROK Agent dari PC ini. Jalankan sebagai Administrator.
foreach ($n in 'LOG-ROK Startup', 'LOG-ROK Heartbeat', 'LOG-ROK Shutdown', 'LOG-ROK Perintah') {
    Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
}
Remove-Item 'C:\ProgramData\LOG-ROK' -Recurse -Force -ErrorAction SilentlyContinue
Write-Host 'LOG-ROK Agent sudah dihapus. (Data PC ini di server tetap tersimpan.)'
