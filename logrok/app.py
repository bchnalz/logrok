#!/usr/bin/env python3
"""
LOG-ROK (LOG Rekam Operasional Komputer) - server + dashboard web.

Aplikasi WSGI murni, tanpa library tambahan (Python 3.9+). Dijalankan lewat run_local.py
di PC yang selalu nyala. Database default SQLite (satu file); Postgres opsional via DATABASE_URL.

Pengaturan lewat environment variable (semua opsional kecuali TOKEN):
  LOGROK_TOKEN=...            kunci rahasia, HARUS sama dengan yang dipasang di agent
  LOGROK_ADMIN_PASS=...       password dashboard (user: admin). Kosong = tanpa password
  DATABASE_URL=postgres://... kalau diisi -> pakai Postgres (Neon). Kosong -> SQLite lokal
  LOGROK_DB=logrok.db         lokasi file SQLite (bila DATABASE_URL kosong)
  LOGROK_OFFLINE_MIN=12       menit tanpa kabar -> PC dianggap mati (≥ 2x interval heartbeat agent + 2)
  LOGROK_TZ_OFFSET=7          zona waktu tampilan (WIB=7, WITA=8, WIT=9)
  LOGROK_WATT=150             perkiraan daya rata-rata 1 PC + monitor (watt)
  LOGROK_TARIF=1444.70        tarif listrik Rp/kWh
"""
import base64
import csv
import hmac
import html
import io
import json
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote

APP = "LOG-ROK"
APP_LONG = "LOG Rekam Operasional Komputer"
VERSION = "1.2"
TOKEN = os.environ.get("LOGROK_TOKEN", "ganti-token-ini")
ADMIN_PASS = os.environ.get("LOGROK_ADMIN_PASS", "")
PG_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
DB_PATH = os.environ.get("LOGROK_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logrok.db"))
OFFLINE_MIN = int(os.environ.get("LOGROK_OFFLINE_MIN", "12"))
TZ = timezone(timedelta(hours=float(os.environ.get("LOGROK_TZ_OFFSET", "7"))))
WATT = float(os.environ.get("LOGROK_WATT", "150"))
TARIF = float(os.environ.get("LOGROK_TARIF", "1444.70"))
LONG_HOURS = 24          # batas "nyala terus"
UPDATE_MAX_DAYS = 30     # Windows Update lebih lama dari ini = masalah
DISK_MIN_PCT = 10        # sisa disk C: di bawah ini = masalah
CMD_AGENT = (1, 1)       # versi agent minimal yang mengerti perintah
CMD_WAIT_MIN = 15        # perintah yang tidak diambil agent selama ini = kedaluwarsa
CMD_DELAYS = (5, 10, 15)  # pilihan hitung mundur restart (menit); agent juga menolak nilai di luar 5-15
CSRF = secrets.token_urlsafe(24)   # kunci formulir perintah; baru setiap server dinyalakan

_lock = threading.RLock()   # SQLite: satu penulis pada satu waktu
_ready = False


# =============================================================== database
def _dict_row(cur, row):
    return {d[0]: row[i] for i, d in enumerate(cur.description)}


class db:
    """Koneksi tipis yang sama untuk SQLite & Postgres. SQL ditulis dengan placeholder '?'."""

    def __init__(self):
        self.pg = bool(PG_URL)
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            self.raw = psycopg.connect(PG_URL, row_factory=dict_row, connect_timeout=10)
        else:
            self.raw = sqlite3.connect(DB_PATH, timeout=30)
            self.raw.row_factory = _dict_row
            self.raw.execute("PRAGMA synchronous=NORMAL")
            self.raw.execute("PRAGMA busy_timeout=30000")

    def execute(self, sql, args=()):
        if self.pg:
            sql = sql.replace("?", "%s")
        cur = self.raw.cursor()
        cur.execute(sql, args)
        return cur

    def __enter__(self):
        if not self.pg:
            _lock.acquire()
        return self

    def __exit__(self, et, ev, tb):
        try:
            if et is None:
                self.raw.commit()
            else:
                self.raw.rollback()
        finally:
            self.raw.close()
            if not self.pg:
                _lock.release()


SCHEMA = """
CREATE TABLE IF NOT EXISTS computers (
    mac          TEXT PRIMARY KEY,
    hostname     TEXT,
    ip           TEXT,
    expected_ip  TEXT DEFAULT '',
    os           TEXT,
    username     TEXT,
    agent_version TEXT,
    first_seen   TEXT,
    last_seen    TEXT,
    last_boot    TEXT,
    role         TEXT DEFAULT 'belum',
    note         TEXT DEFAULT '',
    health       TEXT,
    inventory    TEXT,
    inventory_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    id         {ID},
    mac        TEXT NOT NULL,
    start      TEXT NOT NULL,
    end_ts     TEXT,
    last_seen  TEXT NOT NULL,
    boot_time  TEXT,
    end_reason TEXT
);
CREATE INDEX IF NOT EXISTS ix_sess_mac ON sessions(mac, end_ts);
CREATE INDEX IF NOT EXISTS ix_sess_open ON sessions(end_ts, last_seen);
CREATE TABLE IF NOT EXISTS events (
    id     {ID},
    mac    TEXT NOT NULL,
    ts     TEXT NOT NULL,
    type   TEXT NOT NULL,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_ev_ts ON events(ts);
CREATE INDEX IF NOT EXISTS ix_ev_mac ON events(mac, ts);
CREATE TABLE IF NOT EXISTS ip_history (
    id     {ID},
    mac    TEXT NOT NULL,
    ts     TEXT NOT NULL,
    old_ip TEXT,
    new_ip TEXT
);
CREATE INDEX IF NOT EXISTS ix_ip_mac ON ip_history(mac, ts);
CREATE TABLE IF NOT EXISTS commands (
    id         {ID},
    mac        TEXT NOT NULL,
    kind       TEXT NOT NULL,
    status     TEXT NOT NULL,
    officer    TEXT NOT NULL,
    message    TEXT,
    minutes    INTEGER,
    created    TEXT NOT NULL,
    updated    TEXT NOT NULL,
    restart_at TEXT,
    boot_time  TEXT,
    detail     TEXT
);
CREATE INDEX IF NOT EXISTS ix_cmd_mac ON commands(mac, status)
"""


def init_db():
    global _ready
    if _ready:
        return
    with db() as c:
        ident = "BIGSERIAL PRIMARY KEY" if c.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        if not c.pg:
            c.execute("PRAGMA journal_mode=WAL")
        for stmt in SCHEMA.replace("{ID}", ident).split(";"):
            if stmt.strip():
                c.execute(stmt)
    _ready = True


def cleanup(event_days=None, session_days=None):
    """Hapus log lama supaya database tetap ramping (dipanggil backup.py tiap malam)."""
    event_days = event_days or int(os.environ.get("LOGROK_KEEP_EVENT_DAYS", "365"))
    session_days = session_days or int(os.environ.get("LOGROK_KEEP_SESSION_DAYS", "730"))
    now = now_utc()
    with db() as c:
        n1 = c.execute("DELETE FROM events WHERE ts < ?", (iso(now - timedelta(days=event_days)),)).rowcount
        n2 = c.execute("DELETE FROM sessions WHERE end_ts IS NOT NULL AND end_ts < ?", (iso(now - timedelta(days=session_days)),)).rowcount
        c.execute("DELETE FROM commands WHERE created < ?", (iso(now - timedelta(days=event_days)),))
        n3 = c.execute("DELETE FROM ip_history WHERE ts < ?", (iso(now - timedelta(days=session_days)),)).rowcount
    return n1, n2, n3


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat() if dt else None


def parse(ts):
    if not ts:
        return None
    if isinstance(ts, datetime):
        return ts
    try:
        ts = str(ts).strip().replace("Z", "+00:00")
        ts = re.sub(r"(\.\d{6})\d+", r"\1", ts)   # PowerShell kirim 7 digit pecahan detik
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def norm_mac(mac):
    hexs = re.sub(r"[^0-9A-Fa-f]", "", str(mac or "")).upper()
    if len(hexs) != 12:
        raise ValueError("MAC tidak valid")
    return "-".join(hexs[i:i + 2] for i in range(0, 12, 2))


def jload(s):
    try:
        v = json.loads(s) if s else {}
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def add_event(c, mac, ts, typ, detail=""):
    c.execute("INSERT INTO events(mac, ts, type, detail) VALUES (?,?,?,?)",
              (mac, iso(ts) if isinstance(ts, datetime) else ts, typ, detail))


def close_stale(c, now):
    """Tutup sesi yang heartbeat-nya sudah lewat batas (PC mati tanpa sempat lapor)."""
    limit = iso(now - timedelta(minutes=OFFLINE_MIN))
    for r in c.execute("SELECT id, mac, last_seen FROM sessions WHERE end_ts IS NULL AND last_seen < ?", (limit,)).fetchall():
        c.execute("UPDATE sessions SET end_ts=?, end_reason='timeout' WHERE id=?", (r["last_seen"], r["id"]))
        add_event(c, r["mac"], r["last_seen"], "mati", "hilang kabar (mati paksa / listrik / sleep / jaringan putus)")


def migrate_mac(c, old, new, now):
    for t in ("sessions", "events", "ip_history", "commands"):
        c.execute(f"UPDATE {t} SET mac=? WHERE mac=?", (new, old))
    c.execute("UPDATE computers SET mac=? WHERE mac=?", (new, old))
    add_event(c, new, now, "ganti-mac", f"MAC berubah {old} -> {new} (kartu jaringan diganti?)")


