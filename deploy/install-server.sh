#!/usr/bin/env bash
# Pasang / perbarui server LOG-ROK di CentOS Stream 9 (juga RHEL, Rocky, AlmaLinux 9).
#
#   sudo bash deploy/install-server.sh                  pasang baru, atau perbarui program
#   sudo bash deploy/install-server.sh --replace-data   ganti config + database dengan isi folder migrasi/
#
# Bila ada folder migrasi/ (dibuat export-server.ps1 di Windows), config.env dan logrok.db diambil dari sana.
# Program: /opt/logrok   Database: /var/lib/logrok   Backup: /var/backups/logrok
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP=/opt/logrok
DATA=/var/lib/logrok
BACKUP=/var/backups/logrok
CFG="$APP/config.env"
DB="$DATA/logrok.db"
MIG="$SRC/migrasi"
REPLACE=0

die() { echo "GAGAL: $*" >&2; exit 1; }
case "${1:-}" in
  '') ;;
  --replace-data) REPLACE=1 ;;
  *) die "pilihan tidak dikenal: $1" ;;
esac
[ "$(id -u)" -eq 0 ] || die "jalankan dengan sudo / sebagai root"
[ "$SRC" != "$APP" ] || die "jalankan dari folder hasil extract, bukan dari $APP"
if [ "$REPLACE" = 1 ]; then
  [ -f "$MIG/config.env" ] && [ -f "$MIG/logrok.db" ] || die "folder $MIG tidak lengkap"
fi

echo "[1/7] Cek Python"
command -v python3 >/dev/null || dnf install -y python3
PY="$(command -v python3)"
"$PY" -c 'import sys, sqlite3; sys.exit(sys.version_info < (3, 9))' || die "butuh Python 3.9 atau lebih baru"
"$PY" --version

echo "[2/7] Uji program di server ini (sebelum mengubah apa pun)"
(cd "$SRC" && env -u DATABASE_URL -u POSTGRES_URL -u LOGROK_ADMIN_PASS "$PY" -B -m unittest discover tests) || die "uji otomatis tidak lolos, pemasangan dibatalkan"
if [ -f "$MIG/logrok.db" ]; then
  "$PY" - "$MIG/logrok.db" <<'PYEOF' || die "database di folder migrasi rusak"
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
ok = c.execute("PRAGMA integrity_check").fetchone()[0]
print("Database migrasi:", ok, "-", c.execute("SELECT COUNT(*) FROM computers").fetchone()[0], "PC")
sys.exit(ok != "ok")
PYEOF
fi

echo "[3/7] Akun dan folder"
id logrok >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DATA" --no-create-home --shell /sbin/nologin logrok
systemctl stop logrok.service 2>/dev/null || true
install -d -o root -g root -m 755 "$APP"
install -d -o logrok -g logrok -m 750 "$DATA" "$BACKUP"

echo "[4/7] Salin program, config, dan database"
rm -rf "$APP/logrok"
cp -r "$SRC/logrok" "$APP/"
rm -rf "$APP/logrok/__pycache__"
cp "$SRC/run_local.py" "$SRC/backup.py" "$SRC/config.env.example" "$APP/"
chown -R root:root "$APP/logrok" "$APP/run_local.py" "$APP/backup.py" "$APP/config.env.example"
chmod -R u=rwX,go=rX "$APP/logrok" "$APP/run_local.py" "$APP/backup.py" "$APP/config.env.example"

# Rilis agent yang sudah ditandatangani. Tanpa file ini server tetap jalan, hanya update agent yang tidak ditawarkan.
if [ -f "$SRC/rilis/agent.json" ]; then
  install -d -o root -g root -m 755 "$APP/rilis"
  install -o root -g root -m 644 "$SRC/rilis/agent.json" "$APP/rilis/agent.json"
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
if [ "$REPLACE" = 1 ]; then
  # Data lama tidak dihapus, hanya dipindah ke folder backup
  if [ -f "$CFG" ]; then install -o root -g root -m 600 "$CFG" "$BACKUP/sebelum-ganti-$STAMP.env"; rm -f "$CFG"; fi
  for x in "" -wal -shm; do
    if [ -f "$DB$x" ]; then mv "$DB$x" "$BACKUP/sebelum-ganti-$STAMP.db$x"; fi
  done
