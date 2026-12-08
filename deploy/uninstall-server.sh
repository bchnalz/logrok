#!/usr/bin/env bash
# Hentikan & lepas server LOG-ROK dari Linux. Config, database, dan backup TIDAK dihapus.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo." >&2; exit 1; }
PORT="$(sed -n 's/^LOGROK_PORT=\([0-9]\{1,5\}\).*/\1/p' /opt/logrok/config.env 2>/dev/null | tail -n 1)"
systemctl disable --now logrok.service logrok-backup.timer || true
rm -f /etc/systemd/system/logrok.service /etc/systemd/system/logrok-backup.service /etc/systemd/system/logrok-backup.timer
systemctl daemon-reload
if systemctl is-active --quiet firewalld; then
  firewall-cmd --quiet --permanent --remove-port="${PORT:-8080}/tcp" || true
  firewall-cmd --quiet --remove-port="${PORT:-8080}/tcp" || true
fi
echo "Server LOG-ROK dilepas. Tetap ada: /opt/logrok, /var/lib/logrok, /var/backups/logrok"