# =============================================================== laporan agent
def handle_report(data, now=None):
    """Terima laporan agent. event: startup | heartbeat | shutdown"""
    if not isinstance(data, dict):
        raise ValueError("format salah")
    mac = norm_mac(data.get("mac"))
    event = str(data.get("event") or "heartbeat").lower()
    if event not in ("startup", "heartbeat", "shutdown"):
        raise ValueError("event tidak dikenal")
    now = now or now_utc()
    boot = parse(data.get("boot_time"))
    if boot and boot > now:
        boot = now
    hostname = str(data.get("hostname") or "")[:100]
    ip = str(data.get("ip") or "")[:64]
    health = data.get("health") if isinstance(data.get("health"), dict) else None
    net = data.get("net") if isinstance(data.get("net"), dict) else None
    inv = data.get("inventory") if isinstance(data.get("inventory"), dict) else None

    with db() as c:
        close_stale(c, now)

        # MAC identitas berubah (kartu jaringan diganti) -> pindahkan riwayat ke MAC baru
        prev = data.get("prev_mac")
        try:
            prev = norm_mac(prev) if prev else None
        except ValueError:
            prev = None
        if prev and prev != mac:
            has_new = c.execute("SELECT 1 FROM computers WHERE mac=?", (mac,)).fetchone()
            has_old = c.execute("SELECT 1 FROM computers WHERE mac=?", (prev,)).fetchone()
            if has_old and not has_new:
                migrate_mac(c, prev, mac, now)

        comp = c.execute("SELECT * FROM computers WHERE mac=?", (mac,)).fetchone()
        if comp is None:
            c.execute("""INSERT INTO computers(mac, hostname, ip, os, username, agent_version, first_seen, last_seen, last_boot)
                         VALUES (?,?,?,?,?,?,?,?,?)""",
                      (mac, hostname, ip, data.get("os"), data.get("user"), data.get("agent_version"), iso(now), iso(now), iso(boot)))
            add_event(c, mac, now, "pc-baru", f"PC baru terdaftar: {hostname} ({ip})")
            twin = c.execute("SELECT mac FROM computers WHERE hostname=? AND mac<>?", (hostname, mac)).fetchone()
            if hostname and twin:
                add_event(c, mac, now, "nama-ganda",
                          f"Nama {hostname} juga dipakai MAC {twin['mac']} (kartu jaringan diganti / PC diganti / nama ganda?)")
            if ip:
                c.execute("INSERT INTO ip_history(mac, ts, old_ip, new_ip) VALUES (?,?,?,?)", (mac, iso(now), None, ip))
        else:
            if comp["hostname"] and hostname and comp["hostname"] != hostname:
                add_event(c, mac, now, "ganti-nama", f"{comp['hostname']} -> {hostname}")
            if ip and comp["ip"] and ip != comp["ip"]:
                add_event(c, mac, now, "ganti-ip", f"{comp['ip']} -> {ip}")
                c.execute("INSERT INTO ip_history(mac, ts, old_ip, new_ip) VALUES (?,?,?,?)", (mac, iso(now), comp["ip"], ip))
            c.execute("""UPDATE computers SET hostname=?, ip=?, os=COALESCE(?, os), username=COALESCE(?, username),
                         agent_version=COALESCE(?, agent_version), last_seen=?, last_boot=COALESCE(?, last_boot) WHERE mac=?""",
                      (hostname or comp["hostname"], ip or comp["ip"], data.get("os"), data.get("user"),
                       data.get("agent_version"), iso(now), iso(boot), mac))

        finish_restart(c, mac, boot, now)

        if health or net:
            h = dict(health or {})
            if net:
                h["net"] = net
            h["at"] = iso(now)
            c.execute("UPDATE computers SET health=? WHERE mac=?", (json.dumps(h), mac))
        if inv:
            c.execute("UPDATE computers SET inventory=?, inventory_at=? WHERE mac=?", (json.dumps(inv), iso(now), mac))

        sess = c.execute("SELECT * FROM sessions WHERE mac=? AND end_ts IS NULL ORDER BY id DESC LIMIT 1", (mac,)).fetchone()

        # PC restart di antara dua heartbeat -> jam boot berubah
        if sess and boot and sess["boot_time"]:
            if abs((parse(sess["boot_time"]) - boot).total_seconds()) > 120:
                c.execute("UPDATE sessions SET end_ts=?, end_reason='restart' WHERE id=?", (sess["last_seen"], sess["id"]))
                add_event(c, mac, sess["last_seen"], "mati", "restart")
                sess = None

        if event == "shutdown":
            if sess:
                c.execute("UPDATE sessions SET end_ts=?, last_seen=?, end_reason='shutdown' WHERE id=?", (iso(now), iso(now), sess["id"]))
                add_event(c, mac, now, "mati", "shutdown normal")
            return {"ok": True, "mac": mac}

        if sess is None:
            # Mulai sesi baru. Pakai jam boot bila masuk akal (boot setelah sesi terakhir selesai).
            # Dengan "Fast Startup" Windows, jam boot masih yang lama -> otomatis pakai jam sekarang.
            start = now
            last = c.execute("SELECT end_ts FROM sessions WHERE mac=? ORDER BY id DESC LIMIT 1", (mac,)).fetchone()
            last_end = parse(last["end_ts"]) if last and last["end_ts"] else None
            if boot and (last_end is None or boot > last_end) and (now - boot) < timedelta(days=60):
                start = boot
            c.execute("INSERT INTO sessions(mac, start, last_seen, boot_time) VALUES (?,?,?,?)",
                      (mac, iso(start), iso(now), iso(boot)))
            add_event(c, mac, start, "nyala",
                      "boot" if start == boot else "terdeteksi online (bangun dari sleep / fast startup / agent baru jalan)")
        else:
            c.execute("UPDATE sessions SET last_seen=? WHERE id=?", (iso(now), sess["id"]))

        r = c.execute("SELECT inventory_at FROM computers WHERE mac=?", (mac,)).fetchone()
        t = parse(r["inventory_at"]) if r else None
        need_inv = t is None or now - t > timedelta(hours=24)
        out = {"ok": True, "mac": mac, "need_inventory": need_inv}
        if event == "heartbeat" and can_command(data.get("agent_version")):
            cmd = take_command(c, mac, now)
            if cmd:
                out["command"] = cmd
    return out


# =============================================================== perintah ke PC klien
# Hanya dua jenis perintah: "pesan" (tampilkan pengingat) dan "restart". Server tidak bisa mengirim perintah bebas.
# Agent mengambil perintah saat heartbeat, jadi PC klien tidak perlu membuka port.
#   pesan   : menunggu -> dikirim -> selesai
#   restart : menunggu -> dikirim -> hitung-mundur -> restart -> selesai
#   keduanya bisa berakhir: batal, kedaluwarsa, gagal
CMD_TEXT = {"pesan": "Pesan restart", "restart": "Restart dari jauh"}
CMD_ACTIVE = ("menunggu", "dikirim", "hitung-mundur", "restart")
CMD_CANCEL = ("menunggu", "dikirim", "hitung-mundur")
_ACTIVE_SQL = "status IN ('menunggu','dikirim','hitung-mundur','restart')"


class CommandError(Exception):
    """Perintah ditolak; teksnya ditampilkan ke petugas."""


def can_command(version):
    nums = re.findall(r"\d+", str(version or ""))[:2]
    return len(nums) == 2 and tuple(int(x) for x in nums) >= CMD_AGENT


def set_command(c, cmd, old, new, now, detail=""):
    """Ubah status hanya bila status lama masih cocok, supaya batal dan restart tidak saling mendahului."""
    n = c.execute("UPDATE commands SET status=?, updated=?, detail=? WHERE id=? AND status=?",
                  (new, iso(now), detail, cmd["id"], old)).rowcount
    if n:
        text = CMD_TEXT[cmd["kind"]] + ": " + new
        add_event(c, cmd["mac"], now, "perintah", text + (f" ({detail})" if detail else ""))
    return bool(n)


def expire_commands(c, now):
    for r in c.execute("SELECT * FROM commands WHERE " + _ACTIVE_SQL).fetchall():
        age = now - parse(r["updated"])
        if r["status"] == "menunggu" and age > timedelta(minutes=CMD_WAIT_MIN):
            set_command(c, r, "menunggu", "kedaluwarsa", now, f"tidak diambil agent dalam {CMD_WAIT_MIN} menit")
        elif r["status"] == "dikirim" and age > timedelta(minutes=10):
            set_command(c, r, "dikirim", "gagal", now, "agent tidak memberi kabar setelah menerima perintah")
        elif r["status"] == "hitung-mundur" and now > parse(r["restart_at"]) + timedelta(minutes=5):
            set_command(c, r, "hitung-mundur", "gagal", now, "agent tidak meminta izin restart, PC tidak di-restart oleh LOG-ROK")
        elif r["status"] == "restart" and age > timedelta(minutes=30):
            set_command(c, r, "restart", "gagal", now, "PC belum melapor menyala lagi, periksa langsung")


def create_command(mac, kind, officer, message="", minutes=0, confirmed=False, now=None):
    now = now or now_utc()
    officer = " ".join(str(officer or "").split())[:60]
    message = " ".join(str(message or "").split())[:300]
    if not ADMIN_PASS:
        raise CommandError("Fitur ini hanya aktif bila password dashboard (LOGROK_ADMIN_PASS) sudah diisi.")
    if kind not in CMD_TEXT:
        raise CommandError("Jenis perintah tidak dikenal.")
    if not officer:
        raise CommandError("Isi nama petugas.")
    with db() as c:
        close_stale(c, now)
        expire_commands(c, now)
        comp = c.execute("SELECT * FROM computers WHERE mac=?", (mac,)).fetchone()
        if not comp:
            raise CommandError("PC tidak ditemukan.")
        why = command_block(c, comp, kind)
        if why:
            raise CommandError(why)
        if kind == "pesan":
            if not message:
                raise CommandError("Isi pesan untuk pengguna.")
            minutes = None
        else:
            message = None
            if minutes not in CMD_DELAYS:
                raise CommandError("Pilih lama hitung mundur.")
            if not confirmed:
                raise CommandError("Ingatkan pengguna untuk menyimpan dokumen, lalu centang konfirmasinya.")
        c.execute("""INSERT INTO commands(mac, kind, status, officer, message, minutes, created, updated, detail)
                     VALUES (?,?,'menunggu',?,?,?,?,?,'')""", (mac, kind, officer, message, minutes, iso(now), iso(now)))
        extra = f"hitung mundur {minutes} menit, petugas menyatakan pengguna sudah diingatkan" if kind == "restart" else message
        add_event(c, mac, now, "perintah", f"{CMD_TEXT[kind]} dibuat oleh {officer}: {extra}")


def command_block(c, comp, kind):
    """Alasan perintah belum boleh dibuat, atau teks kosong bila boleh."""
    if not ADMIN_PASS:
        return "Isi password dashboard (LOGROK_ADMIN_PASS) dulu untuk memakai fitur ini."
    if not can_command(comp["agent_version"]):
        return "Agent di PC ini versi lama. Pasang agent terbaru dulu."
    if not c.execute("SELECT 1 FROM sessions WHERE mac=? AND end_ts IS NULL", (comp["mac"],)).fetchone():
        return "PC sedang mati."
    if c.execute("SELECT 1 FROM commands WHERE mac=? AND " + _ACTIVE_SQL, (comp["mac"],)).fetchone():
        return "Masih ada perintah yang berjalan untuk PC ini."
    if kind == "restart" and comp["role"] == "pelayanan":
        return "PC pelayanan tidak bisa di-restart dari jauh."
    if kind == "restart" and comp["role"] != "biasa":
        return "Tentukan jenis PC dulu. Restart dari jauh hanya untuk PC biasa."
    return ""


def cancel_command(mac, cid, now=None):
    now = now or now_utc()
    with db() as c:
        cmd = c.execute("SELECT * FROM commands WHERE id=? AND mac=?", (cid, mac)).fetchone()
        if not cmd or cmd["status"] not in CMD_CANCEL or not set_command(c, cmd, cmd["status"], "batal", now, "dibatalkan petugas"):
            raise CommandError("Perintah ini sudah tidak bisa dibatalkan.")


def take_command(c, mac, now):
    """Serahkan perintah ke agent paling banyak satu kali."""
    expire_commands(c, now)
    cmd = c.execute("SELECT * FROM commands WHERE mac=? AND status='menunggu' ORDER BY id LIMIT 1", (mac,)).fetchone()
    if not cmd or not set_command(c, cmd, "menunggu", "dikirim", now):
        return None
    return {"id": cmd["id"], "kind": cmd["kind"], "message": cmd["message"] or "", "minutes": cmd["minutes"] or 0}