fi
if [ ! -f "$CFG" ]; then
  if [ -f "$MIG/config.env" ]; then
    install -o root -g logrok -m 640 "$MIG/config.env" "$CFG"
    echo "config.env diambil dari server lama (token dan password tetap sama)."
  else
    PASS=""
    while [ -z "$PASS" ]; do read -rsp "Buat password dashboard (login: admin): " PASS; echo; done
    install -o root -g logrok -m 640 /dev/null "$CFG"
    LOGROK_NEW_PASS="$PASS" "$PY" - "$SRC/config.env.example" "$CFG" <<'PYEOF'
import os, secrets, sys
out = []
for line in open(sys.argv[1], encoding="utf-8-sig"):
    if line.startswith("LOGROK_TOKEN="):
        line = f"LOGROK_TOKEN={secrets.token_hex(24)}\n"
    elif line.startswith("LOGROK_ADMIN_PASS="):
        line = f"LOGROK_ADMIN_PASS={os.environ['LOGROK_NEW_PASS']}\n"
    out.append(line)
open(sys.argv[2], "w", encoding="utf-8").writelines(out)
PYEOF
    echo "config.env baru dibuat."
  fi
fi
if [ -f "$DB" ]; then
  echo "Database yang sudah ada tetap dipakai."
elif [ -f "$MIG/logrok.db" ]; then
  install -o logrok -g logrok -m 640 "$MIG/logrok.db" "$DB"
  echo "Database dari server lama dipasang."
fi
PORT="$(sed -n 's/^LOGROK_PORT=\([0-9]\{1,5\}\).*/\1/p' "$CFG" | tail -n 1)"
PORT="${PORT:-8080}"

echo "[5/7] Service systemd"
# Lokasi data diatur di sini dan mengalahkan LOGROK_DB / LOGROK_BACKUP_DIR (mis. path Windows) di config.env
COMMON="User=logrok
Group=logrok
WorkingDirectory=$APP
Environment=LOGROK_DB=$DB
Environment=LOGROK_BACKUP_DIR=$BACKUP
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1
UMask=0027
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ReadWritePaths=$DATA $BACKUP"
cat > /etc/systemd/system/logrok.service <<UNIT
[Unit]
Description=LOG-ROK server dan dashboard
After=network-online.target
Wants=network-online.target

[Service]
$COMMON
ExecStart=$PY $APP/run_local.py $PORT
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/logrok-backup.service <<UNIT
[Unit]
Description=LOG-ROK backup database harian

[Service]
Type=oneshot
$COMMON
ExecStart=$PY $APP/backup.py
UNIT
cat > /etc/systemd/system/logrok-backup.timer <<UNIT
[Unit]
Description=Jadwal backup LOG-ROK jam 01:00

[Timer]
OnCalendar=*-*-* 01:00:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT
if command -v restorecon >/dev/null; then restorecon -R "$APP" "$DATA" "$BACKUP" /etc/systemd/system/logrok* || true; fi
systemctl daemon-reload
systemctl enable logrok.service logrok-backup.timer
systemctl restart logrok.service logrok-backup.timer

echo "[6/7] Firewall"
if systemctl is-active --quiet firewalld; then
  firewall-cmd --quiet --permanent --add-port="$PORT/tcp"
  firewall-cmd --quiet --add-port="$PORT/tcp"
  echo "firewalld: port TCP $PORT dibuka di zona default ($(firewall-cmd --get-default-zone))."
else
  echo "firewalld tidak aktif, tidak ada yang diubah."
fi

echo "[7/7] Uji server dan backup"
OK=0
for _ in $(seq 1 15); do
  if "$PY" -c 'import json, sys, urllib.request as u; sys.exit(json.load(u.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/ping", timeout=3)).get("app") != "LOG-ROK")' "$PORT" 2>/dev/null; then OK=1; break; fi
  sleep 1
done
if [ "$OK" != 1 ] || ! systemctl is-active --quiet logrok.service; then
  journalctl -u logrok.service -n 30 --no-pager || true
  die "server belum menjawab, lihat log di atas"
fi
systemctl start logrok-backup.service || { journalctl -u logrok-backup.service -n 20 --no-pager; die "server jalan, tetapi backup gagal"; }

echo
echo "LOG-ROK BERJALAN. Backup juga sudah diuji."
echo "  Dashboard : http://<IP-server>:$PORT/   (IP server ini: $(hostname -I 2>/dev/null || echo '?'))"
echo "  Login     : admin"
echo "  Token     : sudo grep LOGROK_TOKEN $CFG"
echo "  Log       : sudo journalctl -u logrok -f"
if [ -d "$MIG" ]; then echo "  Setelah semuanya beres, hapus $MIG dan arsip .tar.gz karena berisi token dan password."; fi
