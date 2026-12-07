#!/usr/bin/env python3
"""Backup harian + pembersihan log lama database SQLite LOG-ROK (aman walau server sedang jalan). Menyimpan N backup terakhir."""
import glob
import os
import sqlite3
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_local import load_env  # noqa: E402

load_env(os.path.join(HERE, "config.env"))
src = os.environ.get("LOGROK_DB", os.path.join(HERE, "logrok.db"))
dst_dir = os.environ.get("LOGROK_BACKUP_DIR", os.path.join(HERE, "backup"))
keep = int(os.environ.get("LOGROK_BACKUP_KEEP", "30"))

if not os.path.exists(src):
    sys.exit(f"Database tidak ditemukan: {src}")
os.makedirs(dst_dir, exist_ok=True)
dst = os.path.join(dst_dir, f"logrok-{datetime.now():%Y%m%d-%H%M}.db")
with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
    a.backup(b)
files = sorted(glob.glob(os.path.join(dst_dir, "logrok-*.db")))
for old in files[:-keep]:
    os.remove(old)
print(f"Backup OK: {dst}  ({len(files[-keep:])} backup disimpan)")

# Bersihkan log lama (default: kejadian > 365 hari, riwayat nyala/mati > 730 hari)
from logrok.app import cleanup  # noqa: E402
n_ev, n_sess, n_ip = cleanup()
print(f"Pembersihan: {n_ev} kejadian, {n_sess} sesi, {n_ip} riwayat IP lama dihapus")