def handle_command(data, now=None):
    """Kabar dari agent. state: mulai | tampil | cek | siap | gagal. Balasan go=false berarti berhenti."""
    if not isinstance(data, dict):
        raise ValueError("format salah")
    now = now or now_utc()
    mac, cid, st = norm_mac(data.get("mac")), int(data.get("id")), str(data.get("state") or "")
    if st not in ("mulai", "tampil", "cek", "siap", "gagal"):
        raise ValueError("state tidak dikenal")
    with db() as c:
        expire_commands(c, now)
        cmd = c.execute("SELECT * FROM commands WHERE id=? AND mac=?", (cid, mac)).fetchone()
        if not cmd:
            return {"ok": True, "go": False}
        go = False
        if st == "mulai":
            go = cmd["status"] == "dikirim"
        elif st == "cek":
            go = cmd["status"] == "hitung-mundur"
        elif st == "gagal":
            if cmd["status"] in CMD_ACTIVE:
                set_command(c, cmd, cmd["status"], "gagal", now, str(data.get("detail") or "")[:200])
        elif st == "tampil" and cmd["kind"] == "pesan":
            go = set_command(c, cmd, "dikirim", "selesai", now, "pesan tampil di layar")
        elif st == "tampil":
            at = now + timedelta(minutes=cmd["minutes"])
            go = set_command(c, cmd, "dikirim", "hitung-mundur", now, "pengguna login: " + ("ya" if data.get("users") else "tidak ada"))
            if go:
                c.execute("UPDATE commands SET restart_at=? WHERE id=?", (iso(at), cid))
        elif st == "siap" and cmd["kind"] == "restart" and cmd["status"] == "hitung-mundur":
            comp = c.execute("SELECT role, last_boot FROM computers WHERE mac=?", (mac,)).fetchone()
            if not comp or comp["role"] != "biasa":
                set_command(c, cmd, "hitung-mundur", "batal", now, "jenis PC bukan PC biasa lagi")
            elif now < parse(cmd["restart_at"]) - timedelta(seconds=30):
                go = False
            else:
                go = set_command(c, cmd, "hitung-mundur", "restart", now)
                c.execute("UPDATE commands SET boot_time=? WHERE id=?", (comp["last_boot"], cid))
    return {"ok": True, "go": go}


def finish_restart(c, mac, boot, now):
    """Restart dianggap berhasil bila jam boot yang dilaporkan PC sudah berubah."""
    cmd = c.execute("SELECT * FROM commands WHERE mac=? AND status='restart'", (mac,)).fetchone()
    old = parse(cmd["boot_time"]) if cmd else None
    if cmd and boot and old and abs((boot - old).total_seconds()) > 120:
        set_command(c, cmd, "restart", "selesai", now, "PC sudah menyala lagi")


# =============================================================== analisa
def fmt_dur(td):
    if td is None:
        return "-"
    s = max(0, int(td.total_seconds()))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return f"{d}hr {h}j {m}m"
    if h:
        return f"{h}j {m}m"
    return f"{m}m"


def rupiah(x):
    return f"{x:,.0f}".replace(",", ".")


def fmt_local(ts, fmt="%d-%m-%Y %H:%M"):
    dt = parse(ts)
    return dt.astimezone(TZ).strftime(fmt) if dt else "-"


def problems_of(comp, now):
    """Daftar masalah sebuah PC: list of (tingkat, teks). tingkat: 1=tinggi 2=sedang 3=rendah"""
    out = []
    h = comp["_health"]
    inv = comp["_inv"]
    if comp.get("expected_ip") and comp.get("ip") and comp["ip"] != comp["expected_ip"]:
        out.append((1, f"IP tidak sesuai: {comp['ip']} (seharusnya {comp['expected_ip']})"))
    try:
        free, total = float(h.get("c_free_gb")), float(h.get("c_total_gb"))
        if total > 0 and free / total * 100 < DISK_MIN_PCT:
            out.append((1, f"Disk C: hampir penuh, sisa {free:.1f} GB dari {total:.0f} GB"))
    except (TypeError, ValueError):
        pass
    for d in inv.get("disks") or []:
        st = str(d.get("health") or "").strip()
        if st and st.lower() not in ("healthy", "ok", "unknown"):
            out.append((1, f"Disk bermasalah: {d.get('model', '?')} ({st})"))
    if inv:
        av = inv.get("antivirus") or []
        if not av:
            out.append((1, "Antivirus tidak terdeteksi"))
        elif not any(a.get("enabled") for a in av):
            out.append((1, "Antivirus mati: " + ", ".join(str(a.get("name", "?")) for a in av)))
        elif not any(a.get("enabled") and a.get("uptodate") for a in av):
            out.append((2, "Antivirus belum update: " + ", ".join(str(a.get("name", "?")) for a in av if a.get("enabled"))))
        lu = parse(inv.get("last_update"))
        if lu is None:
            out.append((3, "Tanggal Windows Update terakhir tidak diketahui"))
        elif (now - lu).days > UPDATE_MAX_DAYS:
            out.append((2, f"Windows Update terakhir {(now - lu).days} hari lalu ({fmt_local(lu, '%d-%m-%Y')})"))
        if inv.get("reboot_pending"):
            out.append((3, "Perlu restart untuk menyelesaikan update"))
        if inv.get("win_activated") is False:
            out.append((2, "Windows belum aktif (tidak berlisensi)"))
        for o in inv.get("office") or []:
            if o.get("activated") is False:
                out.append((2, f"{o.get('name', 'Office')} belum aktif"))
        n = int(inv.get("bsod_7d") or 0)
        if n:
            out.append((1 if n >= 3 else 2, f"Blue screen {n}x dalam 7 hari"))
        n = int(inv.get("unexpected_shutdown_7d") or 0)
        if n >= 3:
            out.append((3, f"Mati mendadak {n}x dalam 7 hari (listrik / tombol power / hang)"))
    if comp["online"]:
        try:
            if float(h.get("ram_pct")) >= 90:
                out.append((3, f"RAM hampir penuh ({float(h['ram_pct']):.0f}%)"))
        except (TypeError, ValueError):
            pass
    return sorted(out)


def upgrade_hint(inv):
    tips = []
    try:
        if inv.get("ram_gb") and float(inv["ram_gb"]) < 8:
            tips.append(f"RAM {float(inv['ram_gb']):.0f} GB")
    except (TypeError, ValueError):
        pass
    if any(str(d.get("type", "")).upper() == "HDD" for d in inv.get("disks") or []):
        tips.append("masih HDD")
    return tips


def overview(days=7):
    now = now_utc()
    since = now - timedelta(days=days)
    with db() as c:
        close_stale(c, now)
        comps = [dict(r) for r in c.execute("SELECT * FROM computers ORDER BY lower(hostname)")]
        sess = c.execute("SELECT * FROM sessions WHERE end_ts IS NULL OR end_ts >= ?", (iso(since),)).fetchall()
    by_mac = {}
    for s in sess:
        by_mac.setdefault(s["mac"], []).append(s)
    for comp in comps:
        comp["_health"] = jload(comp["health"])
        comp["_inv"] = jload(comp["inventory"])
        ss = by_mac.get(comp["mac"], [])
        open_s = next((s for s in ss if s["end_ts"] is None), None)
        comp["online"] = open_s is not None
        comp["on_since"] = parse(open_s["start"]) if open_s else None
        comp["on_dur"] = (now - comp["on_since"]) if open_s else None
        comp["_sess"] = ss
        hours, longest, long_count = 0.0, timedelta(0), 0
        for s in ss:
            st = parse(s["start"])
            en = parse(s["end_ts"]) if s["end_ts"] else now
            hours += max(0.0, (en - max(st, since)).total_seconds() / 3600)
            longest = max(longest, en - st)
            if en - st >= timedelta(hours=LONG_HOURS):
                long_count += 1
        comp["hours"] = hours
        comp["kwh"] = hours * WATT / 1000
        comp["longest"] = longest
        comp["long_count"] = long_count
        long_now = comp["online"] and comp["on_dur"] >= timedelta(hours=LONG_HOURS)
        if comp["role"] == "pelayanan":
            comp["flag"] = "ok-pelayanan"
        elif long_now and comp["role"] == "biasa":
            comp["flag"] = "matikan"
        elif (long_now or long_count) and comp["role"] == "belum":
            comp["flag"] = "konfirmasi"
        elif long_count and comp["role"] == "biasa":
            comp["flag"] = "pernah-24j"
        else:
            comp["flag"] = ""
        comp["problems"] = problems_of(comp, now)
    return comps


def match(comp, q):
    if not q:
        return True
    q = q.lower()
    inv = comp["_inv"]
    hay = " ".join(str(x or "") for x in (comp["hostname"], comp["ip"], comp["mac"], comp["username"], comp["note"],
                                          inv.get("serial"), inv.get("model"), inv.get("manufacturer"))).lower()
    return q in hay or q.replace(":", "-") in hay


