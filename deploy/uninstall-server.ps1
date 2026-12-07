# Hentikan & lepas server LOG-ROK dari Windows. Database & backup TIDAK dihapus.
foreach ($n in 'LOG-ROK Server', 'LOG-ROK Backup') {
    Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
}
Get-NetFirewallRule -DisplayName 'LOG-ROK Server' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Write-Host 'Server LOG-ROK dihentikan. File database (logrok.db) dan folder backup tetap ada.'