# =============================================================== HTML
# Tampilan: tema yang sama dengan Dashboard (dashboard.html). Font, ilustrasi, dan wajah PC diambil dari server ini, bukan internet.
# IP/MAC/serial memakai Consolas (0/O dan 1/l/I mudah dibedakan).
CSS = """
@font-face{font-family:"Sofia Sans Semi Condensed";font-weight:400 800;font-display:swap;src:url(/sofia-sans.woff2) format("woff2")}
:root{color-scheme:dark;--bg:#10141f;--pan:#1c2436;--pan2:#26314a;--pan3:#33405e;--edge:#46557a;--gold:#d0a05c;--ink:#f2f3f7;--soft:#b3bdd2;
--sun:#ffcb52;--redtx:#ff9d8f;--grn:#8fe0a0;--line:#2c3854;--mono:Consolas,"Cascadia Mono","DejaVu Sans Mono",monospace;
--px:polygon(0 4px,2px 4px,2px 2px,4px 2px,4px 0,calc(100% - 4px) 0,calc(100% - 4px) 2px,calc(100% - 2px) 2px,calc(100% - 2px) 4px,100% 4px,100% calc(100% - 4px),calc(100% - 2px) calc(100% - 4px),calc(100% - 2px) calc(100% - 2px),calc(100% - 4px) calc(100% - 2px),calc(100% - 4px) 100%,4px 100%,4px calc(100% - 2px),2px calc(100% - 2px),2px calc(100% - 4px),0 calc(100% - 4px))}
*{box-sizing:border-box;min-width:0}
html,body{height:100%}
body{margin:0;font:500 15px/1.35 "Sofia Sans Semi Condensed","Segoe UI",system-ui,sans-serif;color:var(--ink);font-variant-numeric:tabular-nums;
display:flex;flex-direction:column;background:linear-gradient(rgb(12 18 30/.72),rgb(12 18 30/.72)),var(--bg) url(/peta.jpg) center/cover}
::selection{background:var(--sun);color:#201708}
a{color:var(--sun);text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:3px}
:focus-visible{outline:2px solid var(--sun);outline-offset:-2px}
svg{width:15px;height:15px;flex:none;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:square}
img.f{image-rendering:pixelated;display:block;flex:none}

.hd{display:flex;align-items:center;gap:8px 20px;padding:6px 16px;background:var(--bg);flex:none}
.brand{display:flex;align-items:center;gap:9px;color:var(--ink);font-weight:800;font-size:17px;white-space:nowrap}.brand:hover{text-decoration:none}
.menu{display:flex;gap:2px;align-items:center;flex:1 1 auto}
.menu a{flex:none;color:var(--soft);font-weight:600;padding:7px 12px;white-space:nowrap;clip-path:var(--px)}
.menu a:hover{background:var(--pan2);color:var(--ink);text-decoration:none}.menu a.act{background:var(--pan3);color:var(--ink)}
.menu a:focus-visible,.seg a:focus-visible,.btn:focus-visible,button:focus-visible{outline:0;background:var(--sun);color:#201708}
.ver{color:var(--soft);font-size:13px;white-space:nowrap}
.hd input{width:250px;height:36px;padding:0 12px;background:var(--pan2)}

main{flex:1 1 0;min-height:0;display:flex;flex-direction:column;gap:12px;padding:12px 16px 14px;overflow:auto;scrollbar-color:var(--edge) transparent}
h1{font-size:19px;line-height:1.2;font-weight:700;margin:0}h2{font-size:16px;font-weight:700;margin:0}
.muted{color:var(--soft)}.mono{font-family:var(--mono);font-size:13px}.r{text-align:right}
.bad{color:var(--redtx);font-weight:700}

/* pita angka dan kepala halaman PC, sama dengan pita di bawah menu Dashboard */
.sum,.head{background:var(--pan);border-bottom:2px solid var(--edge);margin:-12px -16px 0;padding:7px 16px;flex:none;display:flex;flex-wrap:wrap;align-items:center}
.sum{gap:2px 6px;padding:5px 8px}
.sum>*{display:flex;flex-direction:column;padding:3px 12px;color:var(--soft);font-size:13px;line-height:1.2;white-space:nowrap;clip-path:var(--px)}
.sum a:hover{background:var(--pan3);text-decoration:none}
.sum b{font-size:20px;font-weight:700;line-height:1.15;color:var(--ink)}
.sum .g b{color:var(--grn)}.sum .d b{color:var(--redtx)}.sum .w b{color:var(--sun)}
.sum>div:last-child:not(.g){margin-left:auto}
.head{gap:4px 16px}.head h1{font-size:22px}.head .p{background:var(--bg);clip-path:var(--px);padding:5px}

/* bingkai pixel: tepi dari latar panel, isi di dalamnya */
.panel{position:relative;background:var(--edge);clip-path:var(--px);padding:2px}
.panel>.in{background:var(--pan);clip-path:var(--px);height:100%}
.list{flex:1 1 auto;min-height:300px;background:var(--gold)}
.list>.in{display:flex;flex-direction:column}
.bar{display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;padding:8px 12px;flex:none}
.bar .sp{margin-left:auto}
.bar.foot{color:var(--soft);font-size:13px;padding:6px 12px;border-top:2px solid var(--line)}
.seg{display:flex;flex-wrap:wrap;gap:3px}
.seg a,.btn,button{display:inline-flex;align-items:center;justify-content:center;gap:6px;font:inherit;font-weight:600;height:30px;padding:0 11px;border:0;background:var(--pan2);color:var(--ink);cursor:pointer;white-space:nowrap;clip-path:var(--px)}
.seg a{color:var(--soft)}.seg a:hover,.btn:hover,button:hover{background:var(--edge);color:var(--ink);text-decoration:none}
.seg a.act{background:var(--sun);color:#201708}
.foot .seg a{height:24px;padding:0 8px}
.btn,button{background:var(--pan3);font-weight:700;box-shadow:inset 0 -3px 0 rgb(0 0 0/.28),inset 0 2px 0 rgb(255 255 255/.1)}
.btn:active,button:active{box-shadow:inset 0 3px 0 rgb(0 0 0/.28)}
button.go{background:var(--gold);color:#201708}button.go:hover{background:var(--sun);color:#201708}
button.red{background:#b3222e;color:#fff}button.red:hover{background:#cf2f3b}
select,input,textarea{font:inherit;height:30px;padding:0 9px;border:0;border-radius:0;background:var(--pan3);color:var(--ink)}
input,textarea{background:var(--bg)}input:focus,select:focus,textarea:focus{outline:2px solid var(--sun);outline-offset:-2px}
input::placeholder{color:var(--soft);opacity:1}

.scroll{overflow:auto;flex:1 1 0;min-height:0;scrollbar-color:var(--edge) transparent}
table{width:100%;border-collapse:separate;border-spacing:0}
th,td{padding:3px 10px;text-align:left;white-space:nowrap;vertical-align:middle;border-bottom:1px solid var(--line)}
th{position:sticky;top:0;z-index:1;background:var(--pan2);border-bottom:0;font-weight:600;font-size:14px;color:var(--soft);height:30px}
.tip{border-bottom:1px dotted var(--soft);cursor:help}
th.r,td.r{text-align:right}
td{height:32px}
tbody tr:hover td{background:var(--pan2)}
td a b{color:var(--ink);font-weight:700}td a:hover b{color:var(--sun)}
td.wrap{white-space:normal;min-width:220px}
.el{display:block;overflow:hidden;text-overflow:ellipsis;max-width:190px}
.empty{padding:26px 12px;text-align:center;white-space:normal;color:var(--soft)}
.who{display:flex;align-items:center;gap:9px}
.rf{display:flex;gap:4px}.rf select{width:156px}.rf input{width:104px}.rf button{padding:0 9px}.rf>*{height:28px}

.st{display:inline-flex;align-items:center;gap:8px;font-weight:600}
.st i{width:8px;height:8px;background:#7d8aa8;flex:none}.st.on i{background:#4fce6c}.st.on{color:var(--grn)}.st.off{color:var(--soft)}
.tag{display:inline-block;padding:0 7px;font-size:14px;font-weight:600;line-height:21px;white-space:nowrap}
.tag+.tag{margin-left:4px}a.tag:hover{text-decoration:none;filter:brightness(1.2)}
.s1{color:#ffc0b5;background:#5a1f29}.s2{color:#ffdc94;background:#4b3714}.s3{color:#d5dcec;background:var(--pan3)}.ok{color:#a9efe6;background:#17494a}.inf{color:#b9d8ff;background:#213f68}
.mt{display:inline-block;width:64px;height:10px;background:var(--bg);margin-right:8px;vertical-align:-1px}
.mt i{display:block;height:100%;background:#4fb0a8}.mt.w i{background:var(--sun)}.mt.d i{background:#e8483f}

.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:12px;align-items:start;flex:none}
.stack{display:grid;gap:12px}
.ph{display:flex;align-items:center;gap:8px;padding:8px 12px 6px}
.ph .muted{margin-left:auto;font-size:13px}
.pb{padding:4px 12px 12px}
.kv td{white-space:normal;overflow-wrap:anywhere;vertical-align:top;height:auto;padding:4px 12px}.kv td:first-child{width:36%;color:var(--soft)}
.kv tr:last-child td{border-bottom:0}
.hist{max-height:320px;overflow:auto;scrollbar-color:var(--edge) transparent}
.prob{display:grid;grid-template-columns:auto 1fr;gap:5px 10px;align-items:baseline;margin:0}
.set{display:grid;grid-template-columns:76px minmax(0,1fr);gap:7px 10px;align-items:center}
.set>label{color:var(--soft)}.set div{display:flex;flex-wrap:wrap;gap:6px}
.warn{background:#4b3714;color:#ffe9bd;padding:10px 13px;margin:0 0 12px}.warn.red{background:#5a1f29;color:#ffd3cb}
.warn b{display:block;margin-bottom:3px}.warn ol{margin:4px 0 0;padding-left:20px}
.cmd{width:100%;max-width:660px;margin:0 auto;flex:none;background:var(--gold)}.cmd .set{grid-template-columns:120px minmax(0,1fr)}.cmd .kv{margin-bottom:8px}
.cmd textarea{width:100%;min-height:84px;padding:7px 9px;resize:vertical}
.ck{display:flex;gap:9px;align-items:flex-start;color:var(--ink)!important}.ck input{height:18px;width:18px;margin:1px 0 0;flex:none;accent-color:var(--sun)}
.acts{display:flex;flex-wrap:wrap;gap:7px;align-items:center}.acts form{margin:0}.why{margin:8px 0 0;color:var(--soft)}

@media(max-width:1500px){.x1{display:none}}
@media(max-width:1240px){.ver{display:none}.hd input{width:190px}}
@media(max-width:900px){
html,body{height:auto}body{display:block;background-attachment:fixed}
.hd{flex-wrap:wrap;padding:8px 12px 4px}.hd form{flex:1 1 170px}.hd input{width:100%;height:44px;font-size:16px}.menu{order:2;flex:1 0 100%;overflow-x:auto;scrollbar-width:none}.menu a{padding:12px 10px}
main{overflow:visible}.list>.in{display:block}.scroll{overflow-x:auto}.seg a,.btn,button,select,input,.rf>*{height:40px}
}
@media print{:root{color-scheme:light;--pan:#fff;--pan2:#eee;--pan3:#eee;--bg:#fff;--edge:#999;--gold:#999;--ink:#000;--soft:#333;--line:#ccc;--redtx:#a00;--grn:#060}
.hd,.seg,.rf,.btn{display:none}body,main,.list>.in{display:block;background:none}.panel,.panel>.in{clip-path:none}.scroll,.hist{overflow:visible;max-height:none}.tag{color:#000;background:#eee}}
"""

# Muat ulang tiap 2 menit, tetapi tidak saat pengguna sedang mengisi formulir. Posisi gulir dipertahankan.
JS = """
(function(){
var k='gulir:'+location.pathname+location.search,s=document.querySelector('.scroll')||document.querySelector('main'),dirty=false;
try{var v=sessionStorage.getItem(k);if(v)s.scrollTop=+v;}catch(x){}
addEventListener('pagehide',function(){try{sessionStorage.setItem(k,s.scrollTop);}catch(x){}});
document.addEventListener('input',function(){dirty=true;});
var f=document.querySelector('[data-reload]');
setInterval(function(){var a=document.activeElement;
if(!dirty&&!document.querySelector('.cmd')&&!(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)))location.reload();},f?15000:120000);
})();
"""

ICONS = {
    "down": '<path d="M8 2v8M4.8 7 8 10.2 11.2 7M2.5 13.5h11"/>',
}


def icon(name):
    return f'<svg viewBox="0 0 16 16" aria-hidden="true">{ICONS[name]}</svg>'


FLAG_TEXT = {   # tanda -> (label ringkas, kelas warna, penjelasan)
    "matikan": ("≥24 jam: matikan", "s1", "PC biasa yang nyala 24 jam atau lebih, harus dimatikan"),
    "konfirmasi": ("≥24 jam: pelayanan?", "s2", "Nyala 24 jam atau lebih, tentukan apakah ini PC pelayanan"),
    "ok-pelayanan": ("Pelayanan", "ok", "PC pelayanan, boleh nyala terus"),
    "pernah-24j": ("Pernah ≥24 jam", "s3", "Pernah nyala 24 jam atau lebih dalam 7 hari terakhir"),
}
ROLE_TEXT = {"belum": "Belum ditentukan", "pelayanan": "Pelayanan (boleh 24 jam)", "biasa": "PC biasa"}
ROLE_SHORT = {"belum": "Belum ditentukan", "pelayanan": "Pelayanan", "biasa": "PC biasa"}
SEV_TEXT = {1: "Tinggi", 2: "Sedang", 3: "Rendah"}


def e(x):
    return html.escape(str(x if x is not None else ""))


def page(title, body, active="", q=""):
    nav = [("/", "Dashboard"), ("/nyala", "Nyala / Mati"), ("/masalah", "PC Bermasalah"), ("/inventaris", "Inventaris"), ("/log", "Log Kejadian")]
    links = "".join(f'<a href="{u}"{cur(u == active)}>{t}</a>' for u, t in nav)
    target = active if active in ("/inventaris", "/masalah") else "/nyala"
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} · {APP}</title>
<noscript><meta http-equiv="refresh" content="120"></noscript><style>{CSS}</style></head><body>
<header class="hd"><a class="brand" href="/" title="{APP_LONG}"><img class="f" data-logo alt="" width="34" height="34">{APP}</a>
<nav class="menu" aria-label="Menu utama">{links}</nav><span class="ver">v{VERSION}, data {fmt_local(now_utc(), "%d-%m-%Y %H:%M")}</span>
<form action="{target}" role="search"><input type="search" name="q" value="{e(q)}" aria-label="Cari PC" placeholder="Cari nama, IP, MAC, serial, user"></form></header>
<main>{body}</main><script src="/orang.js"></script><script>{JS}</script></body></html>"""


def face(c, size=36):
    """Wajah PC yang sama dengan orangnya di peta Dashboard, makin merah makin lama menyala. Digambar oleh orang.js."""
    up = f'{c["on_dur"].total_seconds() / 3600:.1f}' if c["online"] else ""
    return (f'<img class="f" alt="" width="{size}" height="{size}" data-mac="{e(c["mac"])}" data-name="{e(c["hostname"] or c["mac"])}" '
            f'data-role="{e(c["role"])}" data-up="{up}">')


def cur(on):
    return ' class="act" aria-current="page"' if on else ""


def seg(items):
    """Deretan tombol filter: [(url, teks, aktif)]"""
    return '<div class="seg">' + "".join(f'<a href="{e(u)}"{cur(a)}>{e(t)}</a>' for u, t, a in items) + "</div>"


def grid(heads, rows, empty):
    """Tabel daftar dengan judul kolom yang tetap terlihat. heads: [(teks, kelas)] atau [(teks, kelas, penjelasan)]"""
    th = ""
    for text, cls, *tip in heads:
        th += f'<th class="{cls}" title="{e(tip[0])}"><span class="tip">{text}</span></th>' if tip else f'<th class="{cls}">{text}</th>'
    body = rows or f'<tr><td colspan="{len(heads)}" class="empty">{empty}</td></tr>'
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def tag(text, cls, title=""):
    tip = f' title="{e(title)}"' if title else ""
    return f'<span class="tag {cls}"{tip}>{e(text)}</span>'


def el(text, width=190):
    """Teks satu baris; dipotong bila terlalu panjang, isi lengkap muncul saat kursor diarahkan."""
    return f'<span class="el" style="max-width:{width}px" title="{e(text)}">{e(text)}</span>'


def state(on):
    return '<span class="st on"><i></i>Nyala</span>' if on else '<span class="st off"><i></i>Mati</span>'


def meter(pct, warn=75, bad=90):
    try:
        p = min(100.0, max(0.0, float(pct)))
    except (TypeError, ValueError):
        return ""
    cls = "d" if p >= bad else ("w" if p >= warn else "")
    return f'<span class="mt {cls}" aria-hidden="true"><i style="width:{p:.0f}%"></i></span>'


def pc_link(c):
    return f'<a href="/pc/{e(c["mac"])}"><b>{e(c["hostname"] or c["mac"])}</b></a>'


def role_options(c, names):
    return "".join(f'<option value="{k}"{" selected" if c["role"] == k else ""}>{v}</option>' for k, v in names.items())


def role_form(c):
    name = e(c["hostname"] or c["mac"])
    return f"""<form method="post" action="/role" class="rf"><input type="hidden" name="mac" value="{e(c['mac'])}">
<select name="role" aria-label="Jenis PC {name}">{role_options(c, ROLE_SHORT)}</select>
<input name="note" aria-label="Catatan {name}" placeholder="mis. Loket 1" title="{e(c['note'])}" value="{e(c['note'])}" maxlength="100"><button>Simpan</button></form>"""


PAGE_SIZE = int(os.environ.get("LOGROK_PAGE_SIZE", "100"))


def paginate(items, pg, base):
    """Potong daftar per halaman supaya dashboard tetap cepat walau ada 1000 PC."""
    try:
        pg = max(1, int(pg or 1))
    except ValueError:
        pg = 1
    pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    pg = min(pg, pages)
    part = items[(pg - 1) * PAGE_SIZE: pg * PAGE_SIZE]
    if pages == 1:
        return part, ""
    return part, '<span>Halaman</span>' + seg([(f"{base}&p={i}", str(i), i == pg) for i in range(1, pages + 1)])


def asset(name):
    """File tampilan di folder yang sama dengan app.py. Dashboard tidak mengambil apa pun dari internet."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), "rb") as f:
        return f.read()


def map_data():
    """Data untuk dashboard.html. Waktu dalam detik epoch; sesi yang masih berjalan berakhir None."""
    def sec(v):
        v = parse(v)
        return int(v.timestamp()) if v else None

    with db() as d:
        expire_commands(d, now_utc())
        active = {r["mac"]: f'{CMD_TEXT[r["kind"]]}: {r["status"]}'
                  for r in d.execute("SELECT mac, kind, status FROM commands WHERE " + _ACTIVE_SQL).fetchall()}
    pcs = []
    for c in overview():
        inv = c["_inv"]
        spec = [short_cpu(inv.get("cpu")) if inv.get("cpu") else "", f"RAM {num(inv['ram_gb'])} GB" if inv.get("ram_gb") else ""]
        spec += [f"{d.get('type') or 'Disk'} {num(d.get('size_gb'))} GB" for d in inv.get("disks") or []]
        spec.append(inv.get("os_name") or "")
        pcs.append({
            "mac": c["mac"], "name": c["hostname"] or c["mac"], "ip": c["ip"] or "", "role": c["role"], "note": c["note"] or "",
            "user": c["username"] or "", "seen": sec(c["last_seen"]), "prob": c["problems"],
            "inv": ", ".join(str(x) for x in spec if x),
            # tombol Ingatkan restart: bisa, agent lama, atau tidak tersedia; "cmd" = perintah yang sedang berjalan
            "ingat": "" if not ADMIN_PASS else "bisa" if can_command(c["agent_version"]) else "lama", "cmd": active.get(c["mac"], ""),
            "cari": " ".join(str(inv.get(k) or "") for k in ("serial", "model", "manufacturer")),
            "ss": sorted(([sec(x["start"]), sec(x["end_ts"])] for x in c["_sess"]), key=lambda x: x[0]),
        })
    return {"now": int(now_utc().timestamp()), "tz": TZ.utcoffset(None).total_seconds() / 3600, "watt": WATT, "tarif": TARIF,
            "long": LONG_HOURS, "pcs": pcs}


def render_power(flt, q, pg=1):
    comps = overview()
    n_on = sum(c["online"] for c in comps)
    n_mat = sum(c["flag"] == "matikan" for c in comps)
    n_konf = sum(c["flag"] == "konfirmasi" for c in comps)
    n_pel = sum(c["role"] == "pelayanan" for c in comps)
    n_prob = sum(any(p[0] == 1 for p in c["problems"]) for c in comps)
    waste = sum(c["kwh"] for c in comps if c["role"] != "pelayanan" and c["long_count"])
    filters = {
        "semua": ("Semua", lambda c: True),
        "nyala": ("Sedang nyala", lambda c: c["online"]),
        "tindakan": ("Perlu tindakan", lambda c: c["flag"] in ("matikan", "konfirmasi")),
        "pelayanan": ("Pelayanan", lambda c: c["role"] == "pelayanan"),
        "belum": ("Belum ditentukan", lambda c: c["role"] == "belum"),
    }
    flt = flt if flt in filters else "semua"
    shown = [c for c in comps if filters[flt][1](c) and match(c, q)]
    order = {"matikan": 0, "konfirmasi": 1, "pernah-24j": 2, "": 3, "ok-pelayanan": 4}
    shown.sort(key=lambda c: (order.get(c["flag"], 3), not c["online"], (c["hostname"] or "").lower()))
    total = len(shown)
    shown, pager = paginate(shown, pg, f"/nyala?f={flt}&q={quote(q)}")
    rows = []
    for c in shown:
        marks = tag(*FLAG_TEXT[c["flag"]]) if c["flag"] else ""
        if c["problems"]:
            hi = any(p[0] == 1 for p in c["problems"])
            tip = "\n".join(t for _, t in c["problems"])
            marks += (f'<a href="/pc/{e(c["mac"])}" class="tag {"s1" if hi else "s2"}" title="{e(tip)}">'
                      f'{len(c["problems"])} masalah</a>')
        ip_bad = c["expected_ip"] and c["ip"] != c["expected_ip"]
        ip = f'<span class="bad" title="Seharusnya {e(c["expected_ip"])}">{e(c["ip"])} ≠ kunci</span>' if ip_bad else e(c["ip"])
        seen = fmt_local(c["on_since"], "%d-%m %H:%M") if c["online"] else f'<span class="muted">{fmt_local(c["last_seen"], "%d-%m %H:%M")}</span>'
        long_now = c["online"] and c["on_dur"] >= timedelta(hours=LONG_HOURS) and c["role"] != "pelayanan"
        rows.append(f"""<tr><td><span class="who">{face(c)}{state(c["online"])}</span></td><td>{pc_link(c)}</td><td class="mono">{ip}</td><td class="mono x1">{e(c['mac'])}</td>
<td>{seen}</td><td class="r{' bad' if long_now else ''}">{fmt_dur(c['on_dur'])}</td>
<td class="r">{c['hours']:.1f}</td><td class="r x1">{c['kwh']:.1f}</td><td class="r">{fmt_dur(c['longest'])}</td><td>{marks}</td><td>{role_form(c)}</td></tr>""")
    fl = seg([(f"/nyala?f={k}&q={quote(q)}", t, k == flt) for k, (t, _) in filters.items()])
    heads = [("Status", ""), ("Nama PC", ""), ("IP", ""), ("MAC", "x1"),
             ("Sejak / terakhir", "", "PC nyala: jam mulai menyala. PC mati (abu-abu): jam terakhir terlihat."),
             ("Uptime", "r", f"Lama PC menyala tanpa terputus sampai sekarang. Berisi - bila PC mati. Merah bila {LONG_HOURS} jam atau lebih, kecuali PC pelayanan. (hr = hari, j = jam, m = menit)"),
             ("Jam 7 hari", "r", "Total jam nyala dalam 7 hari terakhir."),
             ("kWh 7 hari", "r x1", f"Perkiraan listrik 7 hari: jam nyala x {WATT:g} watt. Bukan hasil pengukuran."),
             ("Uptime maks", "r", "Sesi nyala terpanjang tanpa terputus dari riwayat 7 hari terakhir, termasuk yang sedang berjalan. (hr = hari, j = jam, m = menit)"),
             ("Tanda", "", "Peringatan nyala terlalu lama dan jumlah masalah di PC itu."), ("Jenis PC dan catatan", "")]
    empty = ("Tidak ada PC yang cocok. Ubah filter atau kata pencarian." if comps
             else "Belum ada PC terdaftar. Jalankan install-agent.bat sebagai administrator di PC klien.")
    body = f"""<div class="sum">
<a href="/nyala?f=semua"><b>{len(comps)}</b>terdaftar</a>
<a class="g" href="/nyala?f=nyala"><b>{n_on}</b>nyala</a>
<a class="{'d' if n_mat else ''}" href="/nyala?f=tindakan" title="PC biasa yang nyala 24 jam atau lebih"><b>{n_mat}</b>harus dimatikan</a>
<a class="{'w' if n_konf else ''}" href="/nyala?f=tindakan" title="Nyala 24 jam atau lebih dan jenisnya belum ditentukan"><b>{n_konf}</b>perlu konfirmasi</a>
<a href="/nyala?f=pelayanan"><b>{n_pel}</b>pelayanan</a>
<a class="{'d' if n_prob else ''}" href="/masalah"><b>{n_prob}</b>bermasalah tinggi</a>
<div title="Pemakaian 7 hari PC non-pelayanan yang pernah nyala 24 jam atau lebih"><b>{waste:.0f} kWh</b>Rp {rupiah(waste * TARIF)} / 7 hari</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>Nyala / Mati</h1>{fl}</div>
{grid(heads, "".join(rows), empty)}
<div class="bar foot"><span>{total} PC</span>{pager}<span class="sp">Mati = {OFFLINE_MIN} menit tanpa kabar. Daya {WATT:.0f} W per PC. Dimuat ulang tiap 2 menit.</span></div></div></section>"""
    return page("Nyala / Mati", body, "/nyala", q)


def render_problems(q):
    comps = [c for c in overview() if match(c, q)]
    items = [(p[0], c, p[1]) for c in comps for p in c["problems"]]
    items.sort(key=lambda x: (x[0], (x[1]["hostname"] or "").lower()))
    counts = {s: sum(1 for i in items if i[0] == s) for s in (1, 2, 3)}
    total = len(items)
    items = items[:1000]
    more = f"Menampilkan 1000 dari {total} masalah, pakai pencarian untuk menyaring" if total > 1000 else f"{total} masalah"
    rows = "".join(f"""<tr><td>{tag(SEV_TEXT[s], f"s{s}")}</td><td>{pc_link(c)}</td><td class="wrap">{e(t)}</td><td class="mono">{e(c['ip'])}</td>
<td>{el(c['username'] or "-", 170)}</td><td>{el(c['note'] or "-", 170)}</td><td>{state(c['online'])}</td><td>{fmt_local(c['last_seen'], "%d-%m %H:%M")}</td></tr>"""
                   for s, c, t in items)
    heads = [(t, "") for t in ("Tingkat", "Nama PC", "Masalah", "IP", "User", "Catatan", "Status", "Terakhir terlihat")]
    rules = (f"Disk C: sisa <{DISK_MIN_PCT}%, disk SMART tidak sehat, antivirus tidak ada/mati/belum update, Windows Update >{UPDATE_MAX_DAYS} hari, "
             "Windows/Office belum aktif, blue screen, IP tidak sesuai kunci, RAM ≥90%, perlu restart, mati mendadak ≥3x/minggu.")
    empty = "Tidak ada PC yang cocok dengan pencarian." if q and not comps else "Tidak ada masalah yang terdeteksi."
    body = f"""<div class="sum">
<div class="{'d' if counts[1] else ''}"><b>{counts[1]}</b>tinggi</div><div class="{'w' if counts[2] else ''}"><b>{counts[2]}</b>sedang</div>
<div><b>{counts[3]}</b>rendah</div><div class="g"><b>{sum(1 for c in comps if not c['problems'])}</b>PC tanpa masalah</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>PC Bermasalah</h1></div>
{grid(heads, rows, empty)}
<div class="bar foot"><span>{more}</span><span class="sp">Aturan: {e(rules)}</span></div></div></section>"""
    return page("PC Bermasalah", body, "/masalah", q)


def num(v, fmt="{:.0f}"):
    try:
        return fmt.format(float(v))
    except (TypeError, ValueError):
        return "-"


def disk_text(inv):
    return ", ".join(f"{e(d.get('type') or '?')} {num(d.get('size_gb'))} GB" for d in inv.get("disks") or []) or "-"


def av_text(inv):
    out = []
    for a in inv.get("antivirus") or []:
        cls = "ok" if a.get("enabled") and a.get("uptodate") else ("s2" if a.get("enabled") else "s1")
        st = "aktif" if a.get("enabled") else "mati"
        if a.get("enabled") and not a.get("uptodate"):
            st = "belum update"
        out.append(tag(f"{a.get('name')}: {st}", cls))
    return "".join(out) or (tag("tidak ada", "s1") if inv else "-")


def yesno(v, yes="aktif", no="belum aktif"):
    if v is True:
        return tag(yes, "ok")
    if v is False:
        return tag(no, "s1")
    return '<span class="muted" title="Status tidak terbaca">?</span>'


def inactive(v):
    """Untuk daftar padat: yang sudah aktif tidak diberi label, hanya yang bermasalah."""
    return "" if v is True else yesno(v)


def short_cpu(s):
    s = re.sub(r"\((R|TM)\)|\bCPU\b|\bwith Radeon.*$|@.*$", " ", str(s or ""), flags=re.I)
    return re.sub(r"\s+", " ", s).strip() or "-"


def render_inventory(flt, q, pg=1):
    comps = [c for c in overview() if match(c, q)]
    if flt == "upgrade":
        comps = [c for c in comps if upgrade_hint(c["_inv"])]
    elif flt == "belum":
        comps = [c for c in comps if not c["_inv"]]
    else:
        flt = "semua"
    total = len(comps)
    comps, pager = paginate(comps, pg, f"/inventaris?f={flt}&q={quote(q)}")
    rows = []
    for c in comps:
        inv = c["_inv"]
        lu = parse(inv.get("last_update"))
        office = "<br>".join(f"{e(str(o.get('name') or '').replace('Microsoft ', ''))} {inactive(o.get('activated'))}" for o in inv.get("office") or []) or "-"
        win = f"{e(str(inv.get('os_name') or '').replace('Windows ', 'Win '))} {e(inv.get('os_version'))} {inactive(inv.get('win_activated'))}" if inv else "-"
        brand = f"{inv.get('manufacturer') or ''} {inv.get('model') or ''}".strip() or "-"
        rows.append(f"""<tr><td>{pc_link(c)}</td><td>{el(c['username'] or "-", 120)}</td><td>{el(brand, 170)}</td><td class="mono">{e(inv.get('serial') or "-")}</td>
<td><span title="{e(inv.get('cpu'))}">{e(short_cpu(inv.get('cpu')))}</span></td><td class="r">{num(inv.get('ram_gb'))}</td><td>{disk_text(inv)}</td>
<td>{win}</td><td>{office}</td><td>{av_text(inv)}</td><td>{fmt_local(lu, '%d-%m-%Y') if lu else '-'}</td>
<td>{''.join(tag(t, "s2") for t in upgrade_hint(inv)) or "-"}</td></tr>""")
    fl = seg([(f"/inventaris?f={k}&q={quote(q)}", t, k == flt)
              for k, t in (("semua", "Semua"), ("upgrade", "Kandidat upgrade"), ("belum", "Belum ada data"))])
    heads = [("Nama PC", ""), ("User", ""), ("Merek / model", ""), ("Serial", ""), ("CPU", ""), ("RAM GB", "r"), ("Disk", ""), ("Windows", ""),
             ("Office", ""), ("Antivirus", ""), ("Update terakhir", ""), ("Saran upgrade", "")]
    body = f"""<section class="panel list"><div class="in"><div class="bar"><h1>Inventaris</h1>{fl}<a class="btn sp" href="/inventaris.csv">{icon("down")}Export Excel (CSV)</a></div>
{grid(heads, "".join(rows), "Tidak ada PC untuk filter ini.")}
<div class="bar foot"><span>{total} PC</span>{pager}<span class="sp">Kandidat upgrade: RAM di bawah 8 GB atau masih HDD. Data dikirim saat PC nyala dan tiap 24 jam.</span></div></div></section>"""
    return page("Inventaris", body, "/inventaris", q)


def kv(rows):
    return '<table class="kv"><tbody>' + "".join(f"<tr><td>{k}</td><td>{v if v not in ('', None) else '-'}</td></tr>" for k, v in rows) + "</tbody></table>"


def panel(title, body, side="", pad=False):
    side = f'<span class="muted">{side}</span>' if side else ""
    return f'<section class="panel"><div class="in"><div class="ph"><h2>{title}</h2>{side}</div>{f"<div class=pb>{body}</div>" if pad else body}</div></section>'


def history(heads, rows, empty):
    th = "".join(f"<th>{t}</th>" for t in heads)
    rows = rows or f'<tr><td colspan="{len(heads)}" class="empty">{empty}</td></tr>'
    return f'<div class="hist"><table><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table></div>'


CMD_CLASS = {"selesai": "ok", "batal": "s3", "kedaluwarsa": "s3", "gagal": "s1", "hitung-mundur": "s2", "restart": "s2"}
DEFAULT_MESSAGE = "Komputer ini sudah lama menyala dan perlu di-restart. Simpan pekerjaan Anda, tutup semua aplikasi, lalu pilih Start > Power > Restart."


def csrf_field(mac):
    return f'<input type="hidden" name="kunci" value="{CSRF}"><input type="hidden" name="mac" value="{e(mac)}">'


def command_panel(c, cmds, why):
    """Panel di halaman detail PC: status perintah berjalan, tombol, dan riwayat."""
    mac, act = c["mac"], next((x for x in cmds if x["status"] in CMD_ACTIVE), None)
    if act:
        info = {
            "menunggu": "Menunggu agent mengambil perintah, biasanya paling lama 6 menit.",
            "dikirim": "Sudah diterima agent, menunggu tampil di layar PC.",
            "hitung-mundur": f"PC akan restart sekitar pukul {fmt_local(act['restart_at'], '%H:%M')}.",
            "restart": "PC sedang restart. Menunggu PC melapor menyala lagi.",
        }[act["status"]]
        stop = (f'<form method="post" action="/perintah/batal">{csrf_field(mac)}<input type="hidden" name="id" value="{act["id"]}">'
                f'<button>Batalkan</button></form>') if act["status"] in CMD_CANCEL else ""
        top = (f'<div data-reload="1"><div class="acts"><b>{CMD_TEXT[act["kind"]]}</b>{tag(act["status"], CMD_CLASS.get(act["status"], "inf"))}{stop}</div>'
               f'<p class="why">{info} Petugas: {e(act["officer"])}.</p></div>')
    else:
        def btn(kind, label):
            if why[kind]:
                return ""
            return f'<a class="btn" href="/perintah?mac={quote(mac)}&amp;k={kind}">{label}</a>'
        links = btn("pesan", "Kirim pesan restart") + btn("restart", "Restart dari jauh")
        notes = "".join(f'<p class="why">{e(t)}</p>' for t in dict.fromkeys(x for x in why.values() if x))
        top = (f'<div class="acts">{links}</div>' if links else "") + notes
    rows = "".join(f"<tr><td>{fmt_local(x['created'])}</td><td>{CMD_TEXT[x['kind']]}</td><td>{e(x['officer'])}</td>"
                   f"<td>{tag(x['status'], CMD_CLASS.get(x['status'], 'inf'), x['detail'] or '')}</td></tr>" for x in cmds)
    hist = history(("Waktu", "Perintah", "Petugas", "Hasil"), rows, "") if cmds else ""
    return panel("Restart", f'<div class="pb">{top}</div>{hist}')


def render_command(mac, kind, error="", form=None):
    """Halaman konfirmasi sebelum perintah dibuat."""
    form = form or {}
    c = next((x for x in overview() if x["mac"] == mac), None)
    if not c or kind not in CMD_TEXT:
        return None
    with db() as d:
        expire_commands(d, now_utc())
        why = command_block(d, c, kind)
    name = e(c["hostname"] or mac)
    err = f'<div class="warn red" role="alert">{e(error or why)}</div>' if error or why else ""
    who = f'{e(c["username"])}' if c["username"] else "tidak ada pengguna login pada laporan terakhir"
    facts = kv([("PC", f'<b>{name}</b> <span class="mono">{e(c["ip"])}</span>'), ("Catatan", e(c["note"])),
                ("Pengguna", who), ("Uptime", fmt_dur(c["on_dur"]))])
    officer = (f'<label for="pt">Nama petugas</label><input id="pt" name="petugas" required maxlength="60" autocomplete="name" '
               f'value="{e(form.get("petugas", ""))}">')
    back = f'<a class="btn" href="/pc/{e(mac)}">Kembali</a>'
    if why:
        fields = f'<div class="acts">{back}</div>'
    elif kind == "pesan":
        text = e(form.get("pesan") or DEFAULT_MESSAGE)
        fields = f"""<form method="post" action="/perintah" class="set">{csrf_field(mac)}<input type="hidden" name="k" value="pesan">
{officer}<label for="ps">Pesan</label><textarea id="ps" name="pesan" required maxlength="300">{text}</textarea>
<span></span><div><button class="go">Kirim pesan</button>{back}</div></form>
<p class="why">Pesan muncul di layar PC dalam sekitar 6 menit. PC tidak di-restart otomatis.</p>"""
    else:
        pick = str(form.get("menit") or 10)
        opts = "".join(f'<option value="{m}"{" selected" if str(m) == pick else ""}>{m} menit</option>' for m in CMD_DELAYS)
        fields = f"""<div class="warn"><b>Hubungi pengguna PC ini sebelum melanjutkan</b>
Restart menutup semua aplikasi secara paksa. Pekerjaan yang belum disimpan akan hilang.
<ol><li>Minta pengguna menyimpan semua dokumen dan input di aplikasi.</li><li>Minta pengguna menutup semua aplikasi.</li>
<li>Pastikan PC tidak sedang dipakai mencetak, menyalin file, atau melayani pasien.</li></ol></div>
<form method="post" action="/perintah" class="set">{csrf_field(mac)}<input type="hidden" name="k" value="restart">
{officer}<label for="mn">Hitung mundur</label><select id="mn" name="menit">{opts}</select>
<span></span><label class="ck"><input type="checkbox" name="diingatkan" value="1" required><span>Saya sudah mengingatkan pengguna untuk menyimpan dokumen dan menutup aplikasi.</span></label>
<span></span><div><button class="red">Restart {name}</button>{back}</div></form>
<p class="why">Hitung mundur dimulai saat agent menerima perintah, dalam sekitar 6 menit. Peringatan tampil di layar PC, dan Anda bisa membatalkannya dari halaman PC ini.</p>"""
    body = f"""<section class="panel cmd"><div class="in"><div class="ph"><h1>{CMD_TEXT[kind]}</h1></div>{facts}<div class="pb">{err}{fields}</div></div></section>"""
    return page(f"{CMD_TEXT[kind]} {c['hostname'] or mac}", body)


def render_pc(mac):
    c = next((x for x in overview() if x["mac"] == mac), None)
    if not c:
        return None
    with db() as d:
        sess = d.execute("SELECT * FROM sessions WHERE mac=? ORDER BY id DESC LIMIT 100", (mac,)).fetchall()
        ips = d.execute("SELECT * FROM ip_history WHERE mac=? ORDER BY id DESC LIMIT 50", (mac,)).fetchall()
        expire_commands(d, now_utc())
        evs = d.execute("SELECT * FROM events WHERE mac=? ORDER BY ts DESC, id DESC LIMIT 60", (mac,)).fetchall()
        cmds = d.execute("SELECT * FROM commands WHERE mac=? ORDER BY id DESC LIMIT 20", (mac,)).fetchall()
        why = {k: command_block(d, c, k) for k in CMD_TEXT}
    now = now_utc()
    h, inv = c["_health"], c["_inv"]
    net = h.get("net") or {}
    reason = {"shutdown": "Shutdown normal", "timeout": "Hilang kabar", "restart": "Restart", None: "-"}
    srows = []
    for s in sess:
        st, en = parse(s["start"]), parse(s["end_ts"])
        dur = (en or now) - st
        cls = ' class="bad"' if dur >= timedelta(hours=LONG_HOURS) and c["role"] != "pelayanan" else ""
        srows.append(f"<tr><td>{fmt_local(st)}</td><td>{fmt_local(en) if en else '<b>masih nyala</b>'}</td>"
                     f"<td{cls}>{fmt_dur(dur)}</td><td>{e(reason.get(s['end_reason'], s['end_reason']))}</td></tr>")
    probs = "".join(f"{tag(SEV_TEXT[s], f's{s}')}<span>{e(t)}</span>" for s, t in c["problems"])
    probs = f'<div class="prob">{probs}</div>' if probs else tag("Tidak ada masalah", "ok")

    def disk_c():
        try:
            a, b = float(h.get("c_free_gb")), float(h.get("c_total_gb"))
            return f"{meter(100 - a / b * 100, 80, 100 - DISK_MIN_PCT)}sisa {a:.1f} dari {b:.0f} GB ({a / b * 100:.0f}%)"
        except (TypeError, ValueError, ZeroDivisionError):
            return "-"

    since = (f'sejak {fmt_local(c["on_since"])} ({fmt_dur(c["on_dur"])})' if c["online"] else f'terakhir terlihat {fmt_local(c["last_seen"])}')
    disks = "<br>".join(f"{e(dd.get('model'))}, {e(dd.get('type'))} {num(dd.get('size_gb'))} GB, {e(dd.get('health'))}"
                        for dd in inv.get("disks") or [])
    printers = "<br>".join(f"{e(p.get('name'))}{' <b>(default)</b>' if p.get('default') else ''}{' (jaringan)' if p.get('network') else ''}"
                           for p in inv.get("printers") or [])
    monitors = "<br>".join(f"{e(m.get('maker'))} {e(m.get('name'))}, SN <span class=mono>{e(m.get('serial'))}</span>" for m in inv.get("monitors") or [])
    office = "<br>".join(f"{e(o.get('name'))} {e(o.get('version'))} {yesno(o.get('activated'))}" for o in inv.get("office") or [])
    ipflag = ""
    if c["expected_ip"]:
        ipflag = " " + (tag(f"seharusnya {c['expected_ip']}", "s1") if c["ip"] != c["expected_ip"] else tag("sesuai kunci", "ok"))
    other_macs = ", ".join(str(m) for m in net.get("all_macs") or [] if m != c["mac"])
    windows = (f"{e(inv.get('os_name'))} {e(inv.get('os_version'))} (build {e(inv.get('os_build'))}) {yesno(inv.get('win_activated'))}" if inv else "-")
    settings = f"""<form method="post" action="/role" class="set"><input type="hidden" name="mac" value="{e(c['mac'])}">
<label for="role">Jenis PC</label><select id="role" name="role">{role_options(c, ROLE_TEXT)}</select>
<label for="note">Catatan</label><input id="note" name="note" value="{e(c['note'])}" maxlength="100" placeholder="mis. Loket 1, Ruang Arsip">
<label for="eip">Kunci IP</label><input id="eip" class="mono" name="expected_ip" value="{e(c['expected_ip'])}" placeholder="kosong = tidak dikunci">
<span></span><div><button class="go">Simpan</button><button name="expected_ip_now" value="1">Kunci ke {e(c['ip'] or 'IP sekarang')}</button></div></form>"""
    health = kv([
        ("CPU", f"{meter(h.get('cpu_pct'))}{num(h.get('cpu_pct'))}%"),
        ("RAM terpakai", f"{meter(h.get('ram_pct'))}{num(h.get('ram_pct'))}% dari {num(h.get('ram_total_gb'), '{:.1f}')} GB"),
        ("Disk C:", disk_c()),
        ("User login", e(c['username'])),
        ("Boot terakhir", fmt_local(c['last_boot'])),
        ("Blue screen 7 hari", e(inv.get('bsod_7d', '-'))),
        ("Mati mendadak 7 hari", e(inv.get('unexpected_shutdown_7d', '-'))),
        ("Versi agent", e(c['agent_version'])),
    ])
    network = kv([
        ("IP", f"<span class=mono>{e(c['ip'])}</span>{ipflag}"),
        ("Subnet", f"<span class=mono>{e(net.get('subnet') or '-')}</span>"),
        ("Gateway", f"<span class=mono>{e(net.get('gateway') or '-')}</span>"),
        ("DNS", f"<span class=mono>{e(', '.join(str(x) for x in net.get('dns') or []) or '-')}</span>"),
        ("Koneksi", e(", ".join(str(x) for x in (net.get('type'), net.get('adapter')) if x))),
        ("DHCP", "ya" if net.get('dhcp') else ("tidak (IP statis)" if 'dhcp' in net else "-")),
        ("MAC lain di PC ini", f"<span class=mono>{e(other_macs or '-')}</span>"),
    ])
    inventory = kv([
        ("Merek / model", e(f"{inv.get('manufacturer') or ''} {inv.get('model') or ''}".strip())),
        ("Serial number", f"<span class=mono>{e(inv.get('serial') or '-')}</span>"), ("BIOS", e(inv.get('bios'))),
        ("CPU", e(inv.get('cpu'))), ("RAM", f"{num(inv.get('ram_gb'))} GB"), ("Disk", disks),
        ("Windows", windows), ("Windows diinstal", fmt_local(inv.get('os_install_date'), '%d-%m-%Y')),
        ("Office", office), ("Antivirus", av_text(inv)),
        ("Windows Update", fmt_local(inv.get('last_update'), '%d-%m-%Y') + (" " + tag("perlu restart", "s3") if inv.get('reboot_pending') else "")),
        ("Domain / workgroup", e(inv.get('domain'))), ("Printer", printers), ("Monitor", monitors),
    ])
    iprows = "".join(f"<tr><td>{fmt_local(r['ts'])}</td><td class=mono>{e(r['old_ip'] or '(pertama)')}</td><td class=mono>{e(r['new_ip'])}</td></tr>" for r in ips)
    evrows = "".join(f"<tr><td>{fmt_local(v['ts'])}</td><td>{event_tag(v['type'])}</td><td class=wrap>{e(v['detail'])}</td></tr>" for v in evs)
    role = tag(ROLE_TEXT.get(c["role"], c["role"]), "ok" if c["role"] == "pelayanan" else "s3")
    body = f"""<div class="head"><span class="p">{face(c, 54)}</span><h1>{e(c['hostname'] or mac)}</h1><span class="mono">{e(c['mac'])}</span>
<span>{state(c['online'])} {since}</span>{role}<span class="muted">{e(c['note'])}</span></div>
<div class="cols"><div class="stack">{panel("Masalah", probs, pad=True)}{command_panel(c, cmds, why)}{panel("Pengaturan PC ini", settings, pad=True)}
{panel("Kondisi terakhir", health, "dilaporkan " + fmt_local(h.get('at')))}</div>
<div class="stack">{panel("Jaringan", network)}{panel("Riwayat IP", history(("Waktu", "Dari", "Ke"), iprows, "Belum ada riwayat IP."))}</div>
{panel("Inventaris", inventory, "diperbarui " + fmt_local(c['inventory_at']))}</div>
<div class="cols">{panel("Riwayat nyala / mati", history(("Nyala", "Mati", "Durasi", "Cara mati"), "".join(srows), "Belum ada riwayat."))}
{panel("Kejadian", history(("Waktu", "Kejadian", "Keterangan"), evrows, "Belum ada kejadian."))}</div>"""
    return page(c["hostname"] or mac, body)


EVENT_CLASS = {"nyala": "ok", "mati": "s3", "pc-baru": "inf", "ganti-ip": "s2", "ganti-nama": "s2", "ganti-mac": "s2", "nama-ganda": "s1", "perintah": "inf"}


def event_tag(typ):
    return tag(typ, EVENT_CLASS.get(typ, "inf"))


def render_log(typ):
    with db() as c:
        close_stale(c, now_utc())
        types = [r["type"] for r in c.execute("SELECT DISTINCT type FROM events ORDER BY type")]
        sql = "SELECT ev.*, co.hostname FROM events ev LEFT JOIN computers co ON co.mac=ev.mac"
        args = ()
        if typ:
            sql += " WHERE ev.type=?"
            args = (typ,)
        evs = c.execute(sql + " ORDER BY ev.ts DESC, ev.id DESC LIMIT 500", args).fetchall()
    fl = seg([("/log", "Semua", not typ)] + [(f"/log?t={quote(t)}", t, t == typ) for t in types])
    rows = "".join(f"<tr><td>{fmt_local(v['ts'])}</td><td>{event_tag(v['type'])}</td><td>{pc_link(v)}</td>"
                   f"<td class=mono>{e(v['mac'])}</td><td class=wrap>{e(v['detail'])}</td></tr>" for v in evs)
    heads = [(t, "") for t in ("Waktu", "Kejadian", "Nama PC", "MAC", "Keterangan")]
    body = f"""<section class="panel list"><div class="in"><div class="bar"><h1>Log Kejadian</h1>{fl}<a class="btn sp" href="/export.csv">{icon("down")}Export riwayat nyala/mati (CSV)</a></div>
{grid(heads, rows, "Belum ada kejadian.")}
<div class="bar foot"><span>{len(evs)} kejadian</span><span class="sp">Menampilkan paling banyak 500 kejadian terbaru.</span></div></div></section>"""
    return page("Log", body, "/log")


def csv_text(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")   # ; supaya langsung rapi di Excel regional Indonesia
    w.writerow(header)
    w.writerows(rows)
    return "﻿" + buf.getvalue()


def export_sessions():
    with db() as c:
        close_stale(c, now_utc())
        rows = c.execute("""SELECT co.hostname, s.mac, co.role, co.note, s.start, s.end_ts, s.end_reason FROM sessions s
                            LEFT JOIN computers co ON co.mac=s.mac ORDER BY s.start DESC""").fetchall()
    now = now_utc()
    out = []
    for r in rows:
        st, en = parse(r["start"]), parse(r["end_ts"])
        out.append([r["hostname"], r["mac"], r["role"], r["note"], fmt_local(st), fmt_local(en) if en else "masih nyala",
                    f"{((en or now) - st).total_seconds() / 3600:.2f}".replace(".", ","), r["end_reason"] or ""])
    return csv_text(["nama_pc", "mac", "jenis", "catatan", "nyala", "mati", "durasi_jam", "cara_mati"], out)


def export_inventory():
    out = []
    for c in overview():
        inv, h = c["_inv"], c["_health"]
        out.append([c["hostname"], c["mac"], c["ip"], c["username"], c["role"], c["note"],
                    inv.get("manufacturer"), inv.get("model"), inv.get("serial"), inv.get("cpu"), inv.get("ram_gb"),
                    " | ".join(f"{d.get('type')} {d.get('size_gb')}GB {d.get('health')}" for d in inv.get("disks") or []),
                    h.get("c_free_gb"), inv.get("os_name"), inv.get("os_version"), inv.get("win_activated"),
                    " | ".join(f"{o.get('name')} ({o.get('activated')})" for o in inv.get("office") or []),
                    " | ".join(f"{a.get('name')} aktif={a.get('enabled')} update={a.get('uptodate')}" for a in inv.get("antivirus") or []),
                    fmt_local(inv.get("last_update"), "%d-%m-%Y"),
                    " | ".join(str(p.get("name", "")) for p in inv.get("printers") or []),
                    " | ".join(f"{m.get('maker')} {m.get('name')} SN {m.get('serial')}" for m in inv.get("monitors") or []),
                    "; ".join(t for _, t in c["problems"]), fmt_local(c["last_seen"])])
    return csv_text(["nama_pc", "mac", "ip", "user", "jenis", "catatan", "merek", "model", "serial", "cpu", "ram_gb", "disk",
                     "c_sisa_gb", "windows", "versi", "windows_aktif", "office", "antivirus", "update_terakhir", "printer",
                     "monitor", "masalah", "terakhir_terlihat"], out)


# =============================================================== HTTP (WSGI)
STATUS = {200: "200 OK", 303: "303 See Other", 400: "400 Bad Request", 401: "401 Unauthorized", 403: "403 Forbidden",
          404: "404 Not Found", 413: "413 Payload Too Large", 500: "500 Internal Server Error"}


def _resp(start_response, code, body, ctype="text/html; charset=utf-8", extra=None):
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = {"Content-Type": ctype, "Content-Length": str(len(data)), "Cache-Control": "no-store",
               "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", **(extra or {})}
    start_response(STATUS.get(code, f"{code} X"), list(headers.items()))
    return [data]


def _authorized(environ):
    if not ADMIN_PASS:
        return True
    h = environ.get("HTTP_AUTHORIZATION", "")
    if h.startswith("Basic "):
        try:
            _, _, pw = base64.b64decode(h[6:]).decode("utf-8").partition(":")
            return hmac.compare_digest(pw.encode(), ADMIN_PASS.encode())
        except (ValueError, UnicodeDecodeError):
            pass
    return False


def _json(start_response, code, obj):
    return _resp(start_response, code, json.dumps(obj, default=str), "application/json")


def app(environ, start_response):
    """Aplikasi WSGI utama (dijalankan oleh run_local.py)."""
    init_db()
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/") or "/"
    q = parse_qs(environ.get("QUERY_STRING", ""))

    def g(k):
        return q.get(k, [""])[0].strip()

    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > 512 * 1024:
        return _resp(start_response, 413, "Terlalu besar")

    # ---- API untuk agent (pakai token, tanpa password dashboard)
    if path in ("/api/report", "/api/command") and method == "POST":
        raw = environ["wsgi.input"].read(length) if length else b""
        tok = environ.get("HTTP_X_TOKEN", "")
        if not hmac.compare_digest(tok.encode(), TOKEN.encode()):
            return _json(start_response, 401, {"ok": False, "error": "token salah"})
        try:
            handler = handle_report if path == "/api/report" else handle_command
            return _json(start_response, 200, handler(json.loads(raw.decode("utf-8-sig"))))
        except (ValueError, KeyError, TypeError, AttributeError) as ex:
            return _json(start_response, 400, {"ok": False, "error": str(ex)})
    if path == "/api/ping":
        return _json(start_response, 200, {"ok": True, "app": APP, "version": VERSION})

    # ---- dashboard (pakai password admin bila diset)
    if not _authorized(environ):
        return _resp(start_response, 401, "Perlu login", extra={"WWW-Authenticate": 'Basic realm="LOG-ROK", charset="UTF-8"'})
    try:
        if method == "POST" and path == "/role":
            raw = environ["wsgi.input"].read(length) if length else b""
            update_settings(parse_qs(raw.decode("utf-8"), keep_blank_values=True))
            back = environ.get("HTTP_REFERER") or "/"
            return _resp(start_response, 303, "", extra={"Location": back})
        if method == "POST" and path in ("/perintah", "/perintah/batal"):
            raw = environ["wsgi.input"].read(length) if length else b""
            return post_command(start_response, path, {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()})
        if method != "GET":
            return _resp(start_response, 404, "Tidak ditemukan")
        if path == "/nyala" or (path == "/" and (g("f") or g("q") or g("p"))):   # bentuk kedua: bookmark versi lama
            return _resp(start_response, 200, render_power(g("f"), g("q"), g("p")))
        if path == "/":
            return _resp(start_response, 200, asset("dashboard.html"))
        if path == "/sofia-sans.woff2":
            return _resp(start_response, 200, asset("sofia-sans.woff2"), "font/woff2", {"Cache-Control": "private, max-age=604800"})
        if path in ("/orang.js", "/peta.js"):
            return _resp(start_response, 200, asset(path[1:]), "text/javascript; charset=utf-8")
        if path == "/peta.jpg":
            return _resp(start_response, 200, asset("peta.jpg"), "image/jpeg", {"Cache-Control": "private, max-age=86400"})
        if path == "/api/peta":
            return _json(start_response, 200, map_data())
        if path == "/masalah":
            return _resp(start_response, 200, render_problems(g("q")))
        if path == "/inventaris":
            return _resp(start_response, 200, render_inventory(g("f"), g("q"), g("p")))
        if path == "/log":
            return _resp(start_response, 200, render_log(g("t")))
        if path == "/perintah":
            out = render_command(g("mac"), g("k"))
            return _resp(start_response, 200, out) if out else _resp(start_response, 404, "PC tidak ditemukan")
        if path.startswith("/pc/"):
            out = render_pc(path[4:])
            return _resp(start_response, 200, out) if out else _resp(start_response, 404, "PC tidak ditemukan")
        if path == "/export.csv":
            return _resp(start_response, 200, export_sessions(), "text/csv; charset=utf-8",
                         {"Content-Disposition": "attachment; filename=logrok-riwayat-nyala-mati.csv"})
        if path == "/inventaris.csv":
            return _resp(start_response, 200, export_inventory(), "text/csv; charset=utf-8",
                         {"Content-Disposition": "attachment; filename=logrok-inventaris.csv"})
        if path == "/api/computers":
            return _json(start_response, 200, [{k: v for k, v in c.items() if not k.startswith("_")} for c in overview()])
    except Exception as ex:  # tampilkan error, jangan matikan server
        return _resp(start_response, 500, f"Error: {e(ex)}")
    return _resp(start_response, 404, "Tidak ditemukan")


def post_command(start_response, path, f):
    """Buat atau batalkan perintah. Kunci formulir mencegah situs lain mengirim perintah lewat browser petugas."""
    if not hmac.compare_digest(f.get("kunci", "").encode(), CSRF.encode()):
        return _resp(start_response, 403, "Formulir sudah kedaluwarsa. Kembali, muat ulang halaman, lalu coba lagi.")
    mac = f.get("mac", "")
    try:
        if path == "/perintah/batal":
            cid = f.get("id", "")
            cancel_command(mac, int(cid) if cid.isdecimal() else 0)
        else:
            mins = f.get("menit", "")
            create_command(mac, f.get("k", ""), f.get("petugas"), f.get("pesan"),
                           int(mins) if mins.isdecimal() else 0, f.get("diingatkan") == "1")
    except CommandError as ex:
        out = render_command(mac, f.get("k", ""), str(ex), f) if path == "/perintah" else None
        return _resp(start_response, 400, out or e(ex))
    return _resp(start_response, 303, "", extra={"Location": "/pc/" + quote(mac)})


def update_settings(f):
    def g(k):
        return f.get(k, [None])[0]
    mac, role = g("mac") or "", g("role")
    with db() as c:
        comp = c.execute("SELECT * FROM computers WHERE mac=?", (mac,)).fetchone()
        if not comp:
            return
        if role in ROLE_TEXT and role != comp["role"]:
            c.execute("UPDATE computers SET role=? WHERE mac=?", (role, mac))
            add_event(c, mac, now_utc(), "ubah-jenis", ROLE_TEXT[role])
        if g("note") is not None:
            c.execute("UPDATE computers SET note=? WHERE mac=?", (g("note")[:100], mac))
        exp = comp["ip"] if g("expected_ip_now") else g("expected_ip")
        if exp is not None and exp.strip() != (comp["expected_ip"] or ""):
            exp = exp.strip()[:64]
            c.execute("UPDATE computers SET expected_ip=? WHERE mac=?", (exp, mac))
            add_event(c, mac, now_utc(), "kunci-ip", f"dikunci ke {exp}" if exp else "kunci IP dilepas")
