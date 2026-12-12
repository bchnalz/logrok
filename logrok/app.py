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
import gzip
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote

APP = "LOG-ROK"
APP_LONG = "LOG Rekam Operasional Komputer"
VERSION = "1.9"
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
CPU_HI_PCT = 85          # CPU rata-rata segini atau lebih ...
CPU_HI_MIN = 30          # ... selama sekian menit = "CPU tinggi terus"
CPU_SAMPLE_DAYS = 8      # contoh per laporan (5 menit) disimpan sekian hari, ringkasan per jam 31 hari
CPU_HOUR_DAYS = 31
CRASH_MIN = 5            # satu aplikasi crash / tidak merespons sebanyak ini dalam 7 hari = masalah
REL_TEXT = {"crash": "Aplikasi crash", "hang": "Tidak merespons", "update": "Update gagal"}
OUTAGE_MAX = timedelta(hours=1)   # server mati paling lama segini: sesi PC diteruskan, tidak dianggap mati
CMD_AGENT = (1, 1)       # versi agent minimal yang mengerti perintah
UPD_AGENT = (1, 4)       # versi agent minimal yang bisa memperbarui diri
RELEASE = os.environ.get("LOGROK_RELEASE", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rilis", "agent.json"))
CMD_WAIT_MIN = 15        # perintah yang tidak diambil agent selama ini = kedaluwarsa
CMD_DELAYS = (5, 10, 15)  # pilihan hitung mundur restart (menit); agent juga menolak nilai di luar 5-15
CSRF = secrets.token_urlsafe(24)   # kunci formulir perintah; baru setiap server dinyalakan

_lock = threading.RLock()   # SQLite: satu penulis pada satu waktu
_ready = False
_watch = False   # True bila watch_server() berjalan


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
CREATE INDEX IF NOT EXISTS ix_cmd_mac ON commands(mac, status);
CREATE TABLE IF NOT EXISTS server_state (
    k TEXT PRIMARY KEY,
    v TEXT
);
CREATE TABLE IF NOT EXISTS net_daily (
    mac TEXT NOT NULL,
    day TEXT NOT NULL,
    rx  BIGINT DEFAULT 0,
    tx  BIGINT DEFAULT 0,
    PRIMARY KEY (mac, day)
);
CREATE TABLE IF NOT EXISTS usb_devices (
    serial     TEXT PRIMARY KEY,
    model      TEXT,
    size_gb    REAL,
    first_seen TEXT,
    last_seen  TEXT,
    last_mac   TEXT,
    known      INTEGER DEFAULT 0,
    label      TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tickets (
    id       {ID},
    mac      TEXT NOT NULL,
    ts       TEXT NOT NULL,
    username TEXT,
    contact  TEXT,
    text     TEXT NOT NULL,
    status   TEXT NOT NULL,
    officer  TEXT DEFAULT '',
    note     TEXT DEFAULT '',
    updated  TEXT
);
CREATE INDEX IF NOT EXISTS ix_ticket_st ON tickets(status, ts);
CREATE TABLE IF NOT EXISTS actions (
    id      {ID},
    mac     TEXT DEFAULT '',
    ts      TEXT NOT NULL,
    officer TEXT NOT NULL,
    kind    TEXT NOT NULL,
    text    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_act_ts ON actions(ts);
CREATE TABLE IF NOT EXISTS cpu_samples (
    mac TEXT NOT NULL,
    ts  TEXT NOT NULL,
    pct REAL,
    top TEXT
);
CREATE INDEX IF NOT EXISTS ix_cpu_mac ON cpu_samples(mac, ts);
CREATE INDEX IF NOT EXISTS ix_cpu_ts ON cpu_samples(ts);
CREATE TABLE IF NOT EXISTS cpu_hourly (
    mac   TEXT NOT NULL,
    hour  TEXT NOT NULL,
    total REAL DEFAULT 0,
    n     INTEGER DEFAULT 0,
    mx    REAL DEFAULT 0,
    PRIMARY KEY (mac, hour)
);
CREATE TABLE IF NOT EXISTS print_jobs (
    id       {ID},
    mac      TEXT NOT NULL,
    ts       TEXT NOT NULL,
    src      TEXT DEFAULT '',
    username TEXT DEFAULT '',
    printer  TEXT DEFAULT '',
    pages    INTEGER DEFAULT 0,
    copies   INTEGER DEFAULT 1,
    color    INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_print_ts ON print_jobs(ts);
CREATE INDEX IF NOT EXISTS ix_print_mac ON print_jobs(mac, ts);
CREATE TABLE IF NOT EXISTS users (
    id       {ID},
    username TEXT NOT NULL UNIQUE,
    name     TEXT NOT NULL,
    role     TEXT NOT NULL DEFAULT 'petugas',
    pw       TEXT NOT NULL,
    active   INTEGER NOT NULL DEFAULT 1,
    created  TEXT,
    updated  TEXT
);
CREATE TABLE IF NOT EXISTS user_log (
    id       {ID},
    ts       TEXT NOT NULL,
    username TEXT NOT NULL,
    act      TEXT NOT NULL,
    detail   TEXT DEFAULT '',
    ip       TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_ulog_ts ON user_log(ts);
CREATE INDEX IF NOT EXISTS ix_ulog_user ON user_log(username, ts)
"""
# Kolom yang ditambahkan setelah versi pertama: (tabel, kolom, tipe)
COLUMNS = [("commands", "args", "TEXT"), ("computers", "extra", "TEXT")]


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
        for table, col, typ in COLUMNS:
            if c.pg:
                c.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {typ}")
            elif col not in [r["name"] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    _ready = True


def get_state(c, prefix):
    """Pengaturan yang disimpan di server_state, tanpa awalan kuncinya."""
    return {r["k"][len(prefix):]: r["v"] for r in c.execute("SELECT k, v FROM server_state WHERE k LIKE ?", (prefix + "%",)).fetchall()}


def put_state(c, k, v):
    c.execute("INSERT INTO server_state(k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def extra_of(comp):
    return jload(comp.get("extra") if isinstance(comp, dict) else comp["extra"])


def set_extra(c, mac, change):
    """Ubah kolom extra (JSON) sebuah PC: change(dict) mengubah isinya."""
    r = c.execute("SELECT extra FROM computers WHERE mac=?", (mac,)).fetchone()
    if not r:
        return
    x = jload(r["extra"])
    change(x)
    c.execute("UPDATE computers SET extra=? WHERE mac=?", (json.dumps(x), mac))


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
        c.execute("DELETE FROM cpu_samples WHERE ts < ?", (iso(now - timedelta(days=CPU_SAMPLE_DAYS)),))
        c.execute("DELETE FROM cpu_hourly WHERE hour < ?", ((now - timedelta(days=CPU_HOUR_DAYS)).astimezone(TZ).strftime("%Y-%m-%d %H"),))
        c.execute("DELETE FROM print_jobs WHERE ts < ?", (iso(now - timedelta(days=session_days)),))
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
        ts = re.sub(r"T(\d{2})\.(\d{2})\.(\d{2})", r"T\1:\2:\3", ts)   # agent 1.7 di Windows berpemisah jam titik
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


def jlist(s):
    """Daftar dari teks JSON; [] bila kosong atau bukan daftar."""
    try:
        v = json.loads(s) if s else []
    except ValueError:
        return []
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def jload(s):
    try:
        v = json.loads(s) if s else {}
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def add_event(c, mac, ts, typ, detail=""):
    c.execute("INSERT INTO events(mac, ts, type, detail) VALUES (?,?,?,?)",
              (mac, iso(ts) if isinstance(ts, datetime) else ts, typ, detail))


LOST = "hilang kabar (mati paksa / listrik / sleep / jaringan putus)"


def server_outage(c, now):
    """Catat bahwa server hidup, dan kembalikan (mulai, selesai) gangguan server terakhir, atau None.

    Celah lebih dari 1 menit di antara dua catatan berarti server mati atau PC server tidur.
    """
    if not _watch:
        return None
    st = {r["k"]: parse(r["v"]) for r in c.execute("SELECT k, v FROM server_state WHERE k IN ('alive','down_from','down_to')").fetchall()}
    alive, start, end = st.get("alive"), st.get("down_from"), st.get("down_to")
    new = {}
    if alive and now - alive > timedelta(minutes=1):
        # Mati lagi sebelum semua PC sempat melapor: hitung sebagai satu gangguan
        joined = start and end and alive < end + timedelta(minutes=OFFLINE_MIN) and now - start <= OUTAGE_MAX
        start, end = (start if joined else alive), now
        if now - start > OUTAGE_MAX:
            start = end = None
        new = {"down_from": start, "down_to": end}
    if not alive or abs(now - alive) >= timedelta(seconds=15):
        new["alive"] = now
    for k, v in new.items():
        c.execute("INSERT INTO server_state(k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, iso(v)))
    return (start, end) if start and end else None


def watch_server():
    """Catat tiap 20 detik bahwa server hidup. Dipanggil sekali oleh run_local.py."""
    global _watch
    _watch = True

    def loop():
        n = 0
        while True:
            try:
                with db() as c:
                    server_outage(c, now_utc())
            except Exception as ex:   # mis. disk penuh: coba lagi nanti, server tetap melayani
                print("Catatan server gagal disimpan:", ex, file=sys.stderr)
            n += 1
            if n % 3 == 0:   # tiap menit
                try:
                    check_alerts()
                except Exception as ex:
                    print("Pemberitahuan gagal:", ex, file=sys.stderr)
            time.sleep(20)
    threading.Thread(target=loop, daemon=True).start()


def close_stale(c, now):
    """Tutup sesi yang heartbeat-nya sudah lewat batas (PC mati tanpa sempat lapor).

    Sesudah gangguan server, PC yang masih nyala saat server mati diberi waktu OFFLINE_MIN untuk melapor lagi.
    """
    limit, grace = now - timedelta(minutes=OFFLINE_MIN), timedelta(minutes=OFFLINE_MIN)
    out = server_outage(c, now)
    if out and now < out[1] + grace:
        limit = min(limit, out[0] - grace)
    limit = iso(limit)
    for r in c.execute("SELECT id, mac, last_seen FROM sessions WHERE end_ts IS NULL AND last_seen < ?", (limit,)).fetchall():
        c.execute("UPDATE sessions SET end_ts=?, end_reason='timeout' WHERE id=?", (r["last_seen"], r["id"]))
        add_event(c, r["mac"], r["last_seen"], "mati", LOST)


def parse_log(raw, now):
    """Catatan waktu nyala dari agent: "mulai terakhir boot dimatikan;..." (mulai & terakhir = detik yang lalu, boot = epoch)."""
    out = []
    for part in str(raw or "")[:20000].split(";"):
        m = re.fullmatch(r"([0-9]{1,7}) ([0-9]{1,7}) ([0-9]{1,10}) ([01])", part)
        if not m:
            continue
        a, b, boot, off = (int(x) for x in m.groups())
        if b <= a <= 60 * 86400:
            out.append((now - timedelta(seconds=a), now - timedelta(seconds=b),
                        min(now, datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=boot)), off == 1))
    return sorted(out)


def merge_log(c, mac, segs, now, event):
    """Betulkan riwayat dengan catatan PC sendiri, bila server sempat tidak menerima kabar (server atau jaringan mati).

    Sesi yang telanjur dianggap mati dibuka lagi, dan masa nyala yang tidak pernah terlihat server ditambahkan.
    """
    def latest():
        return c.execute("SELECT * FROM sessions WHERE mac=? ORDER BY id DESC LIMIT 1", (mac,)).fetchone()

    def close(s, at, why):
        c.execute("UPDATE sessions SET end_ts=?, last_seen=?, end_reason=? WHERE id=?", (iso(at), iso(at), why, s["id"]))
        add_event(c, mac, at, "mati", {"shutdown": "shutdown normal", "restart": "restart", "timeout": LOST}[why])

    grace, slack = timedelta(minutes=OFFLINE_MIN), timedelta(minutes=2)
    s = latest()
    if not s or not segs or (s["end_ts"] is None and parse(s["last_seen"]) >= now - grace and not any(x[3] for x in segs)):
        return
    for i, (start, end, boot, off) in enumerate(segs):
        s = latest()
        seen = parse(s["end_ts"] or s["last_seen"])
        live = i == len(segs) - 1 and now - end <= grace   # masa nyala yang sedang berjalan, diteruskan handle_report
        same = bool(s["boot_time"]) and abs(parse(s["boot_time"]) - boot) <= slack
        if end <= seen:
            # Sudah diketahui server, kecuali PC dimatikan beberapa detik sesudah laporan terakhirnya
            if not (off and same and s["end_reason"] in (None, "timeout") and end >= max(parse(s["start"]), seen - slack)):
                continue
            end = seen
        if s["end_reason"] in (None, "timeout") and same and start <= seen + slack:
            if s["end_ts"]:
                c.execute("DELETE FROM events WHERE mac=? AND type='mati' AND ts=? AND detail=?", (mac, s["end_ts"], LOST))
            c.execute("UPDATE sessions SET end_ts=NULL, end_reason=NULL, last_seen=? WHERE id=?", (iso(end), s["id"]))
        else:
            if s["end_ts"] is None:
                close(s, seen, "restart" if not same and timedelta(0) <= boot - seen <= grace else "timeout")
            if live and end - start < slack:
                return   # baru saja nyala: handle_report membuat sesinya
            begin = boot if boot > seen else max(start, seen)
            c.execute("INSERT INTO sessions(mac, start, last_seen, boot_time) VALUES (?,?,?,?)", (mac, iso(begin), iso(end), iso(boot)))
            add_event(c, mac, begin, "nyala", "dari catatan PC, saat itu tidak terhubung ke server")
        if off and not (live and event == "shutdown"):
            close(latest(), end, "shutdown")
        elif not live:
            nxt = segs[i + 1] if i + 1 < len(segs) else None
            close(latest(), end, "restart" if nxt and abs(nxt[2] - boot) > slack and nxt[2] - end <= grace else "timeout")


def migrate_mac(c, old, new, now):
    for t in ("sessions", "events", "ip_history", "commands", "net_daily", "tickets", "actions"):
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
    trial = data.get("verify") is True   # versi baru sedang dicoba agent lama, belum dipasang
    version = None if trial else data.get("agent_version")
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
                      (mac, hostname, ip, data.get("os"), data.get("user"), version, iso(now), iso(now), iso(boot)))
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
            if extra_of(comp).get("nama_baru") and extra_of(comp)["nama_baru"].upper() == hostname.upper():
                set_extra(c, mac, lambda x: (x.pop("nama_baru", None), x.pop("nama_at", None)))
            if ip and comp["ip"] and ip != comp["ip"]:
                add_event(c, mac, now, "ganti-ip", f"{comp['ip']} -> {ip}")
                c.execute("INSERT INTO ip_history(mac, ts, old_ip, new_ip) VALUES (?,?,?,?)", (mac, iso(now), comp["ip"], ip))
            c.execute("""UPDATE computers SET hostname=?, ip=?, os=COALESCE(?, os), username=COALESCE(?, username),
                         agent_version=COALESCE(?, agent_version), last_seen=?, last_boot=COALESCE(?, last_boot) WHERE mac=?""",
                      (hostname or comp["hostname"], ip or comp["ip"], data.get("os"), data.get("user"),
                       version, iso(now), iso(boot), mac))
            if version and comp["agent_version"] and version != comp["agent_version"]:
                add_event(c, mac, now, "update-agent", f"{comp['agent_version']} -> {str(version)[:20]}")

        finish_restart(c, mac, boot, now)

        if health or net:
            h = dict(health or {})
            if net:
                h["net"] = net
            for k, typ in (("ping", dict), ("conn", list), ("usb", list)):   # agent 1.5
                if isinstance(data.get(k), typ):
                    h[k] = data[k][:20] if typ is list else dict(list(data[k].items())[:8])
            h["at"] = iso(now)
            if data.get("update_error"):
                h["upd"] = str(data["update_error"])[:300]
            c.execute("UPDATE computers SET health=? WHERE mac=?", (json.dumps(h), mac))
        if inv:
            if comp and comp["inventory"]:
                check_parts(c, mac, jload(comp["inventory"]), inv, now)
            c.execute("UPDATE computers SET inventory=?, inventory_at=? WHERE mac=?", (json.dumps(inv), iso(now), mac))
        take_extras(c, mac, comp, data, health, now)

        merge_log(c, mac, parse_log(data.get("log"), now), now, event)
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
            return {"ok": True, "mac": mac, "log": True}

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
        out = {"ok": True, "mac": mac, "need_inventory": need_inv, "log": True}   # log: catatan PC sudah disimpan
        if event == "heartbeat" and can_command(version):
            if ver(version) >= NEW_AGENT:
                schedule_shutdown(c, mac, now)
            cmd = take_command(c, mac, now)
            if cmd:
                out["command"] = cmd
        if ver(version) >= NEW_AGENT:
            out["cfg"] = agent_cfg(c, mac)
        if event == "heartbeat" and version:
            offer = update_offer(c, mac, version)
            if offer:
                out["agent"] = offer
    return out


# =============================================================== data tambahan dari agent 1.5
NEW_AGENT = (1, 5)       # versi agent minimal untuk tindakan jarak jauh dan data jaringan/keamanan
OLD_BANNED = "KMSpico, KMSAuto, AutoKMS, uTorrent, BitTorrent, TeamViewer, AnyDesk, RustDesk, UltraViewer"
# Kelompok aplikasi yang dideteksi dari daftar aplikasi terpasang (nama dan penerbit).
# kunci -> (judul, kata kunci awal, dihitung sebagai masalah "1"/"0", tingkat masalah)
APP_GROUPS = {
    "remote": ("Remote desktop", "TeamViewer, AnyDesk, RustDesk, UltraViewer, Chrome Remote Desktop, Splashtop, Supremo, AeroAdmin, "
               "Radmin, RemotePC, LogMeIn, ToDesk, Parsec", "0", 2),
    "bajakan": ("Aktivator / crack", "KMSpico, KMSAuto, AutoKMS, KMS Tools, KMS_VL_ALL, AAct, Microsoft Toolkit, Re-Loader, HWIDGen, "
                "Windows Loader, AutoPico, crack, keygen, RePack, KpoJIuK, elchupacabra, Diakov", "1", 2),
    "game": ("Game", "Steam, Epic Games, Riot Client, Riot Vanguard, Valorant, League of Legends, Garena, Roblox, Minecraft, PUBG, "
             "Genshin, Free Fire, Mobile Legends, Point Blank, Counter-Strike, Dota 2, BlueStacks, LDPlayer, NoxPlayer, MEmu, GameLoop, "
             "Plants vs. Zombies, Zuma, Valve Corporation, Mojang, Moonton, miHoYo, HoYoverse", "1", 3),
    "torrent": ("Torrent", "uTorrent, BitTorrent, qBittorrent, BitComet, Vuze, Deluge, Tixati, FrostWire", "1", 2),
    "berbayar": ("Berbayar, cek lisensi", "Adobe Photoshop, Adobe Illustrator, Adobe Premiere, Adobe After Effects, Adobe InDesign, "
                 "Adobe Lightroom, Adobe Acrobat Pro, Adobe Acrobat Standard, CorelDRAW, AutoCAD, SketchUp, Internet Download Manager, "
                 "Nitro Pro, Foxit PDF Editor, Wondershare, IBM SPSS, Camtasia, WinRAR", "0", 3),
    "lainnya": ("Lainnya", "", "1", 2),
}
# Pengaturan petugas (server_state "set_..."): nama -> (label, nilai awal)
SETTINGS = {
    "ping": ("Alamat yang dipantau", ""),
    "inet": ("Alamat cek internet", ""),
    "usb": ("Blokir flashdisk", "tidak"),
    "usb_beritahu": ("Beritahu flashdisk baru", "1"),
    "terlarang": ("Aplikasi terlarang (lama)", OLD_BANNED),   # daftar tunggal sebelum ada kelompok; dipakai sekali untuk mengisi "Lainnya"
    "lapor": ("Ikon Lapor ke IT", "1"),
    "kms_resmi": ("Server KMS resmi", ""),
    "jadwal": ("Matikan otomatis", "0"),
    "tamu": ("Akses tamu", "1"),
    "jadwal_jam": ("Jam matikan", "21:00"),
    "jadwal_kecuali": ("Kecuali ruangan", ""),
    "tg_token": ("Token bot Telegram", ""),
    "tg_chat": ("Chat ID Telegram", ""),
    "tg_jenis": ("Jenis pemberitahuan", "mati,disk,av,usb,bentrok,komponen,terlarang,tiket"),
}
for _k, (_t, _w, _m, _sev) in APP_GROUPS.items():
    SETTINGS["app_" + _k] = (_t, _w)
    SETTINGS["app_" + _k + "_m"] = (_t + ": dihitung masalah", _m)
USB_MODES = {"tidak": "Tidak diblokir", "pelayanan": "Blokir di PC pelayanan", "semua": "Blokir di semua PC"}
USB_PC = {"ikut": "Ikuti pengaturan umum", "blokir": "Selalu blokir", "izinkan": "Selalu izinkan"}
TICKET_STATUS = {"baru": "Baru", "proses": "Ditangani", "selesai": "Selesai"}


def settings(c):
    st = get_state(c, "set_")
    out = {k: st.get(k, v[1]) if st.get(k) is not None else v[1] for k, v in SETTINGS.items()}
    if st.get("app_lainnya") is None and st.get("terlarang"):
        # Daftar tunggal lama: kata kunci yang tidak ada di kelompok mana pun pindah ke "Lainnya"
        known = {w.lower() for k, g in APP_GROUPS.items() for w in banned_list(g[1])} | {w.lower() for w in banned_list(OLD_BANNED)}
        out["app_lainnya"] = ", ".join(w for w in banned_list(st["terlarang"]) if w.lower() not in known)
    return out


def ping_targets(s):
    out = []
    for t in re.split(r"[\s,;]+", s.get("ping", "")):
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,62}", t) and t not in out:
            out.append(t)
    return out[:5]


def inet_target(s):
    """Alamat yang di-ping untuk menandai PC terhubung ke internet (mis. 8.8.8.8), atau ""."""
    t = (s.get("inet") or "").strip()
    return t if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,62}", t) else ""


def room(hostname):
    """Ruangan ditebak dari nama PC: FARMASI-037 -> FARMASI, IT-TRAINER-0932 -> IT-TRAINER."""
    h = str(hostname or "").upper().strip()
    return re.sub(r"[-_ ]?\d+$", "", h) or h or "-"


def usb_blocked(s, comp):
    mode = extra_of(comp).get("usb", "ikut")
    if mode in ("blokir", "izinkan"):
        return mode == "blokir"
    return s["usb"] == "semua" or (s["usb"] == "pelayanan" and comp["role"] == "pelayanan")


def agent_cfg(c, mac):
    """Pengaturan yang diterapkan agent 1.5 sendiri: alamat yang di-ping, blokir flashdisk, ikon Lapor ke IT."""
    s = settings(c)
    comp = c.execute("SELECT * FROM computers WHERE mac=?", (mac,)).fetchone()
    idn = identity(c)
    pings = ping_targets(s)
    if inet_target(s) and inet_target(s) not in pings:
        pings.append(inet_target(s))
    return {"ping": pings, "usb_block": bool(comp) and usb_blocked(s, comp), "lapor": s["lapor"] == "1",
            "org": idn["org"], "unit": idn["unit"]}


def _num(v, cast=float):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return None


def check_parts(c, mac, old, new, now):
    """Komponen berkurang (RAM, disk, monitor) dibanding inventaris sebelumnya: dicatat sampai petugas menandai sudah dicek."""
    found = []
    a, b = _num(old.get("ram_gb")), _num(new.get("ram_gb"))
    if a and b is not None and b < a:
        found.append(f"RAM berkurang {a:.0f} GB -> {b:.0f} GB")

    def names(inv, key, fields):
        return sorted(" ".join(str(x.get(f) or "") for f in fields).strip() for x in inv.get(key) or [] if isinstance(x, dict))
    for key, fields, label in (("disks", ("model", "size_gb"), "Disk"), ("monitors", ("name", "serial"), "Monitor")):
        before, after = names(old, key, fields), names(new, key, fields)
        if old.get(key) is not None and new.get(key) is not None:
            gone = [x for x in before if x not in after]
            if gone and len(after) < len(before):
                found.append(f"{label} hilang: {', '.join(gone)}")
    if not found:
        return
    text = "; ".join(found)
    add_event(c, mac, now, "komponen", text)
    set_extra(c, mac, lambda x: x.setdefault("komp", []).append({"at": iso(now), "text": text}))
    notify(c, "komponen", f"komp:{mac}:{iso(now)}", f"Komponen berkurang di {pc_name(c, mac)}: {text}")


def pc_name(c, mac):
    r = c.execute("SELECT hostname FROM computers WHERE mac=?", (mac,)).fetchone()
    return (r and r["hostname"]) or mac


def take_extras(c, mac, comp, data, health, now):
    """Data agent 1.5: pemakaian jaringan, flashdisk, dan laporan pengguna (Lapor ke IT). Agent 1.6: CPU rata-rata dan catatan cetak."""
    cpu = _num((health or {}).get("cpu_pct")) if isinstance(health, dict) else None
    if comp and cpu is not None and data.get("event") == "heartbeat":
        record_cpu(c, mac, cpu, health.get("cpu_top"), now)
    record_prints(c, mac, data.get("prints"), now)
    net = data.get("net") if isinstance(data.get("net"), dict) else {}
    st = net.get("stats") if isinstance(net.get("stats"), dict) else None
    if st and comp:
        old = (jload(comp["health"]).get("net") or {}).get("stats") or {}
        day = now.astimezone(TZ).strftime("%Y-%m-%d")
        add = []
        for k in ("rx", "tx"):
            cur_v, prev = _num(st.get(k), int), _num(old.get(k), int)
            if cur_v is None or cur_v < 0:
                add.append(0)
                continue
            # Penghitung kartu jaringan mulai dari 0 lagi saat PC restart atau kartu dinonaktifkan
            delta = cur_v - prev if prev is not None and cur_v >= prev and old.get("boot") == st.get("boot") else cur_v
            add.append(min(delta, 2 * 10 ** 12))
        if any(add):
            c.execute("""INSERT INTO net_daily(mac, day, rx, tx) VALUES (?,?,?,?)
                         ON CONFLICT(mac, day) DO UPDATE SET rx=net_daily.rx+excluded.rx, tx=net_daily.tx+excluded.tx""",
                      (mac, day, add[0], add[1]))
    s = None
    for u in (data.get("usb") if isinstance(data.get("usb"), list) else [])[:10]:
        if not isinstance(u, dict):
            continue
        serial = " ".join(str(u.get("serial") or "").split())[:100]
        model = " ".join(str(u.get("model") or "").split())[:100]
        key = serial or ("tanpa-serial:" + model)
        row = c.execute("SELECT * FROM usb_devices WHERE serial=?", (key,)).fetchone()
        if not row:
            c.execute("INSERT INTO usb_devices(serial, model, size_gb, first_seen, last_seen, last_mac) VALUES (?,?,?,?,?,?)",
                      (key, model, _num(u.get("size_gb")), iso(now), iso(now), mac))
        else:
            c.execute("UPDATE usb_devices SET last_seen=?, last_mac=?, model=? WHERE serial=?", (iso(now), mac, model or row["model"], key))
        seen = (jload(comp["health"]).get("usb") if comp else None) or []
        if not any(isinstance(x, dict) and (x.get("serial") or "") == serial and (x.get("model") or "") == model for x in seen):
            size = _num(u.get("size_gb"))
            add_event(c, mac, now, "flashdisk", f"{model or 'Flashdisk'}{f' {size:.0f} GB' if size else ''}, serial {serial or '-'}")
            s = s or settings(c)
            if s["usb_beritahu"] == "1" and not (row and row["known"]):
                notify(c, "usb", f"usb:{mac}:{key}:{iso(now)}", f"Flashdisk tak dikenal di {pc_name(c, mac)}: {model or '?'} (serial {serial or '-'})")
    for t in (data.get("tickets") if isinstance(data.get("tickets"), list) else [])[:5]:
        if not isinstance(t, dict) or not str(t.get("text") or "").strip():
            continue
        text = str(t["text"]).strip()[:1000]
        user, contact = str(t.get("user") or "")[:80], " ".join(str(t.get("contact") or "").split())[:80]
        c.execute("INSERT INTO tickets(mac, ts, username, contact, text, status, updated) VALUES (?,?,?,?,?,'baru',?)",
                  (mac, iso(now), user, contact, text, iso(now)))
        add_event(c, mac, now, "tiket", text[:200])
        notify(c, "tiket", f"tiket:{mac}:{iso(now)}:{hash(text)}",
               f"Lapor ke IT dari {pc_name(c, mac)} ({user or '-'}{', ' + contact if contact else ''}):\n{text[:500]}")


def record_cpu(c, mac, pct, top, now):
    """Simpan CPU per laporan dan per jam, lalu tandai bila rata-rata 30 menit terakhir terus tinggi."""
    pct = max(0.0, min(100.0, pct))
    tops = [{"n": " ".join(str(t.get("n")).split())[:40], "p": _num(t.get("p"))}
            for t in (top if isinstance(top, list) else [])[:3] if isinstance(t, dict) and t.get("n")]
    c.execute("INSERT INTO cpu_samples(mac, ts, pct, top) VALUES (?,?,?,?)", (mac, iso(now), pct, json.dumps(tops) if tops else None))
    c.execute("""INSERT INTO cpu_hourly(mac, hour, total, n, mx) VALUES (?,?,?,1,?)
                 ON CONFLICT(mac, hour) DO UPDATE SET total=cpu_hourly.total+excluded.total, n=cpu_hourly.n+1,
                 mx=CASE WHEN excluded.mx > cpu_hourly.mx THEN excluded.mx ELSE cpu_hourly.mx END""",
              (mac, now.astimezone(TZ).strftime("%Y-%m-%d %H"), pct, pct))
    rows = c.execute("SELECT pct, top FROM cpu_samples WHERE mac=? AND ts>=?", (mac, iso(now - timedelta(minutes=CPU_HI_MIN + 2)))).fetchall()
    avg = sum(r["pct"] or 0 for r in rows) / len(rows)
    hi = len(rows) >= 5 and avg >= CPU_HI_PCT
    names = {}
    for r in rows:
        for t in jlist(r["top"]):
            names[t["n"]] = names.get(t["n"], 0) + (t.get("p") or 0)
    top3 = [n for n, _ in sorted(names.items(), key=lambda x: -x[1])[:3]]

    def change(x):
        if hi:
            if not x.get("cpu_hi"):
                add_event(c, mac, now, "cpu", f"CPU tinggi terus: rata-rata {avg:.0f}% selama {CPU_HI_MIN} menit" + (f" ({', '.join(top3)})" if top3 else ""))
            x["cpu_hi"] = {"at": iso(now), "avg": round(avg), "top": top3}
        else:
            x.pop("cpu_hi", None)
    set_extra(c, mac, change)


def record_prints(c, mac, jobs, now):
    """Catatan cetak dari agent 1.6: satu baris per dokumen, tanpa nama dokumen."""
    if not isinstance(jobs, list):
        return
    for j in jobs[:400]:
        if not isinstance(j, dict):
            continue
        t = _num(j.get("t"), int)
        if not t or t <= 0:
            continue
        ts = datetime.fromtimestamp(t, timezone.utc)
        if ts > now + timedelta(days=1):
            continue
        pages = max(0, min(_num(j.get("pg"), int) or 0, 10000))
        copies = max(1, min(_num(j.get("c"), int) or 1, 999))
        printer = " ".join(str(j.get("pr") or "").split())[:120]
        user = " ".join(str(j.get("u") or "").split())[:80]
        src = re.sub(r"[^A-Za-z0-9-]", "", str(j.get("pc") or ""))[:15].upper()
        if c.execute("SELECT 1 FROM print_jobs WHERE mac=? AND ts=? AND printer=? AND pages=? AND username=?",
                     (mac, iso(ts), printer, pages, user)).fetchone():
            continue   # laporan yang dikirim ulang
        c.execute("INSERT INTO print_jobs(mac, ts, src, username, printer, pages, copies, color) VALUES (?,?,?,?,?,?,?,?)",
                  (mac, iso(ts), src, user, printer, pages, copies, 1 if j.get("col") else 0))


# =============================================================== pemberitahuan Telegram
# Server mengirim lewat api.telegram.org, jadi PC server perlu akses internet (proxy dari HTTPS_PROXY ikut dipakai).
# Belum dipakai: ubah ke True bila server sudah punya akses internet. Selama False, tidak ada yang dikirim dan panelnya disembunyikan.
TELEGRAM = False
TG_KINDS = {"mati": "PC pelayanan mati", "disk": "Disk C: hampir penuh / disk rusak", "av": "Antivirus mati",
            "usb": "Flashdisk tak dikenal", "bentrok": "IP bentrok", "komponen": "Komponen berkurang",
            "terlarang": "Aplikasi terlarang", "tiket": "Lapor ke IT dari pengguna"}
_tg_queue, _tg_lock = [], threading.Lock()


def tg_ready(s):
    return TELEGRAM and bool(s.get("tg_token") and s.get("tg_chat"))


def notify(c, kind, key, text):
    """Antrekan pesan Telegram bila jenis ini diaktifkan. Dikirim oleh utas watch_server, bukan di tengah laporan agent."""
    s = settings(c)
    if tg_ready(s) and kind in s["tg_jenis"].split(","):
        with _tg_lock:
            if len(_tg_queue) < 200:
                _tg_queue.append(text)


def send_telegram(token, chat, text):
    """Kirim satu pesan. Hasil: teks error, atau kosong bila berhasil."""
    import urllib.error
    import urllib.request
    if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_\-]{20,80}", token or ""):
        return "Token bot tidak sesuai format (contoh: 123456789:ABC...)."
    body = json.dumps({"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return "" if json.loads(r.read().decode()).get("ok") else "Telegram menolak pesan."
    except urllib.error.HTTPError as ex:
        try:
            return "Telegram: " + json.loads(ex.read().decode()).get("description", str(ex.code))
        except ValueError:
            return f"Telegram: HTTP {ex.code}"
    except (OSError, ValueError) as ex:
        return f"Tidak bisa menghubungi Telegram: {ex}"


def alert_keys(comps, s):
    """Masalah yang sedang terjadi, untuk pemberitahuan: {kunci: teks}. Dikirim sekali saat muncul."""
    on = set(s["tg_jenis"].split(","))
    out = {}
    for c in comps:
        name = c["hostname"] or c["mac"]
        if "mati" in on and c["role"] == "pelayanan" and not c["online"] and c.get("last_seen"):
            out[f"mati:{c['mac']}"] = f"PC pelayanan {name} mati / hilang kabar sejak {fmt_local(c['last_seen'], '%d-%m %H:%M')} ({c['note'] or room(name)})"
        for sev, t in c["problems"]:
            k = ("disk" if t.startswith(("Disk C:", "Disk bermasalah")) else "av" if t.startswith("Antivirus mati") or t.startswith("Antivirus tidak") else
                 "bentrok" if t.startswith("IP bentrok") else "terlarang" if t.startswith("Aplikasi terlarang") else "")
            if k in on:
                out[f"{k}:{c['mac']}:{t.split(':')[0]}"] = f"{name}: {t}"
    return out


def check_alerts(now=None):
    """Dipanggil tiap menit: kirim masalah yang baru muncul, dan kabar bila PC pelayanan menyala lagi."""
    with db() as c:
        s = settings(c)
        if not tg_ready(s):
            return
        prev = c.execute("SELECT v FROM server_state WHERE k='tg_aktif'").fetchone()
    comps = overview()
    cur_keys = alert_keys(comps, s)
    if prev is None:   # pertama kali diaktifkan: jangan banjiri dengan semua masalah lama
        with db() as c:
            put_state(c, "tg_aktif", json.dumps(sorted(cur_keys)))
        return
    old = set(json.loads(prev["v"] or "[]"))
    msgs = [cur_keys[k] for k in cur_keys if k not in old]
    names = {c["mac"]: c["hostname"] or c["mac"] for c in comps}
    msgs += [f"PC pelayanan {names.get(k[5:], k[5:])} sudah menyala lagi" for k in old - set(cur_keys) if k.startswith("mati:") and k[5:] in names]
    with _tg_lock:
        msgs += _tg_queue[:]
        _tg_queue.clear()
    with db() as c:
        put_state(c, "tg_aktif", json.dumps(sorted(cur_keys)))
    flush_telegram(s, msgs)


def flush_telegram(s, msgs):
    if not msgs:
        return
    head = "LOG-ROK\n"
    chunks, part = [], head
    for m in msgs:
        line = "- " + m.replace("\n", "\n  ") + "\n"
        if len(part) + len(line) > 3800:
            chunks.append(part)
            part = head
        part += line
    chunks.append(part)
    err = ""
    for ch in chunks[:5]:
        err = send_telegram(s["tg_token"], s["tg_chat"], ch) or err
    with db() as c:
        put_state(c, "tg_hasil", json.dumps({"at": iso(now_utc()), "error": err}))


# =============================================================== update agent
# File rilis dibuat tools/terbitkan-agent.ps1 dan ditandatangani dengan kunci yang tidak ada di server ini.
# Agent menolak file yang tanda tangannya salah, jadi server (atau server palsu) tidak bisa mengirim program buatan sendiri.
_release = {"mtime": None, "data": None}


def ver(v):
    return tuple(int(x) for x in re.findall(r"[0-9]+", str(v or ""))[:3])


def agent_release():
    """Rilis agent yang diterbitkan: {version, script, signature, published}, atau None."""
    try:
        mtime = os.stat(RELEASE).st_mtime_ns
        if mtime != _release["mtime"]:
            with open(RELEASE, encoding="utf-8-sig") as f:
                d = json.load(f)
            ok = all(isinstance(d.get(k), str) and d[k] for k in ("version", "script", "signature"))
            _release.update(mtime=mtime, data=d if ok and re.fullmatch(r"[0-9]+(\.[0-9]+){1,2}", d["version"]) else None)
        return _release["data"]
    except (OSError, ValueError, AttributeError):
        return None


def rollout(c, rel):
    """(mode, kumpulan MAC PC uji) untuk rilis ini. Rilis baru selalu mulai dari berhenti, dengan PC uji yang lama diingat."""
    st = {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM server_state WHERE k LIKE 'agent_%'").fetchall()}
    macs = {m for m in (st.get("agent_macs") or "").split(",") if m}
    return (st.get("agent_mode") if rel and st.get("agent_ver") == rel["version"] else "stop"), macs


def update_offer(c, mac, version):
    rel = agent_release()
    if not rel or not UPD_AGENT <= ver(version) < ver(rel["version"]):
        return None
    mode, macs = rollout(c, rel)
    return rel["version"] if mode == "semua" or (mode == "uji" and mac in macs) else None


def set_rollout(action, version, macs):
    rel = agent_release()
    if not rel or version != rel["version"]:
        raise CommandError("Rilis agent sudah berubah. Muat ulang halaman Agent.")
    with db() as c:
        old = rollout(c, rel)[1]
        if action == "uji":
            old = {r["mac"] for r in c.execute("SELECT mac FROM computers").fetchall()} & set(macs)
            if not old:
                raise CommandError("Centang minimal satu PC uji.")
        elif action == "semua":
            if not c.execute("SELECT 1 FROM computers WHERE agent_version=?", (version,)).fetchone():
                raise CommandError(f"Belum ada PC yang berhasil memakai agent {version}. Kirim ke PC uji dulu.")
        elif action != "stop":
            raise CommandError("Pilihan tidak dikenal.")
        for k, v in (("agent_ver", version), ("agent_mode", action), ("agent_macs", ",".join(sorted(old)))):
            c.execute("INSERT INTO server_state(k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


# =============================================================== perintah ke PC klien
# Server hanya bisa meminta tindakan dari daftar tetap di bawah ini. Agent juga memeriksa jenis dan isinya sendiri,
# jadi server tidak bisa mengirim perintah atau skrip bebas. Agent mengambil perintah saat heartbeat (PC tidak membuka port).
#   pesan, umum            : menunggu -> dikirim -> selesai
#   restart, logoff, matikan: menunggu -> dikirim -> hitung-mundur -> (restart ->) selesai; matikan bisa "ditunda" pengguna
#   printer, jaringan, disk, update, nama, ip: menunggu -> dikirim -> berjalan -> selesai
#   semuanya bisa berakhir: batal, kedaluwarsa, gagal
CMD_TEXT = {"pesan": "Pesan restart", "restart": "Restart dari jauh", "logoff": "Logoff pengguna", "matikan": "Matikan terjadwal",
            "umum": "Pengumuman", "printer": "Perbaiki printer", "jaringan": "Perbaiki jaringan", "disk": "Bersihkan disk",
            "update": "Windows Update", "nama": "Ganti nama PC", "ip": "Ganti IP"}
CMD_COUNTDOWN = ("restart", "logoff", "matikan")
CMD_TASK = ("printer", "jaringan", "disk", "update", "nama", "ip")
CMD_NEW = ("logoff", "matikan", "umum") + CMD_TASK      # perlu agent 1.5
CMD_ACTIVE = ("menunggu", "dikirim", "hitung-mundur", "restart", "berjalan")
CMD_CANCEL = ("menunggu", "dikirim", "hitung-mundur")
_ACTIVE_SQL = "status IN ('menunggu','dikirim','hitung-mundur','restart','berjalan')"
HOST_RE = re.compile(r"(?!-)(?![0-9]+$)[A-Za-z0-9-]{1,15}(?<!-)")
IP_RE = re.compile(r"(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])(\.(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])){3}")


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
        text = CMD_TEXT.get(cmd["kind"], cmd["kind"]) + ": " + new
        add_event(c, cmd["mac"], now, "perintah", text + (f" ({detail})" if detail else ""))
    return bool(n)


def cmd_args(cmd):
    return jload(cmd.get("args") if isinstance(cmd, dict) else None)


def expire_commands(c, now):
    for r in c.execute("SELECT * FROM commands WHERE " + _ACTIVE_SQL).fetchall():
        age = now - parse(r["updated"])
        wait = CMD_WAIT_MIN
        if r["kind"] == "umum":
            wait = min(240, max(CMD_WAIT_MIN, int(cmd_args(r).get("berlaku") or CMD_WAIT_MIN)))
        if r["status"] == "menunggu" and age > timedelta(minutes=wait):
            set_command(c, r, "menunggu", "kedaluwarsa", now, f"tidak diambil agent dalam {wait} menit (PC mati atau agent lama?)")
        elif r["status"] == "dikirim" and age > timedelta(minutes=10):
            set_command(c, r, "dikirim", "gagal", now, "agent tidak memberi kabar setelah menerima perintah")
        elif r["status"] == "berjalan" and age > timedelta(minutes=25):
            set_command(c, r, "berjalan", "gagal", now, "agent tidak melaporkan hasilnya, periksa langsung")
        elif r["status"] == "hitung-mundur" and now > parse(r["restart_at"]) + timedelta(minutes=5):
            set_command(c, r, "hitung-mundur", "gagal", now, "agent tidak meminta izin, PC tidak diubah oleh LOG-ROK")
        elif r["status"] == "restart" and age > timedelta(minutes=30):
            set_command(c, r, "restart", "gagal", now, "PC belum melapor menyala lagi, periksa langsung")


def ip_int(ip):
    return sum(int(x) << (24 - 8 * i) for i, x in enumerate(ip.split(".")))


def check_ip_args(c, comp, a):
    """Periksa setelan IP baru sebelum dikirim. Hasil: args yang sudah dirapikan."""
    if a.get("mode") == "dhcp":
        return {"mode": "dhcp"}
    ip, gw = a.get("ip", "").strip(), a.get("gateway", "").strip()
    dns = [d.strip() for d in (a.get("dns1", ""), a.get("dns2", "")) if d and d.strip()]
    try:
        prefix = int(a.get("prefix") or 0)
    except ValueError:
        prefix = 0
    for label, v in (("IP", ip), ("Gateway", gw)) + tuple(("DNS", d) for d in dns):
        if not IP_RE.fullmatch(v):
            raise CommandError(f"{label} tidak valid: {v or '(kosong)'}")
    if not 8 <= prefix <= 30:
        raise CommandError("Pilih subnet mask.")
    mask = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
    host = ip_int(ip) & ~mask & 0xFFFFFFFF
    if ip_int(ip) & mask != ip_int(gw) & mask:
        raise CommandError(f"Gateway {gw} tidak satu jaringan dengan {ip}/{prefix}.")
    if host in (0, ~mask & 0xFFFFFFFF) or ip == gw:
        raise CommandError(f"{ip} tidak bisa dipakai untuk PC.")
    if not dns:
        raise CommandError("Isi minimal satu DNS.")
    other = c.execute("SELECT hostname FROM computers WHERE ip=? AND mac<>?", (ip, comp["mac"])).fetchone()
    if other:
        raise CommandError(f"IP {ip} sedang tercatat dipakai {other['hostname']}.")
    return {"mode": "static", "ip": ip, "prefix": prefix, "gateway": gw, "dns": dns}


def check_args(c, comp, kind, a):
    a = a or {}
    if kind == "nama":
        name = str(a.get("nama") or "").strip().upper()
        if not HOST_RE.fullmatch(name):
            raise CommandError("Nama PC maksimal 15 karakter: huruf, angka, dan tanda minus (tidak di awal/akhir), tidak boleh angka semua.")
        if name == (comp["hostname"] or "").upper():
            raise CommandError("Nama baru sama dengan nama sekarang.")
        if c.execute("SELECT 1 FROM computers WHERE upper(hostname)=? AND mac<>?", (name, comp["mac"])).fetchone():
            raise CommandError(f"Nama {name} sudah dipakai PC lain.")
        return {"nama": name}
    if kind == "ip":
        return check_ip_args(c, comp, a)
    if kind == "jaringan":
        return {"winsock": bool(a.get("winsock"))}
    if kind == "disk":
        return {"recycle": bool(a.get("recycle"))}
    if kind == "umum":
        title = " ".join(str(a.get("judul") or "").split())[:80] or "Pengumuman"
        try:
            until = min(240, max(15, int(a.get("berlaku") or 60)))
        except ValueError:
            until = 60
        return {"judul": title, "berlaku": until, "grup": str(a.get("grup") or "")[:40]}
    if kind == "matikan":
        return {"jadwal": True}
    return {}


def create_command(mac, kind, officer, message="", minutes=0, confirmed=False, now=None, args=None):
    now = now or now_utc()
    officer = officer_name(officer)
    message = " ".join(str(message or "").split())[:300]
    if not ADMIN_PASS:
        raise CommandError("Fitur ini hanya aktif bila password dashboard (LOGROK_ADMIN_PASS) sudah diisi.")
    if kind not in CMD_TEXT or kind == "matikan":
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
        args = check_args(c, comp, kind, args)
        if kind in ("pesan", "umum"):
            if not message:
                raise CommandError("Isi pesan untuk pengguna.")
            minutes = None
        elif kind in CMD_COUNTDOWN:
            message = None
            if minutes not in CMD_DELAYS:
                raise CommandError("Pilih lama hitung mundur.")
            if not confirmed:
                raise CommandError("Ingatkan pengguna untuk menyimpan dokumen, lalu centang konfirmasinya.")
        else:
            message, minutes = None, None
            if kind in ("nama", "ip") and not confirmed:
                raise CommandError("Centang konfirmasinya dulu.")
        insert_command(c, mac, kind, officer, message, minutes, args, now)


def insert_command(c, mac, kind, officer, message, minutes, args, now):
    c.execute("""INSERT INTO commands(mac, kind, status, officer, message, minutes, created, updated, detail, args)
                 VALUES (?,?,'menunggu',?,?,?,?,?,'',?)""", (mac, kind, officer, message, minutes, iso(now), iso(now), json.dumps(args or {})))
    add_event(c, mac, now, "perintah", f"{CMD_TEXT[kind]} dibuat oleh {officer}: {command_summary(kind, message, minutes, args)}")


def command_summary(kind, message, minutes, args):
    a = args or {}
    if kind in CMD_COUNTDOWN:
        return f"hitung mundur {minutes} menit" + (", petugas menyatakan pengguna sudah diingatkan" if kind != "matikan" else "")
    if kind == "nama":
        return f"nama baru {a.get('nama')}, berlaku setelah restart"
    if kind == "ip":
        return "kembali ke DHCP" if a.get("mode") == "dhcp" else f"{a.get('ip')}/{a.get('prefix')}, gateway {a.get('gateway')}, DNS {', '.join(a.get('dns') or [])}"
    if kind == "jaringan":
        return "flush DNS, minta IP baru" + (", reset Winsock (berlaku setelah restart)" if a.get("winsock") else "")
    if kind == "disk":
        return "hapus file sementara dan cache update" + (", kosongkan Recycle Bin" if a.get("recycle") else "")
    if kind == "umum":
        return f"{a.get('judul')}: {message}"
    return message or CMD_TEXT[kind]


def command_block(c, comp, kind):
    """Alasan perintah belum boleh dibuat, atau teks kosong bila boleh."""
    if not ADMIN_PASS:
        return "Isi password dashboard (LOGROK_ADMIN_PASS) dulu untuk memakai fitur ini."
    if not can_command(comp["agent_version"]):
        return "Agent di PC ini versi lama. Pasang agent terbaru dulu."
    if kind in CMD_NEW and ver(comp["agent_version"]) < NEW_AGENT:
        return f"Perlu agent {'.'.join(map(str, NEW_AGENT))}. Kirim update dari halaman Agent."
    if not c.execute("SELECT 1 FROM sessions WHERE mac=? AND end_ts IS NULL", (comp["mac"],)).fetchone():
        return "PC sedang offline."
    if c.execute("SELECT 1 FROM commands WHERE mac=? AND " + _ACTIVE_SQL, (comp["mac"],)).fetchone():
        return "Masih ada perintah yang berjalan untuk PC ini."
    if kind in CMD_COUNTDOWN and comp["role"] == "pelayanan":
        return "PC pelayanan tidak bisa di-restart, di-logoff, atau dimatikan dari jauh."
    if kind in CMD_COUNTDOWN and comp["role"] != "biasa":
        return "Tentukan jenis PC dulu. Restart, logoff, dan matikan dari jauh hanya untuk PC biasa."
    return ""


def cancel_command(mac, cid, now=None):
    now = now or now_utc()
    with db() as c:
        cmd = c.execute("SELECT * FROM commands WHERE id=? AND mac=?", (cid, mac)).fetchone()
        if not cmd or cmd["status"] not in CMD_CANCEL or not set_command(c, cmd, cmd["status"], "batal", now, "dibatalkan petugas"):
            raise CommandError("Perintah ini sudah tidak bisa dibatalkan.")


def shutdown_window(s, now):
    """(mulai, akhir) jendela matikan otomatis malam ini dalam UTC, atau None bila sekarang di luar jendela."""
    m = re.fullmatch(r"([01]?[0-9]|2[0-3]):([0-5][0-9])", s.get("jadwal_jam") or "")
    if s.get("jadwal") != "1" or not m:
        return None
    loc = now.astimezone(TZ)
    start = loc.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0)
    if loc.hour < 5 and start.hour >= 5:
        start -= timedelta(days=1)    # lewat tengah malam: masih jendela kemarin
    end = (start + timedelta(days=1)).replace(hour=5, minute=0) if start.hour >= 5 else start.replace(hour=5, minute=0)
    return (start, end) if start <= loc < end else None


def schedule_shutdown(c, mac, now):
    """Buat perintah "matikan" untuk PC biasa yang masih menyala setelah jam matikan otomatis."""
    s = settings(c)
    win = shutdown_window(s, now)
    if not win:
        return
    comp = c.execute("SELECT * FROM computers WHERE mac=?", (mac,)).fetchone()
    skip = [w.upper() for w in banned_list(s.get("jadwal_kecuali"))]
    if not comp or comp["role"] != "biasa" or room(comp["hostname"]) in skip or command_block(c, comp, "matikan"):
        return
    last = c.execute("SELECT * FROM commands WHERE mac=? AND kind='matikan' AND created>=? ORDER BY id DESC LIMIT 1",
                     (mac, iso(win[0]))).fetchone()
    if last and not (last["status"] == "ditunda" and now >= parse(last["updated"]) + timedelta(hours=1)):
        return   # sudah dimatikan, dibatalkan petugas, atau masih dalam masa tunda
    insert_command(c, mac, "matikan", "Jadwal otomatis", None, 10, {"jadwal": True}, now)


ID_FIELDS = {"org": ("Nama instansi", 80, "RSUD"), "unit": ("Nama unit", 60, "Unit IT"), "contact": ("Kontak", 80, "")}
LOGO_MAX = 150 * 1024


def identity(c):
    """Pengirim yang tampil di jendela pesan pada PC klien. logo = PNG base64 atau kosong."""
    st = {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM server_state WHERE k LIKE 'id_%'").fetchall()}
    return {**{k: st.get("id_" + k) or f[2] for k, f in ID_FIELDS.items()}, "logo": st.get("id_logo") or ""}


def save_identity(f):
    new = {"id_" + k: " ".join(f.get(k, "").split())[:x[1]] for k, x in ID_FIELDS.items()}
    if not new["id_org"] or not new["id_unit"]:
        raise CommandError("Nama instansi dan nama unit wajib diisi.")
    logo = f.get("logo", "")
    if f.get("hapus_logo") == "1":
        new["id_logo"] = ""
    elif logo:
        head = "data:image/png;base64,"
        try:
            raw = base64.b64decode(logo[len(head):], validate=True) if logo.startswith(head) else b""
        except ValueError:
            raw = b""
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > LOGO_MAX:
            raise CommandError("Logo tidak bisa dibaca. Pakai gambar PNG atau JPG.")
        new["id_logo"] = logo[len(head):]
    with db() as c:
        for k, v in new.items():
            c.execute("INSERT INTO server_state(k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def take_command(c, mac, now):
    """Serahkan perintah ke agent paling banyak satu kali."""
    expire_commands(c, now)
    cmd = c.execute("SELECT * FROM commands WHERE mac=? AND status='menunggu' ORDER BY id LIMIT 1", (mac,)).fetchone()
    if not cmd or not set_command(c, cmd, "menunggu", "dikirim", now):
        return None
    return {"id": cmd["id"], "kind": cmd["kind"], "message": cmd["message"] or "", "minutes": cmd["minutes"] or 0,
            "officer": cmd["officer"], "args": cmd_args(cmd), **identity(c)}


def handle_command(data, now=None):
    """Kabar dari agent. state: mulai | tampil | cek | siap | selesai | tunda | gagal. Balasan go=false berarti berhenti."""
    if not isinstance(data, dict):
        raise ValueError("format salah")
    now = now or now_utc()
    mac, cid, st = norm_mac(data.get("mac")), int(data.get("id")), str(data.get("state") or "")
    if st not in ("mulai", "tampil", "cek", "siap", "selesai", "tunda", "gagal"):
        raise ValueError("state tidak dikenal")
    detail = " ".join(str(data.get("detail") or "").split())[:300]
    with db() as c:
        expire_commands(c, now)
        cmd = c.execute("SELECT * FROM commands WHERE id=? AND mac=?", (cid, mac)).fetchone()
        if not cmd:
            return {"ok": True, "go": False}
        kind, go = cmd["kind"], False
        if st == "mulai":
            go = cmd["status"] == "dikirim"
            if go and kind in CMD_TASK:
                go = set_command(c, cmd, "dikirim", "berjalan", now)
        elif st == "cek":
            go = cmd["status"] in ("hitung-mundur", "berjalan")
        elif st == "gagal":
            if cmd["status"] in CMD_ACTIVE:
                set_command(c, cmd, cmd["status"], "gagal", now, detail)
        elif st == "selesai" and cmd["status"] == "berjalan":
            go = set_command(c, cmd, "berjalan", "selesai", now, detail)
            a = cmd_args(cmd)
            if go and kind == "nama":
                set_extra(c, mac, lambda x: x.update(nama_baru=a.get("nama"), nama_at=iso(now)))
            if go and kind == "ip" and a.get("mode") == "static":
                c.execute("UPDATE computers SET ip=? WHERE mac=?", (a.get("ip"), mac))
        elif st == "tunda" and kind == "matikan" and cmd["status"] in ("dikirim", "hitung-mundur"):
            go = set_command(c, cmd, cmd["status"], "ditunda", now, "pengguna menunda 1 jam" + (f" ({detail})" if detail else ""))
        elif st == "tampil" and kind in ("pesan", "umum"):
            go = set_command(c, cmd, "dikirim", "selesai", now, "pesan tampil di layar")
        elif st == "tampil" and kind in CMD_COUNTDOWN:
            at = now + timedelta(minutes=cmd["minutes"])
            go = set_command(c, cmd, "dikirim", "hitung-mundur", now, "pengguna login: " + ("ya" if data.get("users") else "tidak ada"))
            if go:
                c.execute("UPDATE commands SET restart_at=? WHERE id=?", (iso(at), cid))
        elif st == "siap" and kind in CMD_COUNTDOWN and cmd["status"] == "hitung-mundur":
            comp = c.execute("SELECT role, last_boot FROM computers WHERE mac=?", (mac,)).fetchone()
            if not comp or comp["role"] != "biasa":
                set_command(c, cmd, "hitung-mundur", "batal", now, "jenis PC bukan PC biasa lagi")
            elif now < parse(cmd["restart_at"]) - timedelta(seconds=30):
                go = False
            elif kind == "restart":
                go = set_command(c, cmd, "hitung-mundur", "restart", now)
                c.execute("UPDATE commands SET boot_time=? WHERE id=?", (comp["last_boot"], cid))
            else:
                go = set_command(c, cmd, "hitung-mundur", "selesai", now, "pengguna di-logoff" if kind == "logoff" else "PC dimatikan")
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


def reliability(inv):
    """(indeks stabilitas 1-10 atau None, daftar kejadian terbanyak dulu) dari Reliability Monitor."""
    r = inv.get("reliability")
    r = r if isinstance(r, dict) else {}
    try:
        index = min(10.0, max(0.0, float(r.get("index"))))
    except (TypeError, ValueError):
        index = None
    items = []
    for x in r.get("items") if isinstance(r.get("items"), list) else []:
        if isinstance(x, dict) and x.get("kind") in REL_TEXT and str(x.get("count")).isdecimal():
            items.append({"kind": x["kind"], "name": str(x.get("name") or "?"), "count": int(x["count"]), "last": x.get("last")})
    return index, sorted(items, key=lambda x: -x["count"])


def problems_of(comp, now, s=None):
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
        _, items = reliability(inv)
        top = next((x for x in items if x["kind"] != "update"), None)
        if top and top["count"] >= CRASH_MIN:
            out.append((3, f"Aplikasi sering bermasalah: {top['name']} {top['count']}x dalam 7 hari"))
    if comp["online"]:
        try:
            if float(h.get("ram_pct")) >= 90:
                out.append((3, f"RAM hampir penuh ({float(h['ram_pct']):.0f}%)"))
        except (TypeError, ValueError):
            pass
        out += net_problems(h)
    hi = extra_of(comp).get("cpu_hi")
    if hi and comp.get("online") and parse(hi.get("at")) and now - parse(hi["at"]) < timedelta(minutes=15):
        out.append((2, f"CPU tinggi terus: rata-rata {hi.get('avg')}% selama {CPU_HI_MIN} menit terakhir" +
                    (f" ({', '.join(hi['top'])})" if hi.get("top") else "")))
    out += lic_problems(inv, s or {})
    for k in extra_of(comp).get("komp") or []:
        out.append((1, f"Komponen berkurang: {k.get('text')} ({fmt_local(k.get('at'), '%d-%m-%Y')})"))
    for k, label, names, flagged in app_groups(inv, s or {k: v[1] for k, v in SETTINGS.items()}):
        if flagged:
            out.append((APP_GROUPS[k][3], f"Aplikasi terlarang ({label}): " + ", ".join(names[:5])))
    return sorted(out)


def banned_list(text):
    return [w.strip() for w in re.split(r"[,;\n]+", text or "") if len(w.strip()) >= 3][:60]


def banned_apps(inv, text):
    """Nama aplikasi terpasang yang nama atau penerbitnya memuat salah satu kata kunci."""
    words = [w.lower() for w in banned_list(text)]
    found = []
    for a in inv.get("apps") or []:
        n = str(a.get("n") if isinstance(a, dict) else a or "")
        hay = f"{n} {a.get('p') or '' if isinstance(a, dict) else ''}".lower()
        if n and any(w in hay for w in words) and n not in found:
            found.append(n)
    return found


LOOP_KMS = re.compile(r"(127\.\d+\.\d+\.\d+|0\.0\.0\.0|localhost|::1)")


def private_host(h):
    if IP_RE.fullmatch(h):
        a, b = (int(x) for x in h.split(".")[:2])
        return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)
    return "." not in h or h.endswith((".local", ".lan", ".internal", ".intra", ".corp", ".home", ".localdomain"))


def lic_problems(inv, s):
    """Tanda lisensi tidak resmi dari agent 1.6: server KMS palsu atau di internet, sisa aktivator, file hosts."""
    lic = inv.get("lic") if isinstance(inv.get("lic"), dict) else None
    if not lic:
        return []
    out = []
    allowed = [w.lower() for w in banned_list(s.get("kms_resmi", ""))]
    for a in lic.get("act") or []:
        if not isinstance(a, dict) or not a.get("kms"):
            continue
        host = str(a["kms"]).strip().lower()
        h, prod = host.rsplit(":", 1)[0] if host.count(":") == 1 else host, str(a.get("prod") or "Produk")
        if LOOP_KMS.fullmatch(h):
            out.append((2, f"{prod} aktif lewat KMS palsu di PC sendiri ({host})"))
        elif allowed and h not in allowed:
            out.append((2, f"{prod} aktif lewat server KMS yang tidak terdaftar resmi ({host})"))
        elif not allowed and not private_host(h):
            out.append((2, f"{prod} aktif lewat server KMS di internet ({host})"))
    tr = [str(x) for x in lic.get("traces") or []]
    if tr:
        out.append((2, "Jejak aktivator bajakan: " + ", ".join(tr[:5])))
    hs = [str(x) for x in lic.get("hosts") or []]
    if hs:
        out.append((2, "File hosts memblokir aktivasi " + ", ".join(hs[:5]) + " (ciri crack)"))
    return out


def lic_text(inv):
    """Ringkasan jalur aktivasi Windows/Office untuk halaman PC dan Keamanan."""
    lic = inv.get("lic") if isinstance(inv.get("lic"), dict) else {}
    names = {"RETAIL": "retail", "OEM_DM": "OEM (bawaan pabrik)", "OEM_SLP": "OEM", "OEM_COA_NSLP": "OEM", "VOLUME_MAK": "volume MAK",
             "VOLUME_KMSCLIENT": "volume KMS", "VOLUME_KMS": "volume KMS"}
    parts = [f"{e(a.get('prod'))}: {e(names.get(str(a.get('ch')).upper(), a.get('ch') or '?'))}" + (f" <span class=mono>{e(a['kms'])}</span>" if a.get("kms") else "")
             for a in lic.get("act") or [] if isinstance(a, dict)]
    return "<br>".join(parts) or "-"


def app_groups(inv, s):
    """Temuan per kelompok: [(kunci, judul, [nama aplikasi], dihitung masalah)], hanya kelompok yang ada temuannya."""
    out = []
    for k, g in APP_GROUPS.items():
        names = banned_apps(inv, s.get("app_" + k, g[1]))
        if names:
            out.append((k, g[0], names, s.get(f"app_{k}_m", g[2]) == "1"))
    return out


def group_tags(found):
    return "<br>".join(f'<span class="muted">{e(label)}:</span> ' + "".join(tag(n, "s2" if flagged else "s3") for n in names)
                       for _, label, names, flagged in found)


def net_problems(h):
    """Masalah jaringan dari data agent 1.5: kecepatan kabel, paket rusak, ping, sinyal Wi-Fi."""
    out = []
    net = h.get("net") or {}
    st = net.get("stats") if isinstance(net.get("stats"), dict) else {}
    link = _num(st.get("link_mbps"))
    if link and net.get("type") == "LAN":
        if link <= 10:
            out.append((2, "Kabel LAN hanya 10 Mbps (cek kabel / port switch)"))
        elif link <= 100:
            out.append((3, "Kabel LAN 100 Mbps (kabel lama / port switch 100 Mbps)"))
    pk, err = _num(st.get("pkts_in"), int), (_num(st.get("err_in"), int) or 0) + (_num(st.get("err_out"), int) or 0)
    if pk and pk > 10000 and err / pk > 0.01:
        out.append((2, f"Banyak paket rusak di kartu jaringan ({err / pk * 100:.1f}%), cek kabel"))
    w = net.get("wifi") if isinstance(net.get("wifi"), dict) else {}
    sig = _num(w.get("signal"))
    if sig is not None and sig < 40:
        out.append((3, f"Sinyal Wi-Fi lemah ({sig:.0f}%)"))
    for t, r in (h.get("ping") or {}).items():
        if not isinstance(r, dict):
            continue
        ms, loss = _num(r.get("ms")), _num(r.get("loss"))
        name = "gateway" if t == "gateway" else ("server LOG-ROK" if t == "server" else t)
        if loss is not None and loss >= 100:
            out.append((2, f"Tidak bisa ping {name}"))
        elif (loss or 0) >= 50 or (ms is not None and ms >= 200):
            out.append((3, f"Jaringan ke {name} lambat ({'' if ms is None else f'{ms:.0f} ms, '}{loss or 0:.0f}% hilang)"))
    return out


def system_on_hdd(inv):
    """Windows masih di HDD. PC dengan SSD + HDD biasanya memasang Windows di SSD dan memakai HDD untuk data,
    jadi HDD hanya dianggap disk sistem bila tidak ada SSD sama sekali."""
    types = [str(d.get("type", "")).upper() for d in inv.get("disks") or [] if isinstance(d, dict)]
    return "HDD" in types and "SSD" not in types


def upgrade_hint(inv):
    tips = []
    try:
        if inv.get("ram_gb") and float(inv["ram_gb"]) < 8:
            tips.append(f"RAM {float(inv['ram_gb']):.0f} GB")
    except (TypeError, ValueError):
        pass
    if system_on_hdd(inv):
        tips.append("masih HDD")
    return tips


def overview(days=7):
    now = now_utc()
    since = now - timedelta(days=days)
    with db() as c:
        close_stale(c, now)
        comps = [dict(r) for r in c.execute("SELECT * FROM computers ORDER BY lower(hostname)")]
        sess = c.execute("SELECT * FROM sessions WHERE end_ts IS NULL OR end_ts >= ?", (iso(since),)).fetchall()
        s = settings(c)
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
        comp["problems"] = problems_of(comp, now, s)
    # IP bentrok: dua PC yang sedang menyala melaporkan IP yang sama
    by_ip = {}
    for comp in comps:
        if comp["online"] and comp["ip"]:
            by_ip.setdefault(comp["ip"], []).append(comp)
    for ip, same in by_ip.items():
        if len(same) > 1:
            for comp in same:
                others = ", ".join(x["hostname"] or x["mac"] for x in same if x is not comp)
                comp["problems"] = sorted(comp["problems"] + [(1, f"IP bentrok: {ip} juga dipakai {others}")])
    return comps


def bedesk_id(inv):
    """ID remote BeDesk yang dilaporkan agent 1.6, hanya angka."""
    v = str(inv.get("bedesk_id") or "").replace(" ", "")
    return v if v.isdigit() and 6 <= len(v) <= 12 else ""


def bedesk_text(inv):
    v = bedesk_id(inv)
    if not v:
        return '<span class="muted">-</span>'
    spaced = " ".join(v[i:i + 3] for i in range(0, len(v), 3))
    return f'<span class=mono>{spaced}</span> <a class="btn" href="bedesk://{v}" title="Buka koneksi di aplikasi BeDesk">Buka BeDesk</a>'


def match(comp, q):
    if not q:
        return True
    q = q.lower()
    inv = comp["_inv"]
    hay = " ".join(str(x or "") for x in (comp["hostname"], comp["ip"], comp["mac"], comp["username"], comp["note"],
                                          inv.get("serial"), inv.get("model"), inv.get("manufacturer"), inv.get("bedesk_id"))).lower()
    return q in hay or q.replace(":", "-") in hay or q.replace(" ", "") in hay


# =============================================================== HTML
# Tampilan: tema yang sama dengan Dashboard (dashboard.html). Font, ilustrasi, dan wajah PC diambil dari server ini, bukan internet.
# IP/MAC/serial memakai Consolas (0/O dan 1/l/I mudah dibedakan).
CSS = """
@font-face{font-family:"Sofia Sans Semi Condensed";font-weight:400 800;font-display:swap;src:url(/sofia-sans.woff2) format("woff2")}
:root{color-scheme:dark;--bg:#10141f;--pan:#1c2436;--pan2:#26314a;--pan3:#33405e;--edge:#46557a;--gold:#d0a05c;--ink:#f2f3f7;--soft:#b3bdd2;
--sun:#ffcb52;--redtx:#ff9d8f;--grn:#8fe0a0;--line:#2c3854;
--naik:inset 0 -3px 0 rgb(0 0 0/.3),inset 0 2px 0 rgb(255 255 255/.12);--tekan:inset 0 3px 0 rgb(0 0 0/.34);--cekung:inset 0 2px 0 rgb(0 0 0/.35);--sudut:linear-gradient(var(--sun) 0 0) left 2px top 2px/2px 2px no-repeat,linear-gradient(var(--sun) 0 0) right 2px top 2px/2px 2px no-repeat,linear-gradient(var(--sun) 0 0) left 2px bottom 2px/2px 2px no-repeat,linear-gradient(var(--sun) 0 0) right 2px bottom 2px/2px 2px no-repeat;--mono:Consolas,"Cascadia Mono","DejaVu Sans Mono",monospace;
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
.menu a{flex:none;display:inline-flex;align-items:center;height:34px;color:var(--soft);font-weight:600;padding:0 12px 1px;white-space:nowrap;clip-path:var(--px)}
.ver{color:var(--soft);font-size:13px;white-space:nowrap}
.hd input{width:250px;height:36px;padding:0 12px;background:var(--pan2)}.hd input:focus{background:var(--sudut),#05070d}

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
.list.short{flex:none;min-height:0}
.rf input[type=date]{width:150px}
th a.srt{color:inherit}th a.srt:hover{color:var(--ink);text-decoration:none}th a.srt.on{color:var(--sun)}
.set div>textarea{flex:1 1 100%;min-height:52px;padding:6px 9px;resize:vertical}
.list>.in{display:flex;flex-direction:column}
.bar{display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;padding:8px 12px;flex:none}
.bar .sp{margin-left:auto}
.bar.foot{color:var(--soft);font-size:13px;padding:6px 12px;border-top:2px solid var(--line)}
.seg{display:flex;flex-wrap:wrap;gap:3px}
.seg a,.btn,button{display:inline-flex;align-items:center;justify-content:center;gap:6px;font:inherit;font-weight:600;height:30px;padding:0 11px 2px;border:0;background:var(--pan2);color:var(--ink);cursor:pointer;white-space:nowrap;clip-path:var(--px)}
.seg a:hover,.btn:hover{text-decoration:none}

.foot .seg a{height:24px;padding:0 8px 2px}.foot .seg a.act{padding:2px 8px 0}
.btn,button{background:var(--pan3);font-weight:700}
/* tombol timbul; saat ditekan tepinya terbalik dan tulisan turun 2px. Ukurannya tetap, jadi tata letak tidak bergeser */
.seg a,.btn,button,input[type=file]::file-selector-button{box-shadow:var(--naik);transition:box-shadow 40ms,padding 40ms}
/* tombol bergaya lencana piksel: garis luar gelap mengikuti sudut piksel, separuh atas lebih terang, garis kilap dan titik-titik di atas,
   pita gelap di bawah. Diarahkan: sedikit lebih terang. Ditekan: pita bawah hilang, tepi atas gelap, tulisan turun 2px */
:root{--tk:#14121c}
.seg a,.btn,button,.x,input[type=file]::file-selector-button{--tb:#3b4762;--tt:#fff;background-color:var(--tb);color:var(--tt);text-shadow:0 2px 0 rgb(0 0 0/.35);
 background-image:linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),
 linear-gradient(rgb(255 255 255/.4) 0 0),repeating-linear-gradient(90deg,rgb(255 255 255/.45) 0 2px,transparent 2px 4px),
 linear-gradient(rgb(255 255 255/.13) 0 50%,transparent 50% calc(100% - 6px),rgb(0 0 0/.24) calc(100% - 6px));
 background-size:2px 2px,2px 2px,2px 2px,2px 2px,min(46%,90px) 2px,14px 2px,100% 100%;
 background-position:left 2px top 2px,right 2px top 2px,left 2px bottom 2px,right 2px bottom 2px,left 6px top 4px,right 10px top 4px,0 0;
 background-repeat:no-repeat;box-shadow:inset 0 0 0 2px var(--tk);transition:filter 60ms,padding 40ms}
.seg a:hover,.btn:hover,button:hover,.x:hover,input[type=file]:hover::file-selector-button{background-color:var(--tb);color:var(--tt);filter:brightness(1.13) saturate(1.05)}
.seg a:active,.btn:active:not(:disabled),button:active:not(:disabled),.x:active,input[type=file]:active::file-selector-button{
 background-image:linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),
 linear-gradient(transparent 0 0),linear-gradient(transparent 0 0),linear-gradient(rgb(0 0 0/.3) 0 4px,rgb(0 0 0/.08) 4px);
 box-shadow:inset 0 0 0 2px var(--tk);filter:brightness(.92);padding-top:2px;padding-bottom:0}
.seg a{--tb:#2f3a52;--tt:var(--soft)}
.seg a.act,button.go{--tb:#f2b51e;--tt:#2a1c04;text-shadow:0 1px 0 rgb(255 255 255/.35)}
button.go:hover{background-color:var(--tb);color:var(--tt)}
button.red{--tb:#d8392b;--tt:#fff}button.red:hover{background-color:var(--tb)}
button.grn,.btn.grn{--tb:#3aa53a}button.biru,.btn.biru{--tb:#1f8fc8}
.seg a.act{padding:2px 11px 0;background-image:linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(transparent 0 0),linear-gradient(transparent 0 0),linear-gradient(rgb(0 0 0/.22) 0 4px,transparent 4px)}
.seg a:focus-visible,.btn:focus-visible,button:focus-visible,.x:focus-visible{outline:2px solid var(--sun);outline-offset:2px;--tb:#4a5a80}
button:disabled,.btn:disabled{filter:grayscale(.6) brightness(.8)}
select,input,textarea{font:inherit;height:30px;padding:0 9px;border:0;border-radius:0;background:var(--pan3);color:var(--ink);clip-path:var(--px);box-shadow:var(--cekung)}
input,textarea{background:var(--bg)}
/* bingkai fokus mengikuti sudut berundak: titik di tiap sudut menutup celahnya */
input:focus,select:focus,textarea:focus{outline:0;box-shadow:inset 0 0 0 2px var(--sun);background:var(--sudut),var(--bg)}select:focus{background:var(--sudut),var(--pan3)}
select{box-shadow:var(--naik)}input[type=checkbox],input[type=radio]{clip-path:none;box-shadow:none}
input[type=file]{height:auto;padding:0;background:none;clip-path:none;box-shadow:none}
input[type=file]::file-selector-button{height:30px;margin-right:10px;padding:0 11px 2px;border:0;background:var(--pan3);color:var(--ink);font:inherit;font-weight:700;cursor:pointer;clip-path:var(--px)}
input[type=file]:hover::file-selector-button{background:var(--edge)}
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
.st i{width:8px;height:8px;background:#7d8aa8;flex:none}.st.on i{background:#4fce6c;box-shadow:0 0 5px #4fce6c;animation:led 2.6s steps(1,end) infinite}
tr:nth-child(3n+1) .st.on i{animation-duration:2.1s}tr:nth-child(3n+2) .st.on i{animation-duration:3.3s;animation-delay:-.7s}
/* lampu online berkedip seperti LED aktivitas switch: sebagian besar menyala, sesekali padam sekejap */
@keyframes led{0%{opacity:1}8%{opacity:.25}11%{opacity:1}46%{opacity:.3}48%{opacity:1}52%{opacity:.35}55%{opacity:1}83%{opacity:.25}85%{opacity:1}}
.diam .st.on i{animation:none}.st.on{color:var(--grn)}.st.off{color:var(--soft)}
.tag{display:inline-block;padding:0 7px;font-size:14px;font-weight:600;line-height:21px;white-space:nowrap}
.tag+.tag{margin-left:4px}a.tag:hover{text-decoration:none;filter:brightness(1.2)}
.s1{color:#ffc0b5;background:#5a1f29}.s2{color:#ffdc94;background:#4b3714}.s3{color:#d5dcec;background:var(--pan3)}.ok{color:#a9efe6;background:#17494a}.inf{color:#b9d8ff;background:#213f68}
.mt{display:inline-block;width:64px;height:10px;background:var(--bg);margin-right:8px;vertical-align:-1px}
.mt i{display:block;height:100%;background:#4fb0a8}.mt.w i{background:var(--sun)}.mt.d i{background:#e8483f}

.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:12px;align-items:start;flex:none}
.stack{display:grid;gap:12px}
/* halaman PC: kartu mengalir ke kolom yang seimbang (tidak ada lubang), urut dari yang paling penting */
.alir{columns:3 380px;column-gap:12px;flex:none}.alir>.panel{break-inside:avoid;margin-bottom:12px;display:block}
.alir+.cols{margin-top:0}.cols.rata{align-items:stretch}
.ph{display:flex;align-items:center;gap:8px;padding:8px 12px 6px}
.ph .muted{margin-left:auto;font-size:13px}
.pb{padding:4px 12px 12px}
.kv td{white-space:normal;overflow-wrap:anywhere;vertical-align:top;height:auto;padding:4px 12px}.kv td:first-child{width:36%;color:var(--soft)}
.kv tr:last-child td{border-bottom:0}
.more summary{cursor:pointer;color:var(--sun);width:max-content;max-width:100%;padding:2px 0;line-height:20px}.more ul{margin:2px 0 4px;padding-left:18px}
.rel td{white-space:normal;overflow-wrap:anywhere;height:auto;padding-top:5px;padding-bottom:5px}.rel .muted{font-weight:400}.rel th:last-child{text-align:right}
.ckb input{width:18px;height:18px;padding:0;margin:0;vertical-align:middle;accent-color:var(--sun)}button:disabled{opacity:.45;cursor:not-allowed}.list>form.in{margin:0}.sp.acts{display:flex;flex-wrap:wrap;gap:6px}
.idn{grid-template-columns:110px minmax(0,1fr)}.idn div{align-items:center}.idn img{background:#fff;padding:4px;object-fit:contain}.idn input[type=file]{height:auto;padding:5px;max-width:100%}
.out{margin:0}.out button{height:30px;padding:0 10px 2px}.siapa{flex:none;color:var(--soft);font-weight:600;white-space:nowrap;max-width:160px;overflow:hidden;text-overflow:ellipsis}
.kredit{margin:4px auto 0;color:var(--soft);font-size:12.5px;text-align:center;opacity:.85}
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

/* di dalam Dashboard halaman ini tampil di atas peta, tanpa kepala sendiri */
.sisip .hd{display:none}.sisip body{background:none}
/* perpindahan halaman menyambung: kepala tetap, panel berubah ukuran, wajah PC ikut pindah, isi menajam dari buram */
@view-transition{navigation:auto}
.hd{view-transition-name:kepala}.sum,.head{view-transition-name:pita}.list,.cmd,.head+.cols,.head+.alir{view-transition-name:panel}
::view-transition-group(*){animation-duration:.34s;animation-timing-function:cubic-bezier(.3,.9,.3,1)}
::view-transition-old(panel),::view-transition-new(panel),::view-transition-old(pita),::view-transition-new(pita){height:100%;width:100%;object-fit:none;object-position:top left;overflow:clip}
::view-transition-old(panel),::view-transition-old(pita){animation:pergi .18s ease-in both}
::view-transition-new(panel),::view-transition-new(pita){animation:datang .34s ease-out both}
::view-transition-old(kepala){display:none}::view-transition-new(kepala){animation:none}
::view-transition-group(orang){z-index:2}
@keyframes pergi{to{opacity:0;filter:blur(10px)}}@keyframes datang{from{opacity:0;filter:blur(12px)}}
main{transition:filter .2s,opacity .2s}.muat main{filter:blur(5px);opacity:.6;transition-delay:.12s}
.diam main{transition:none}.diam::view-transition-group(*),.diam::view-transition-old(*),.diam::view-transition-new(*){animation:none!important}

.nb{display:inline-block;min-width:18px;height:18px;line-height:18px;margin-left:5px;padding:0 4px;background:var(--red,#c0392b);color:#fff;font-size:12px;text-align:center;clip-path:var(--px)}
.kts{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;padding:14px}
.kt{display:flex;flex-direction:column;gap:4px;padding:14px 16px 16px;background:var(--pan2);color:var(--ink);clip-path:var(--px);box-shadow:var(--naik)}
.kt:hover{background:var(--pan3);text-decoration:none}.kt:active{box-shadow:var(--tekan);padding:16px 16px 14px}.kt b{font-size:17px}.kt span{color:var(--soft);font-size:14px;line-height:1.35}
.setcol{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:12px;margin-top:12px;align-items:start}
.acts .grp{min-width:110px;font-size:13px}.boxes{display:flex;flex-wrap:wrap;gap:4px 16px}.boxes .ck{margin:0}
.tk{display:flex;flex-wrap:wrap;gap:4px;align-items:center}.tk select{width:118px}.tk input{width:150px}
.pb h2{font-size:15px;margin:14px 0 6px}
.labels{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;margin-top:12px}
.lbl{display:flex;gap:10px;align-items:center;padding:8px 10px;background:#fff;color:#000;border:1px dashed #888}
.lbl svg{flex:none;width:96px;height:96px;stroke:none!important}.lbl div{display:flex;flex-direction:column;gap:1px;min-width:0;font-size:12px;line-height:1.3}.lbl b{font-size:17px}.lbl .muted{color:#444}
@media(max-width:1500px){.x1{display:none}.hd:has(.siapa) .ver{display:none}}
@media(max-width:1240px){.ver{display:none}.hd input{width:190px}}
@media(max-width:900px){
html,body{height:auto}body{display:block;background-attachment:fixed}
.hd{flex-wrap:wrap;padding:8px 12px 4px}.hd form{flex:1 1 170px}.hd input{width:100%;height:44px;font-size:16px}.menu{order:2;flex:1 0 100%;overflow-x:auto;scrollbar-width:none}
main{overflow:visible}.list>.in{display:block}.scroll{overflow-x:auto}.seg a,.btn,button,select,input,.rf>*,input[type=file]::file-selector-button{height:40px}input[type=file]{height:auto}
}
@media print{:root{color-scheme:light;--pan:#fff;--pan2:#eee;--pan3:#eee;--bg:#fff;--edge:#999;--gold:#999;--ink:#000;--soft:#333;--line:#ccc;--redtx:#a00;--grn:#060}
.hd,.seg,.rf,.btn,.noprint,.kredit{display:none}.labels{grid-template-columns:repeat(3,1fr);gap:4mm;margin:0}.lbl{break-inside:avoid}.lap .why{display:block}body,main,.list>.in{display:block;background:none}.panel,.panel>.in{clip-path:none}.scroll,.hist{overflow:visible;max-height:none}.tag{color:#000;background:#eee}}
/* semua lipatan (details) terbuka dan tertutup dengan animasi tinggi */
:root{interpolate-size:allow-keywords}
details::details-content{block-size:0;overflow:clip;opacity:0;transition:block-size .32s cubic-bezier(.3,.9,.3,1),opacity .22s,content-visibility .32s allow-discrete}
details[open]::details-content{block-size:auto;opacity:1}
.diam details::details-content{transition:none}
/* tombol menu utama bergaya lencana piksel (menggantikan pil yang bergeser) */
.menu{gap:4px}
.menu a{--tb:#2f3a52;--tt:var(--soft);height:32px;padding:0 12px 2px;background-color:var(--tb);color:var(--tt);text-shadow:0 2px 0 rgb(0 0 0/.35);text-decoration:none;
 background-image:linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),
 linear-gradient(rgb(255 255 255/.4) 0 0),repeating-linear-gradient(90deg,rgb(255 255 255/.45) 0 2px,transparent 2px 4px),
 linear-gradient(rgb(255 255 255/.13) 0 50%,transparent 50% calc(100% - 6px),rgb(0 0 0/.24) calc(100% - 6px));
 background-size:2px 2px,2px 2px,2px 2px,2px 2px,min(46%,90px) 2px,14px 2px,100% 100%;
 background-position:left 2px top 2px,right 2px top 2px,left 2px bottom 2px,right 2px bottom 2px,left 6px top 4px,right 10px top 4px,0 0;
 background-repeat:no-repeat;box-shadow:inset 0 0 0 2px var(--tk);transition:filter 60ms,padding 40ms}
.menu a:hover{background-color:var(--tb);color:#fff;filter:brightness(1.15) saturate(1.05);text-decoration:none}
.menu a.act{--tb:#f2b51e;--tt:#2a1c04;text-shadow:0 1px 0 rgb(255 255 255/.35)}.menu a.act:hover{color:var(--tt)}
.menu a:active{background-image:linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),linear-gradient(var(--tk) 0 0),
 linear-gradient(transparent 0 0),linear-gradient(transparent 0 0),linear-gradient(rgb(0 0 0/.3) 0 4px,rgb(0 0 0/.08) 4px);
 box-shadow:inset 0 0 0 2px var(--tk);filter:brightness(.92);padding:2px 12px 0}
.menu a:focus-visible{outline:2px solid var(--sun);outline-offset:2px;background-color:var(--tb);color:var(--tt)}
@media(max-width:900px){.menu{gap:4px}.menu a{height:40px;padding:0 10px 2px}.menu a:active{padding:2px 10px 0}}

"""

# Muat ulang tiap 2 menit, tetapi tidak saat pengguna sedang mengisi formulir. Posisi gulir dipertahankan.
JS = """
(function(){
var k='gulir:'+location.pathname+location.search,s=document.querySelector('.scroll')||document.querySelector('main'),dirty=false;
try{var v=sessionStorage.getItem(k);if(v)s.scrollTop=+v;}catch(x){}
addEventListener('pagehide',function(){try{sessionStorage.setItem(k,s.scrollTop);}catch(x){}});
document.addEventListener('input',function(){dirty=true;});
var d=document.querySelector('.more');
if(d)try{d.open=sessionStorage.getItem(k+':buka')=='1';d.addEventListener('toggle',function(){sessionStorage.setItem(k+':buka',d.open?'1':'0');});}catch(x){}
// di dalam Dashboard dan sedang ditutup: tidak perlu memuat ulang
function terbungkus(){try{return self!==top&&!top.document.documentElement.classList.contains('hal');}catch(x){return false;}}
// halaman lambat: isi menjadi buram sampai halaman berikutnya siap. Unduhan CSV tidak berpindah halaman.
function muat(){document.documentElement.classList.add('muat');setTimeout(function(){document.documentElement.classList.remove('muat');},15000);}
document.addEventListener('click',function(ev){var a=ev.target.closest&&ev.target.closest('a[href^="/"]');
if(a&&!ev.defaultPrevented&&!ev.ctrlKey&&!ev.metaKey&&!ev.shiftKey&&a.pathname!='/'&&!/\\.csv$/.test(a.pathname))muat();});
document.addEventListener('submit',function(ev){if(!ev.defaultPrevented)muat();});
// wajah PC yang diklik di daftar berpindah ke halaman PC itu, dan kembali lagi
function wajah(url){var m=/^\\/pc\\/([^/]+)/.exec(new URL(url).pathname);return m&&decodeURIComponent(m[1]);}
function namai(t,here,other){var m=wajah(here)||wajah(other);if(!t||!m||wajah(here)&&wajah(other))return;
var i=document.querySelector('main img[data-mac="'+CSS.escape(m)+'"]');if(!i)return;i.style.viewTransitionName='orang';t.finished.finally(function(){i.style.viewTransitionName='';});}
addEventListener('pageswap',function(ev){var a=ev.activation;if(ev.viewTransition&&a&&a.entry)namai(ev.viewTransition,location.href,a.entry.url);});
addEventListener('pagereveal',function(ev){var a=self.navigation&&navigation.activation;if(ev.viewTransition&&a&&a.from&&a.from.url)namai(ev.viewTransition,location.href,a.from.url);});
var f=document.querySelector('[data-reload]');
setInterval(function(){var a=document.activeElement;
if(terbungkus())return;
if(!dirty&&!document.querySelector('.cmd')&&!(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)))location.reload();},f?15000:120000);
})();
"""

ICONS = {
    "down": '<path d="M8 2v8M4.8 7 8 10.2 11.2 7M2.5 13.5h11"/>',
    "left": '<path d="M10 3 5 8l5 5"/>',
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


# aplikasi bisa dipasang di HP (PWA): manifest, ikon, dan service worker. Service worker hanya jalan di HTTPS atau localhost.
PWA_HEAD = ('<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#10141f"><link rel="icon" href="/ikon-192.png"><link rel="apple-touch-icon" href="/ikon-192.png"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="LOG-ROK"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><script>if("serviceWorker"in navigator&&isSecureContext)addEventListener("load",function(){navigator.serviceWorker.register("/sw.js").catch(function(){})})</script>')

OUT = '<form method="post" action="/keluar" class="out"><button title="Keluar dari LOG-ROK">Keluar</button></form>'


NAV = [("/", "Dashboard"), ("/nyala", "Online / Offline"), ("/masalah", "PC Bermasalah"), ("/inventaris", "Inventaris"), ("/jaringan", "Jaringan"),
       ("/keamanan", "Keamanan"), ("/tiket", "Tiket"), ("/lainnya", "Lainnya")]


# tombol Kembali di halaman PC: kembali ke daftar terakhir lengkap dengan sortir, filter, dan pencariannya.
# Disimpan di sessionStorage (per tab), jadi tetap benar walau halaman PC sempat menyimpan formulir.
BALIK_JS = ("<script>try{var B=sessionStorage,P=location.pathname;if(!/^\\/(pc\\/|login|akun)/.test(P))B.setItem('logrok-balik',P+location.search);"
            "addEventListener('DOMContentLoaded',function(){var a=document.querySelector('[data-balik]'),u=B.getItem('logrok-balik');"
            "if(a&&u){a.href=u;a.hidden=false}})}catch(x){}</script>")


def who_box():
    u = me()
    return f'<a class="siapa" href="/akun" title="Akun saya">{e(u["name"])}</a>' if ADMIN_PASS and u else ""


_PETUGAS = re.compile(r'<input([^>]*?)\sname="petugas"([^>]*)>')


def lock_officer(body):
    """Petugas yang login dengan akunnya sendiri: kolom "Nama petugas" terisi namanya dan tidak bisa diganti."""
    u = me()
    if not u or u["username"] == ADMIN_USER:
        return body

    def fix(m):
        attrs = re.sub(r'\svalue="[^"]*"', "", m.group(1) + m.group(2))
        return f'<input{attrs} name="petugas" value="{e(u["name"])}" readonly title="Tercatat atas nama akun Anda">'
    return _PETUGAS.sub(fix, body)


def page(title, body, active="", q=""):
    body = lock_officer(body)
    if active in ("/log", "/agent", "/pengaturan", "/cpu", "/cetak"):
        active = "/lainnya"
    try:
        with db() as c:
            baru = c.execute("SELECT COUNT(*) AS n FROM tickets WHERE status='baru'").fetchone()["n"]
    except Exception:
        baru = 0
    links = "".join(f'<a href="{u}"{cur(u == active)}>{t}{f" <b class=nb>{baru}</b>" if u == "/tiket" and baru else ""}</a>' for u, t in NAV)
    target = active if active in ("/inventaris", "/masalah", "/agent", "/jaringan", "/keamanan", "/tiket") else "/nyala"
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>{e(title)} · {APP}</title>{PWA_HEAD}{BALIK_JS}
<noscript><meta http-equiv="refresh" content="120"></noscript><script>(function(c){{if(self!==top)c.add("sisip");try{{if(localStorage.getItem("logrok-diam")=="1")c.add("diam")}}catch(x){{}}}})(document.documentElement.classList)</script>
<link rel="expect" href="#akhir" blocking="render"><style>{CSS}</style></head><body>
<header class="hd"><a class="brand" href="/" title="{APP_LONG}"><img class="f" data-logo alt="" width="34" height="34">{APP}</a>
<nav class="menu" aria-label="Menu utama">{links}</nav><span class="ver">v{VERSION}, data {fmt_local(now_utc(), "%d-%m-%Y %H:%M")}</span>{who_box()}{OUT if ADMIN_PASS else ""}
<form action="{target}" role="search"><input type="search" name="q" value="{e(q)}" aria-label="Cari PC" placeholder="Cari nama, IP, MAC, serial, user"></form></header>
<main>{body}</main><script src="/orang.js"></script><script>{JS}</script><i id="akhir"></i></body></html>"""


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
    return '<span class="st on"><i></i>Online</span>' if on else '<span class="st off"><i></i>Offline</span>'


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


_assets = {}   # nama -> (mtime, isi, etag, isi gzip atau None)


def _asset_entry(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    mt = os.path.getmtime(path)
    got = _assets.get(name)
    if not got or got[0] != mt:
        with open(path, "rb") as f:
            data = f.read()
        packed = gzip.compress(data, 6) if name.endswith((".js", ".html", ".css", ".json", ".webmanifest", ".svg")) else None
        got = _assets[name] = (mt, data, '"' + hashlib.sha1(data).hexdigest()[:20] + '"', packed)
    return got


def asset(name):
    """File tampilan di folder yang sama dengan app.py. Dashboard tidak mengambil apa pun dari internet.
    Isinya disimpan di memori dan baru dibaca ulang bila filenya berubah."""
    return _asset_entry(name)[1]


def static(start_response, environ, name, ctype, cache="no-cache"):
    """Kirim file tampilan dengan ETag: browser cukup bertanya "masih sama?" dan menerima 304 tanpa isi."""
    _, data, tag, packed = _asset_entry(name)
    head = {"ETag": tag, "Cache-Control": cache, "Vary": "Accept-Encoding"}
    if environ.get("HTTP_IF_NONE_MATCH") == tag:
        return _resp(start_response, 304, b"", ctype, head)
    if packed is not None and "gzip" in environ.get("HTTP_ACCEPT_ENCODING", ""):
        head["Content-Encoding"] = "gzip"
        return _resp(start_response, 200, packed, ctype, head, zip_ok=False)
    return _resp(start_response, 200, data, ctype, head, zip_ok=False)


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
    with db() as d:
        inet = inet_target(settings(d))
    for c in overview():
        inv = c["_inv"]
        pg = c["_health"].get("ping") or {}
        r = pg.get(inet) if inet else None
        g, gip = pg.get("gateway"), str((c["_health"].get("net") or {}).get("gateway") or "")[:39]
        spec = [short_cpu(inv.get("cpu")) if inv.get("cpu") else "", f"RAM {num(inv['ram_gb'])} GB" if inv.get("ram_gb") else ""]
        spec += [f"{d.get('type') or 'Disk'} {num(d.get('size_gb'))} GB" for d in inv.get("disks") or []]
        spec.append(inv.get("os_name") or "")
        pcs.append({
            "mac": c["mac"], "name": c["hostname"] or c["mac"], "ip": c["ip"] or "", "role": c["role"], "note": c["note"] or "",
            "user": c["username"] or "", "seen": sec(c["last_seen"]), "prob": c["problems"],
            "inv": ", ".join(str(x) for x in spec if x),
            # tombol Ingatkan restart: bisa, agent lama, atau tidak tersedia; "cmd" = perintah yang sedang berjalan
            "ingat": "" if not ADMIN_PASS else "bisa" if can_command(c["agent_version"]) else "lama", "cmd": active.get(c["mac"], ""),
            "cari": " ".join(str(inv.get(k) or "") for k in ("serial", "model", "manufacturer", "bedesk_id")),
            "ss": sorted(([sec(x["start"]), sec(x["end_ts"])] for x in c["_sess"]), key=lambda x: x[0]),
            "net": [_num(r.get("ms")), _num(r.get("loss")) or 0] if isinstance(r, dict) else None,
            # ping ke gateway: [alamat gateway, ms, loss]; ms/loss None bila agent belum melaporkan
            "gw": [gip, _num(g.get("ms")), _num(g.get("loss")) or 0] if isinstance(g, dict) else ([gip, None, None] if gip else None),
        })
    if is_guest():   # tamu hanya melihat peta, daftar, dan uptime: rincian PC tidak dikirim sama sekali
        for p in pcs:
            p.update(ip="", note="", user="", inv="", cari="", ingat="", cmd="", net=None, gw=None,
                     prob=[[1, ""]] if any(x[0] == 1 for x in p["prob"]) else [])
        inet = ""
    return {"now": int(now_utc().timestamp()), "tz": TZ.utcoffset(None).total_seconds() / 3600, "watt": WATT, "tarif": TARIF,
            "long": LONG_HOURS, "pcs": pcs, "login": bool(ADMIN_PASS), "tamu": is_guest(), "inet": inet}


# Kolom tabel Nyala / Mati yang bisa diurutkan: kunci -> (fungsi urut, urutan pertama menurun?)
def _ts_key(c):
    t = c["on_since"] if c["online"] and c["on_since"] else parse(c["last_seen"])
    return t.timestamp() if t else 0


POWER_SORT = {
    "status": (lambda c: (c["online"], (c["hostname"] or "").lower()), True),
    "nama": (lambda c: (c["hostname"] or c["mac"] or "").lower(), False),
    "ip": (lambda c: ip_int(c["ip"]) if c["ip"] and IP_RE.fullmatch(c["ip"]) else -1, False),
    "mac": (lambda c: c["mac"] or "", False),
    "sejak": (_ts_key, True),
    "uptime": (lambda c: c["on_dur"].total_seconds() if c["online"] and c["on_dur"] else -1, True),
    "jam": (lambda c: c["hours"], True),
    "kwh": (lambda c: c["kwh"], True),
    "maks": (lambda c: c["longest"].total_seconds() if c["longest"] else 0, True),
    "tanda": (lambda c: ({"matikan": 4, "konfirmasi": 3, "pernah-24j": 2}.get(c["flag"], 0), len(c["problems"])), True),
    "jenis": (lambda c: (ROLE_TEXT.get(c["role"], c["role"]), (c["note"] or "").lower()), False),
}


def sort_head(text, key, srt, desc, base):
    """Judul kolom yang bisa diklik untuk mengurutkan; klik lagi membalik urutan."""
    if key == srt:
        nd, arrow = ("0" if desc else "1"), (" ▼" if desc else " ▲")
    else:
        nd, arrow = ("1" if POWER_SORT[key][1] else "0"), ""
    return f'<a class="srt{" on" if key == srt else ""}" href="{e(base)}&amp;s={key}&amp;d={nd}">{text}{arrow}</a>'


def render_power(flt, q, pg=1, srt="", dsc=""):
    comps = overview()
    n_on = sum(c["online"] for c in comps)
    n_mat = sum(c["flag"] == "matikan" for c in comps)
    n_konf = sum(c["flag"] == "konfirmasi" for c in comps)
    n_pel = sum(c["role"] == "pelayanan" for c in comps)
    n_prob = sum(any(p[0] == 1 for p in c["problems"]) for c in comps)
    waste = sum(c["kwh"] for c in comps if c["role"] != "pelayanan" and c["long_count"])
    filters = {
        "semua": ("Semua", lambda c: True),
        "nyala": ("Online", lambda c: c["online"]),
        "tindakan": ("Perlu tindakan", lambda c: c["flag"] in ("matikan", "konfirmasi")),
        "pelayanan": ("Pelayanan", lambda c: c["role"] == "pelayanan"),
        "belum": ("Belum ditentukan", lambda c: c["role"] == "belum"),
    }
    flt = flt if flt in filters else "semua"
    shown = [c for c in comps if filters[flt][1](c) and match(c, q)]
    order = {"matikan": 0, "konfirmasi": 1, "pernah-24j": 2, "": 3, "ok-pelayanan": 4}
    shown.sort(key=lambda c: (order.get(c["flag"], 3), not c["online"], (c["hostname"] or "").lower()))
    srt = srt if srt in POWER_SORT else "uptime"   # bawaan: yang online dulu, uptime terlama di atas
    desc = (dsc == "1") if dsc in ("0", "1") else bool(srt and POWER_SORT[srt][1])
    if srt:   # urutan bawaan di atas jadi penentu kedua untuk nilai yang sama
        shown.sort(key=POWER_SORT[srt][0], reverse=desc)
    total = len(shown)
    base = f"/nyala?f={flt}&q={quote(q)}"
    shown, pager = paginate(shown, pg, base + (f"&s={srt}&d={int(desc)}" if srt else ""))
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
    keep = f"&s={srt}&d={int(desc)}" if srt else ""
    fl = seg([(f"/nyala?f={k}&q={quote(q)}{keep}", t, k == flt) for k, (t, _) in filters.items()])

    def sh(text, key):
        return sort_head(text, key, srt, desc, base)
    heads = [(sh("Status", "status"), ""), (sh("Nama PC", "nama"), ""), (sh("IP", "ip"), ""), (sh("MAC", "mac"), "x1"),
             (sh("Sejak / terakhir", "sejak"), "", "PC nyala: jam mulai menyala. PC mati (abu-abu): jam terakhir terlihat."),
             (sh("Uptime", "uptime"), "r", f"Lama PC menyala tanpa terputus sampai sekarang. Berisi - bila PC mati. Merah bila {LONG_HOURS} jam atau lebih, kecuali PC pelayanan. (hr = hari, j = jam, m = menit)"),
             (sh("Jam 7 hari", "jam"), "r", "Total jam nyala dalam 7 hari terakhir."),
             (sh("kWh 7 hari", "kwh"), "r x1", f"Perkiraan listrik 7 hari: jam nyala x {WATT:g} watt. Bukan hasil pengukuran."),
             (sh("Uptime maks", "maks"), "r", "Sesi nyala terpanjang tanpa terputus dari riwayat 7 hari terakhir, termasuk yang sedang berjalan. (hr = hari, j = jam, m = menit)"),
             (sh("Tanda", "tanda"), "", "Peringatan nyala terlalu lama dan jumlah masalah di PC itu."), (sh("Jenis PC dan catatan", "jenis"), "")]
    empty = ("Tidak ada PC yang cocok. Ubah filter atau kata pencarian." if comps
             else "Belum ada PC terdaftar. Jalankan install-agent.bat sebagai administrator di PC klien.")
    body = f"""<div class="sum">
<a href="/nyala?f=semua"><b>{len(comps)}</b>terdaftar</a>
<a class="g" href="/nyala?f=nyala"><b>{n_on}</b>online</a>
<a class="{'d' if n_mat else ''}" href="/nyala?f=tindakan" title="PC biasa yang nyala 24 jam atau lebih"><b>{n_mat}</b>harus dimatikan</a>
<a class="{'w' if n_konf else ''}" href="/nyala?f=tindakan" title="Nyala 24 jam atau lebih dan jenisnya belum ditentukan"><b>{n_konf}</b>perlu konfirmasi</a>
<a href="/nyala?f=pelayanan"><b>{n_pel}</b>pelayanan</a>
<a class="{'d' if n_prob else ''}" href="/masalah"><b>{n_prob}</b>bermasalah tinggi</a>
<div title="Pemakaian 7 hari PC non-pelayanan yang pernah nyala 24 jam atau lebih"><b>{waste:.0f} kWh</b>Rp {rupiah(waste * TARIF)} / 7 hari</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>Online / Offline</h1>{fl}</div>
{grid(heads, "".join(rows), empty)}
<div class="bar foot"><span>{total} PC</span>{pager}<span class="sp">Mati = {OFFLINE_MIN} menit tanpa kabar. Daya {WATT:.0f} W per PC. Dimuat ulang tiap 2 menit.</span></div></div></section>"""
    return page("Online / Offline", body, "/nyala", q)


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


CMD_CLASS = {"selesai": "ok", "batal": "s3", "kedaluwarsa": "s3", "gagal": "s1", "hitung-mundur": "s2", "restart": "s2", "berjalan": "s2", "ditunda": "s3"}
DEFAULT_MESSAGE = ("Komputer ini sudah lama menyala dan perlu di-restart agar tetap lancar. Mohon simpan pekerjaan Anda, tutup semua aplikasi, "
                   "lalu pilih Start > Power > Restart. Terima kasih.")


def csrf_field(mac):
    return f'<input type="hidden" name="kunci" value="{CSRF}"><input type="hidden" name="mac" value="{e(mac)}">'


def command_panel(c, cmds, why):
    """Panel di halaman detail PC: status perintah berjalan, tombol tindakan, dan riwayat."""
    mac, act = c["mac"], next((x for x in cmds if x["status"] in CMD_ACTIVE), None)
    if act:
        info = {
            "menunggu": "Menunggu agent mengambil perintah, biasanya paling lama 6 menit.",
            "dikirim": "Sudah diterima agent.",
            "berjalan": "Sedang dikerjakan di PC. Hasilnya muncul di sini.",
            "hitung-mundur": f"Hitung mundur sampai sekitar pukul {fmt_local(act['restart_at'], '%H:%M')}.",
            "restart": "PC sedang restart. Menunggu PC melapor menyala lagi.",
        }[act["status"]]
        stop = (f'<form method="post" action="/perintah/batal">{csrf_field(mac)}<input type="hidden" name="id" value="{act["id"]}">'
                f'<button>Batalkan</button></form>') if act["status"] in CMD_CANCEL else ""
        top = (f'<div data-reload="1"><div class="acts"><b>{CMD_TEXT[act["kind"]]}</b>{tag(act["status"], CMD_CLASS.get(act["status"], "inf"))}{stop}</div>'
               f'<p class="why">{info} Petugas: {e(act["officer"])}.</p></div>')
    else:
        groups = [("Pengguna", (("pesan", "Kirim pesan restart"), ("restart", "Restart"), ("logoff", "Logoff"))),
                  ("Perbaikan cepat", (("printer", "Perbaiki printer"), ("jaringan", "Perbaiki jaringan"), ("disk", "Bersihkan disk"), ("update", "Windows Update"))),
                  ("Ubah setelan", (("nama", "Ganti nama PC"), ("ip", "Ganti IP")))]
        rows = ""
        for title, kinds in groups:
            links = "".join(f'<a class="btn" href="/perintah?mac={quote(mac)}&amp;k={k}">{t}</a>' for k, t in kinds if not why[k])
            if links:
                rows += f'<div class="acts"><span class="muted grp">{title}</span>{links}</div>'
        shown = [k for _, ks in groups for k, _ in ks]
        notes = "".join(f'<p class="why">{e(t)}</p>' for t in dict.fromkeys(why[k] for k in shown if why[k]))
        top = rows + notes
    rows = "".join(f"<tr><td>{fmt_local(x['created'])}</td><td>{CMD_TEXT.get(x['kind'], x['kind'])}</td><td>{e(x['officer'])}</td>"
                   f"<td>{tag(x['status'], CMD_CLASS.get(x['status'], 'inf'), x['detail'] or '')}"
                   f"{'<br><span class=muted>' + e(x['detail']) + '</span>' if x['detail'] and x['kind'] in CMD_TASK else ''}</td></tr>" for x in cmds)
    hist = history(("Waktu", "Perintah", "Petugas", "Hasil"), rows, "") if cmds else ""
    return panel("Tindakan jarak jauh", f'<div class="pb">{top}</div>{hist}')


PREFIXES = [(24, "255.255.255.0 (/24)"), (23, "255.255.254.0 (/23)"), (22, "255.255.252.0 (/22)"), (21, "255.255.248.0 (/21)"),
            (20, "255.255.240.0 (/20)"), (16, "255.255.0.0 (/16)"), (25, "255.255.255.128 (/25)"), (26, "255.255.255.192 (/26)"),
            (27, "255.255.255.224 (/27)"), (28, "255.255.255.240 (/28)")]


def mask_prefix(mask):
    try:
        return sum(bin(int(x)).count("1") for x in str(mask).split(".")) if IP_RE.fullmatch(str(mask)) else 24
    except ValueError:
        return 24


def render_command(mac, kind, error="", form=None):
    """Halaman konfirmasi sebelum perintah dibuat."""
    form = form or {}
    c = next((x for x in overview() if x["mac"] == mac), None)
    if not c or kind not in CMD_TEXT or kind in ("matikan", "umum"):
        return None
    with db() as d:
        expire_commands(d, now_utc())
        why = command_block(d, c, kind)
    name = e(c["hostname"] or mac)
    net = c["_health"].get("net") or {}
    err = f'<div class="warn red" role="alert">{e(error or why)}</div>' if error or why else ""
    who = f'{e(c["username"])}' if c["username"] else "tidak ada pengguna login pada laporan terakhir"
    facts = kv([("PC", f'<b>{name}</b> <span class="mono">{e(c["ip"])}</span>'), ("Catatan", e(c["note"])),
                ("Pengguna", who), ("Uptime", fmt_dur(c["on_dur"]))])
    officer = (f'<label for="pt">Nama petugas</label><input id="pt" name="petugas" required maxlength="60" autocomplete="name" '
               f'value="{e(form.get("petugas", ""))}">')
    back = f'<a class="btn" href="/pc/{e(mac)}">Kembali</a>'
    start = f'<form method="post" action="/perintah" class="set">{csrf_field(mac)}<input type="hidden" name="k" value="{kind}">{officer}'

    def box(name_, label, req=False):
        return (f'<span></span><label class="ck"><input type="checkbox" name="{name_}" value="1"{" required" if req else ""}'
                f'{" checked" if form.get(name_) == "1" else ""}><span>{label}</span></label>')
    if why:
        fields = f'<div class="acts">{back}</div>'
    elif kind == "pesan":
        text = e(form.get("pesan") or DEFAULT_MESSAGE)
        fields = f"""{start}<label for="ps">Pesan</label><textarea id="ps" name="pesan" required maxlength="300">{text}</textarea>
<span></span><div><button class="go">Kirim pesan</button>{back}</div></form>
<p class="why">Pesan muncul di layar PC dalam sekitar 6 menit. PC tidak di-restart otomatis.</p>"""
    elif kind in ("restart", "logoff"):
        pick = str(form.get("menit") or 10)
        opts = "".join(f'<option value="{m}"{" selected" if str(m) == pick else ""}>{m} menit</option>' for m in CMD_DELAYS)
        what = "Restart menutup" if kind == "restart" else "Logoff menutup"
        fields = f"""<div class="warn"><b>Hubungi pengguna PC ini sebelum melanjutkan</b>
{what} semua aplikasi secara paksa. Pekerjaan yang belum disimpan akan hilang.
<ol><li>Minta pengguna menyimpan semua dokumen dan input di aplikasi.</li><li>Minta pengguna menutup semua aplikasi.</li>
<li>Pastikan PC tidak sedang dipakai mencetak, menyalin file, atau melayani pasien.</li></ol></div>
{start}<label for="mn">Hitung mundur</label><select id="mn" name="menit">{opts}</select>
{box("diingatkan", "Saya sudah mengingatkan pengguna untuk menyimpan dokumen dan menutup aplikasi.", True)}
<span></span><div><button class="red">{'Restart' if kind == 'restart' else 'Logoff pengguna di'} {name}</button>{back}</div></form>
<p class="why">Hitung mundur dimulai saat agent menerima perintah, dalam sekitar 6 menit. Peringatan tampil di layar PC, dan Anda bisa membatalkannya dari halaman PC ini.</p>"""
    elif kind == "printer":
        fields = f"""{start}<span></span><div><button class="go">Perbaiki printer</button>{back}</div></form>
<p class="why">Menghentikan layanan Print Spooler, menghapus antrean cetak yang macet, lalu menyalakannya lagi. Dokumen yang sedang mengantre ikut terhapus;
minta pengguna mencetak ulang. Selesai dalam beberapa detik.</p>"""
    elif kind == "jaringan":
        fields = f"""{start}{box("winsock", "Reset Winsock juga (untuk internet/aplikasi yang tidak bisa tersambung sama sekali; berlaku setelah PC di-restart)")}
<span></span><div><button class="go">Perbaiki jaringan</button>{back}</div></form>
<p class="why">Membersihkan cache DNS dan, bila PC memakai DHCP, meminta IP baru. Koneksi bisa terputus beberapa detik.</p>"""
    elif kind == "disk":
        fields = f"""{start}{box("recycle", "Kosongkan Recycle Bin semua pengguna (file di dalamnya terhapus permanen)")}
<span></span><div><button class="go">Bersihkan disk</button>{back}</div></form>
<p class="why">Menghapus file sementara Windows dan pengguna yang lebih lama dari 2 hari, serta cache unduhan Windows Update. Dokumen pengguna tidak disentuh.
Hasilnya (berapa GB yang kembali) muncul di halaman PC.</p>"""
    elif kind == "update":
        fields = f"""{start}<span></span><div><button class="go">Jalankan Windows Update</button>{back}</div></form>
<p class="why">Meminta Windows mencari dan mengunduh update sekarang, lalu memperbarui kebijakan (gpupdate). Pemasangan dan restart tetap mengikuti jadwal Windows di PC itu.</p>"""
    elif kind == "nama":
        fields = f"""{start}<label for="nn">Nama baru</label><input id="nn" name="nama" required maxlength="15" pattern="[A-Za-z0-9-]{{1,15}}" class="mono"
value="{e(form.get('nama') or c['hostname'] or '')}" style="text-transform:uppercase">
{box("yakin", "Saya mengerti nama baru berlaku setelah PC di-restart.", True)}
<span></span><div><button class="go">Ganti nama</button>{back}</div></form>
<p class="why">Maksimal 15 karakter: huruf, angka, dan tanda minus. Riwayat PC tetap tersambung karena LOG-ROK mengenali PC dari MAC.
Kirim pesan restart atau restart dari jauh setelahnya agar nama baru berlaku. Hanya untuk PC workgroup; PC domain ganti nama lewat Active Directory.</p>"""
    elif kind == "ip":
        static = form.get("mode", "static" if net.get("dhcp") is False else "dhcp") == "static"
        pf = int(form.get("prefix") or mask_prefix(net.get("subnet")))
        popt = "".join(f'<option value="{p}"{" selected" if p == pf else ""}>{t}</option>' for p, t in PREFIXES)
        dns = [str(x) for x in net.get("dns") or []] + ["", ""]
        val = {"ip": form.get("ip") or c["ip"] or "", "gateway": form.get("gateway") or net.get("gateway") or "",
               "dns1": form.get("dns1") or dns[0], "dns2": form.get("dns2") or dns[1]}
        fields = f"""<div class="warn"><b>Perubahan IP bisa memutus PC dari jaringan</b>
Setelah IP baru dipasang, agent mencoba menghubungi server LOG-ROK. Kalau tidak berhasil dalam 2 menit, setelan lama dikembalikan otomatis.
Sekarang: <span class="mono">{e(c['ip'])}</span>, {'DHCP' if net.get('dhcp') else 'IP statis'}, gateway <span class="mono">{e(net.get('gateway') or '-')}</span>.</div>
{start}<span>Cara</span><div class="boxes"><label class="ck"><input type="radio" name="mode" value="dhcp"{"" if static else " checked"}><span>Otomatis (DHCP)</span></label>
<label class="ck"><input type="radio" name="mode" value="static"{" checked" if static else ""}><span>IP statis</span></label></div>
<label for="ia">IP</label><input id="ia" name="ip" class="mono" value="{e(val['ip'])}" maxlength="15">
<label for="ib">Subnet mask</label><select id="ib" name="prefix">{popt}</select>
<label for="ic">Gateway</label><input id="ic" name="gateway" class="mono" value="{e(val['gateway'])}" maxlength="15">
<label for="id1">DNS 1</label><input id="id1" name="dns1" class="mono" value="{e(val['dns1'])}" maxlength="15">
<label for="id2">DNS 2</label><input id="id2" name="dns2" class="mono" value="{e(val['dns2'])}" maxlength="15" placeholder="boleh kosong">
{box("yakin", "Saya sudah memastikan IP ini kosong dan sesuai jaringan ruangan PC ini.", True)}
<span></span><div><button class="red">Ganti IP {name}</button>{back}</div></form>
<p class="why">Untuk DHCP, kolom IP sampai DNS diabaikan. Kalau PC dikunci ke IP tertentu di Pengaturan PC ini, ubah juga kuncinya setelah berhasil.</p>"""
    body = f"""<section class="panel cmd"><div class="in"><div class="ph"><h1>{CMD_TEXT[kind]}</h1></div>{facts}<div class="pb">{err}{fields}</div></div></section>"""
    return page(f"{CMD_TEXT[kind]} {c['hostname'] or mac}", body)


def printer_text(inv):
    """Printer default saja; sisanya muncul setelah diklik."""
    ps = [p for p in inv.get("printers") or [] if isinstance(p, dict)]
    if not ps:
        return "-"

    def one(p):
        return e(p.get("name")) + (" (jaringan)" if p.get("network") else "")
    main = [p for p in ps if p.get("default")][:1]
    rest = [p for p in ps if p not in main]
    head = f"<b>{one(main[0])}</b> (default)" if main else "Printer default belum diketahui"
    if not rest:
        return head
    items = "".join(f"<li>{one(p)}</li>" for p in rest)
    return f'{head}<details class="more"><summary>Lihat {len(rest)} printer{" lain" if main else ""}</summary><ul>{items}</ul></details>'


def reliability_panel(inv):
    if not isinstance(inv.get("reliability"), dict):
        return panel("Reliability Monitor", '<p class="why">Belum ada data. Perlu agent versi 1.3 atau lebih baru.</p>', pad=True)
    index, items = reliability(inv)
    score = "-" if index is None else f"{index:.1f} dari 10".replace(".", ",") + ' <span class="muted">(10 = paling stabil)</span>'
    rows = "".join(f"<tr><td>{e(x['name'])}<br><span class=muted>{REL_TEXT[x['kind']]}, terakhir {fmt_local(x['last'])}</span></td><td class=r>{x['count']}x</td></tr>"
                   for x in items)
    facts = kv([("Indeks stabilitas", score), ("Blue screen", e(inv.get("bsod_7d", "-"))), ("Mati mendadak", e(inv.get("unexpected_shutdown_7d", "-")))])
    return panel("Reliability Monitor", f'{facts}<div class="rel">{history(("Kejadian", "Jumlah"), rows, "Tidak ada aplikasi crash atau update gagal.")}</div>', "7 hari terakhir")


def render_identity(error="", form=None, saved=False, which="", info=""):
    with db() as c:
        cur_id = identity(c)
    val = {k: (form or cur_id).get(k, "") for k in ID_FIELDS}
    hint = {"org": "mis. nama lengkap RSUD", "unit": "mis. Instalasi Teknologi Informasi", "contact": "mis. ext. 123 / WA kantor"}
    rows = "".join(f'<label for="i{k}">{x[0]}</label><input id="i{k}" name="{k}" value="{e(val[k])}" maxlength="{x[1]}" placeholder="{hint[k]}"'
                   f'{" required" if x[2] else ""}>' for k, x in ID_FIELDS.items())
    src = f' src="data:image/png;base64,{e(cur_id["logo"])}"' if cur_id["logo"] else " hidden"
    drop = '<label class="ck"><input type="checkbox" name="hapus_logo" value="1"><span>Hapus logo</span></label>' if cur_id["logo"] else ""
    note = ""
    if not which:
        note = f'<div class="warn red" role="alert">{e(error)}</div>' if error else ('<p class="why" role="status"><b>Tersimpan.</b></p>' if saved else "")
    body = f"""<section class="panel cmd"><div class="in"><div class="ph"><h1>Pengaturan</h1></div><div class="pb">{note}
<p class="why"><b>Identitas instansi.</b> Cukup diisi sekali. Dipakai otomatis di semua pengingat dan peringatan restart pada PC pengguna.</p>
<form method="post" action="/pengaturan" class="set idn"><input type="hidden" name="kunci" value="{CSRF}">{rows}
<label for="ilogo">Logo</label><div><img id="lg" alt="Logo" width="64" height="64"{src}><input id="ilogo" type="file" accept="image/png,image/jpeg"><input type="hidden" name="logo" id="lgv">{drop}</div>
<span></span><div><button class="go">Simpan</button></div></form>
<p class="why">Jendela resmi ini perlu agent 1.4. Agent 1.1 sampai 1.3 masih menampilkan kotak pesan lama.</p></div></div></section>
<div class="setcol">{settings_panels(error if which else "", info, which)}</div>
<p class="kredit">{APP} v{VERSION} · {e(CREDIT)}</p>
<script>document.getElementById('ilogo').onchange=function(){{var f=this.files[0];if(!f)return;var u=URL.createObjectURL(f),i=new Image();
i.onload=function(){{var c=document.createElement('canvas'),s=Math.min(160/i.width,160/i.height);c.width=c.height=160;
c.getContext('2d').drawImage(i,(160-i.width*s)/2,(160-i.height*s)/2,i.width*s,i.height*s);var d=c.toDataURL('image/png');
document.getElementById('lgv').value=d;var g=document.getElementById('lg');g.src=d;g.hidden=false;URL.revokeObjectURL(u);}};
i.onerror=function(){{alert('Gambar tidak bisa dibaca. Pakai PNG atau JPG.');}};i.src=u;}};</script>"""
    return page("Pengaturan", body, "/pengaturan")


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
        tix = d.execute("SELECT * FROM tickets WHERE mac=? ORDER BY id DESC LIMIT 10", (mac,)).fetchall()
        sett = settings(d)
    day, week = usage()
    now = now_utc()
    h, inv = c["_health"], c["_inv"]
    x = extra_of(c)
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
    if x.get("komp"):
        probs += (f'<form method="post" action="/komponen/ok" class="acts">{form_key()}<input type="hidden" name="mac" value="{e(mac)}">'
                  '<button>Komponen sudah dicek</button></form>')

    def disk_c():
        try:
            a, b = float(h.get("c_free_gb")), float(h.get("c_total_gb"))
            return f"{meter(100 - a / b * 100, 80, 100 - DISK_MIN_PCT)}sisa {a:.1f} dari {b:.0f} GB ({a / b * 100:.0f}%)"
        except (TypeError, ValueError, ZeroDivisionError):
            return "-"

    since = (f'sejak {fmt_local(c["on_since"])} ({fmt_dur(c["on_dur"])})' if c["online"] else f'terakhir terlihat {fmt_local(c["last_seen"])}')
    disks = "<br>".join(f"{e(dd.get('model'))}, {e(dd.get('type'))} {num(dd.get('size_gb'))} GB, {e(dd.get('health'))}"
                        for dd in inv.get("disks") or [])
    monitors = "<br>".join(f"{e(m.get('maker'))} {e(m.get('name'))}, SN <span class=mono>{e(m.get('serial'))}</span>" for m in inv.get("monitors") or [])
    office = "<br>".join(f"{e(o.get('name'))} {e(o.get('version'))} {yesno(o.get('activated'))}" for o in inv.get("office") or [])
    ipflag = ""
    if c["expected_ip"]:
        ipflag = " " + (tag(f"seharusnya {c['expected_ip']}", "s1") if c["ip"] != c["expected_ip"] else tag("sesuai kunci", "ok"))
    other_macs = ", ".join(str(m) for m in net.get("all_macs") or [] if m != c["mac"])
    windows = (f"{e(inv.get('os_name'))} {e(inv.get('os_version'))} (build {e(inv.get('os_build'))}) {yesno(inv.get('win_activated'))}" if inv else "-")
    setform = f"""<form method="post" action="/role" class="set"><input type="hidden" name="mac" value="{e(c['mac'])}">
<label for="role">Jenis PC</label><select id="role" name="role">{role_options(c, ROLE_TEXT)}</select>
<label for="note">Catatan</label><input id="note" name="note" value="{e(c['note'])}" maxlength="100" placeholder="mis. Loket 1, Ruang Arsip">
<label for="eip">Kunci IP</label><input id="eip" class="mono" name="expected_ip" value="{e(c['expected_ip'])}" placeholder="kosong = tidak dikunci">
<label for="usb">Flashdisk</label><select id="usb" name="usb">{"".join(f'<option value="{k}"{" selected" if x.get("usb", "ikut") == k else ""}>{t}</option>' for k, t in USB_PC.items())}</select>
<label for="thn">Tahun pengadaan</label><input id="thn" name="tahun" inputmode="numeric" maxlength="4" value="{e(x.get('tahun') or '')}" placeholder="mis. 2019, untuk saran peremajaan">
<span></span><div><button class="go">Simpan</button><button name="expected_ip_now" value="1">Kunci ke {e(c['ip'] or 'IP sekarang')}</button></div></form>
<p class="why">Flashdisk sekarang: {'diblokir' if usb_blocked(sett, c) else 'diizinkan'}{'' if ver(c['agent_version']) >= NEW_AGENT else ' (berlaku setelah agent 1.5)'}.</p>"""
    health = kv([
        ("CPU", f"{meter(h.get('cpu_pct'))}{num(h.get('cpu_pct'))}%"),
        ("RAM terpakai", f"{meter(h.get('ram_pct'))}{num(h.get('ram_pct'))}% dari {num(h.get('ram_total_gb'), '{:.1f}')} GB"),
        ("Disk C:", disk_c()),
        ("User login", e(c['username'])),
        ("Boot terakhir", fmt_local(c['last_boot'])),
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
    ] + net_rows(c, day, week, sett))
    inventory = kv([
        ("Merek / model", e(f"{inv.get('manufacturer') or ''} {inv.get('model') or ''}".strip())),
        ("Serial number", f"<span class=mono>{e(inv.get('serial') or '-')}</span>"), ("BeDesk ID", bedesk_text(inv)), ("BIOS", e(inv.get('bios'))),
        ("CPU", e(inv.get('cpu'))), ("RAM", f"{num(inv.get('ram_gb'))} GB"), ("Disk", disks),
        ("Windows", windows), ("Windows diinstal", fmt_local(inv.get('os_install_date'), '%d-%m-%Y')),
        ("Office", office), ("Antivirus", av_text(inv)),
        ("Windows Update", fmt_local(inv.get('last_update'), '%d-%m-%Y') + (" " + tag("perlu restart", "s3") if inv.get('reboot_pending') else "")),
        ("Domain / workgroup", e(inv.get('domain'))), ("Printer", printer_text(inv)), ("Monitor", monitors),
    ])
    iprows = "".join(f"<tr><td>{fmt_local(r['ts'])}</td><td class=mono>{e(r['old_ip'] or '(pertama)')}</td><td class=mono>{e(r['new_ip'])}</td></tr>" for r in ips)
    evrows = "".join(f"<tr><td>{fmt_local(v['ts'])}</td><td>{event_tag(v['type'])}</td><td class=wrap>{e(v['detail'])}</td></tr>" for v in evs)
    role = tag(ROLE_TEXT.get(c["role"], c["role"]), "ok" if c["role"] == "pelayanan" else "s3")
    body = f"""<div class="head"><a class="btn balik" data-balik hidden href="/nyala" title="Kembali ke daftar sebelumnya, sortir tetap">{icon("left")}Kembali</a><span class="p">{face(c, 54)}</span><h1>{e(c['hostname'] or mac)}</h1><span class="mono">{e(c['mac'])}</span>
<span>{state(c['online'])} {since}</span>{role}<span class="muted">{e(c['note'])}</span>
{tag(f"nama baru {x['nama_baru']} setelah restart", "s2") if x.get("nama_baru") else ""}</div>
<div class="alir">{panel("Masalah", probs, pad=True)}{panel("Kondisi terakhir", health, "dilaporkan " + fmt_local(h.get('at')))}
{command_panel(c, cmds, why)}{panel("Jaringan", network)}{cpu_panel(c)}{panel("Pengaturan PC ini", setform, pad=True)}
{panel("Riwayat IP", history(("Waktu", "Dari", "Ke"), iprows, "Belum ada riwayat IP."))}{security_panel(c, sett)}{ticket_panel(tix)}
{panel("Inventaris", inventory, "diperbarui " + fmt_local(c['inventory_at']))}{reliability_panel(inv)}{print_panel(c)}</div>
<div class="cols rata">{panel("Riwayat nyala / mati", history(("Nyala", "Mati", "Durasi", "Cara mati"), "".join(srows), "Belum ada riwayat."))}
{panel("Kejadian", history(("Waktu", "Kejadian", "Keterangan"), evrows, "Belum ada kejadian."))}</div>"""
    return page(c["hostname"] or mac, body)


def net_rows(c, day, week, s):
    """Baris tambahan panel Jaringan dari agent 1.5."""
    if ver(c["agent_version"]) < NEW_AGENT:
        return [("Data jaringan", '<span class="muted">kecepatan kabel, ping, dan pemakaian data perlu agent 1.5</span>')]
    h = c["_health"]
    net = h.get("net") or {}
    st = net.get("stats") if isinstance(net.get("stats"), dict) else {}
    pk = _num(st.get("pkts_in"), int)
    err = (_num(st.get("err_in"), int) or 0) + (_num(st.get("err_out"), int) or 0)
    pings = [(k, "Gateway" if k == "gateway" else "Server LOG-ROK" if k == "server" else k) for k in ["gateway", "server"] + ping_targets(s)]
    return [("Kecepatan", link_text(net)), ("Paket rusak", f"{err} dari {pk} ({err / pk * 100:.2f}%)" if pk else "-")] + \
        [(f"Ping {t}", ping_cell(h, k)) for k, t in pings] + \
        [("Data hari ini", gb(day.get(c["mac"]))), ("Data 7 hari", gb(week.get(c["mac"])))]


def security_panel(c, s):
    if ver(c["agent_version"]) < NEW_AGENT:
        return ""
    h, inv = c["_health"], c["_inv"]
    usb = [u for u in h.get("usb") or [] if isinstance(u, dict)]
    conn = [x for x in h.get("conn") or [] if isinstance(x, dict)]
    apps = [a for a in inv.get("apps") or [] if isinstance(a, dict)]
    found = app_groups(inv, s)
    crow = "".join(f"<tr><td>{e(x.get('p'))}</td><td class=r>{e(x.get('n'))}</td><td class=mono>{e(', '.join(str(p) for p in (x.get('ports') or [])[:6]))}</td></tr>" for x in conn)
    arow = "".join(f"<li>{e(a.get('n'))} <span class=muted>{e(a.get('v') or '')}</span></li>" for a in sorted(apps, key=lambda a: str(a.get('n')).lower()))
    facts = kv([("Flashdisk terpasang", "<br>".join(f"{e(u.get('model'))} <span class=mono>{e(u.get('serial'))}</span>" for u in usb) or "tidak ada"),
                ("Aplikasi terdeteksi", group_tags(found) or "tidak ada"),
                ("Jalur aktivasi", lic_text(inv) if inv.get("lic") else '<span class="muted">perlu agent 1.6</span>'),
                ("Aplikasi terpasang", f'{len(apps)} aplikasi<details class="more"><summary>Lihat daftar</summary><ul>{arow}</ul></details>' if apps else "-")])
    return panel("Keamanan", facts + (f'<div class="pb"><h2>Aplikasi yang terhubung ke jaringan</h2>'
                                      f'{history(("Program", "Koneksi", "Port tujuan"), crow, "")}</div>' if crow else ""), "dilaporkan " + fmt_local(h.get("at")))


def ticket_panel(tix):
    if not tix:
        return ""
    rows = "".join(f"<tr><td>{fmt_local(t['ts'])}</td><td class=wrap>{e(t['text'])}</td><td>{tag(TICKET_STATUS.get(t['status'], t['status']), 's2' if t['status'] == 'baru' else 'ok' if t['status'] == 'selesai' else 'inf')}</td></tr>" for t in tix)
    return panel("Lapor ke IT", history(("Waktu", "Masalah", "Status"), rows, ""), '<a href="/tiket?s=semua">semua tiket</a>')


EVENT_CLASS = {"nyala": "ok", "mati": "s3", "pc-baru": "inf", "ganti-ip": "s2", "ganti-nama": "s2", "ganti-mac": "s2", "nama-ganda": "s1", "perintah": "inf",
               "update-agent": "inf", "komponen": "s1", "flashdisk": "s2", "tiket": "s2", "tindakan": "ok", "cpu": "s2"}


def render_agent(q, error=""):
    rel = agent_release()
    comps = overview()
    with db() as c:
        mode, macs = rollout(c, rel)
    want = ver(rel["version"]) if rel else None
    n = {"baru": 0, "tunggu": 0, "gagal": 0, "manual": 0}
    rows, hidden = [], ""
    for c in comps:
        have, err = ver(c["agent_version"]), str(c["_health"].get("upd") or "")
        able = bool(rel) and UPD_AGENT <= have < want
        sent = able and (mode == "semua" or (mode == "uji" and c["mac"] in macs))
        if have < UPD_AGENT:
            k, st = "manual", tag("Pasang manual sekali", "s2", f"Agent di bawah {'.'.join(map(str, UPD_AGENT))} belum bisa memperbarui diri")
        elif not rel:
            k, st = "", "-"
        elif not able:
            k, st = "baru", tag("Terbaru", "ok")
        elif sent and err.startswith(rel["version"] + ":"):
            k, st = "gagal", tag("Gagal", "s1") + " " + e(err)
        elif sent:
            k, st = "tunggu", tag("Menunggu PC" if c["online"] else "Menunggu PC nyala", "inf")
        else:
            k, st = "", tag("Belum dikirim", "s3")
        if k:
            n[k] += 1
        if not match(c, q):
            if able and c["mac"] in macs:   # tetap terpilih walau tidak tampil di hasil pencarian
                hidden += f'<input type="hidden" name="pc" value="{e(c["mac"])}">'
            continue
        pick = (f'<input type="checkbox" name="pc" value="{e(c["mac"])}" aria-label="Pilih {e(c["hostname"] or c["mac"])}"'
                f'{" checked" if c["mac"] in macs else ""}>' if able and mode != "semua" else "")
        rows.append(f'<tr><td class="ckb">{pick}</td><td>{pc_link(c)}</td><td>{state(c["online"])}</td><td>{e(c["agent_version"] or "-")}</td>'
                    f'<td class="wrap">{st}</td><td>{el(c["note"] or "-", 170)}</td><td>{fmt_local(c["last_seen"], "%d-%m %H:%M")}</td></tr>')
    if rel:
        info = {"stop": "belum dikirim", "uji": "dikirim ke PC uji", "semua": "dikirim ke semua PC"}.get(mode, "belum dikirim")
        title = f'<span>Rilis <b>{e(rel["version"])}</b>, {info}. Diterbitkan {fmt_local(rel.get("published"))}.</span>'
        proven = any(c["agent_version"] == rel["version"] for c in comps)
        # centang semua / kosongkan: hanya PC yang tampil di tabel (hasil cari), tanpa mengirim formulir
        pick_all = ("""<button type="button" onclick="this.form.querySelectorAll('input[name=pc][type=checkbox]').forEach(c=>c.checked=true)">Centang semua</button>"""
                    """<button type="button" onclick="this.form.querySelectorAll('input[name=pc][type=checkbox]').forEach(c=>c.checked=false)">Kosongkan</button>""")
        acts = [pick_all, '<button name="aksi" value="uji">Kirim ke PC yang dicentang</button>'] if mode != "semua" else []
        if mode != "semua":
            why = "" if proven else ' disabled title="Aktif setelah minimal satu PC berhasil memakai versi ini"'
            acts.append(f'<button class="go" name="aksi" value="semua"{why}>Kirim ke semua PC</button>')
        if mode != "stop":
            acts.append('<button name="aksi" value="stop">Hentikan</button>')
        acts = f'<span class="sp acts">{"".join(acts)}</span>'
    else:
        title, acts = "<span>Belum ada rilis. Jalankan <b>terbitkan-agent.bat</b> di folder server.</span>", ""
    heads = [(t, "") for t in ("", "Nama PC", "Status", "Versi", "Update", "Catatan", "Terakhir terlihat")]
    err = f'<div class="warn red" role="alert">{e(error)}</div>' if error else ""
    body = f"""<div class="sum"><div class="g"><b>{n["baru"]}</b>terbaru</div><div><b>{n["tunggu"]}</b>menunggu</div>
<div class="{'d' if n["gagal"] else ''}"><b>{n["gagal"]}</b>gagal</div><div class="{'w' if n["manual"] else ''}"><b>{n["manual"]}</b>perlu pasang manual</div></div>{err}
<section class="panel list"><form class="in" method="post" action="/agent"><input type="hidden" name="kunci" value="{CSRF}"><input type="hidden" name="versi" value="{e(rel["version"] if rel else "")}">{hidden}
<div class="bar"><h1>Agent</h1>{title}{acts}</div>{grid(heads, "".join(rows), "Tidak ada PC yang cocok." if q else "Belum ada PC.")}
<div class="bar foot"><span>PC mengambil versi baru saat laporan berikutnya, biasanya dalam 6 menit. Kalau versi baru gagal dicoba, versi lama tetap dipakai.</span></div></form></section>"""
    return page("Agent", body, "/agent", q)


def post_agent(start_response, f):
    def g(k):
        return f.get(k, [""])[0]
    if not hmac.compare_digest(g("kunci").encode(), CSRF.encode()):
        return _resp(start_response, 403, "Formulir sudah kedaluwarsa. Kembali, muat ulang halaman, lalu coba lagi.")
    try:
        set_rollout(g("aksi"), g("versi"), f.get("pc", []))
    except CommandError as ex:
        return _resp(start_response, 400, render_agent("", str(ex)))
    return _resp(start_response, 303, "", extra={"Location": "/agent"})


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
                    "; ".join(t for _, t in c["problems"]), fmt_local(c["last_seen"]),
                    next((p.get("name") for p in inv.get("printers") or [] if p.get("default")), ""), reliability(inv)[0],
                    bedesk_id(inv)])
    return csv_text(["nama_pc", "mac", "ip", "user", "jenis", "catatan", "merek", "model", "serial", "cpu", "ram_gb", "disk",
                     "c_sisa_gb", "windows", "versi", "windows_aktif", "office", "antivirus", "update_terakhir", "printer",
                     "monitor", "masalah", "terakhir_terlihat", "printer_default", "indeks_stabilitas", "bedesk_id"], out)


# =============================================================== QR code (label PC)
# Pembuat QR kecil tanpa pustaka luar: mode byte, koreksi galat M, versi 1-10 (sampai 213 byte).
_QR_M = {1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]),
         6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]), 10: (26, [(4, 43), (1, 44)])}
_QR_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
_GF_EXP, _GF_LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i], _GF_LOG[_x] = _x, _i
    _x = (_x << 1) ^ (0x11D if _x & 0x80 else 0)
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    return 0 if a == 0 or b == 0 else _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_ecc(data, n):
    gen = [1]
    for i in range(n):   # (x - a^i) dikalikan berurutan
        gen = [a ^ _gf_mul(b, _GF_EXP[i]) for a, b in zip(gen + [0], [0] + gen)]
    rem = [0] * n
    for d in data:
        f = d ^ rem[0]
        rem = rem[1:] + [0]
        for i in range(n):
            rem[i] ^= _gf_mul(gen[i + 1], f)
    return rem


def qr_matrix(text):
    data = text.encode("utf-8")
    for v in range(1, 11):
        ec, groups = _QR_M[v]
        cap = sum(b * d for b, d in groups)
        if 4 + (8 if v < 10 else 16) + 8 * len(data) <= cap * 8:
            break
    else:
        raise ValueError("teks terlalu panjang untuk QR")
    bits = [0, 1, 0, 0] + [int(b) for b in format(len(data), "08b" if v < 10 else "016b")]
    for byte in data:
        bits += [int(b) for b in format(byte, "08b")]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(words) < cap:
        words.append(pad)
        pad ^= 0xEC ^ 0x11
    blocks, k = [], 0
    for nb, nd in groups:
        for _ in range(nb):
            blocks.append(words[k:k + nd])
            k += nd
    eccs = [_rs_ecc(b, ec) for b in blocks]
    out = [b[i] for i in range(max(len(b) for b in blocks)) for b in blocks if i < len(b)]
    out += [e_[i] for i in range(ec) for e_ in eccs]

    size = 17 + 4 * v
    mod = [[False] * size for _ in range(size)]
    fn = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        mod[y][x], fn[y][x] = dark, True
    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    d = max(abs(dx), abs(dy))
                    put(x, y, d not in (2, 4))
    al = _QR_ALIGN[v]
    for i, ax in enumerate(al):
        for j, ay in enumerate(al):
            if (i == 0 and j == 0) or (i == 0 and j == len(al) - 1) or (i == len(al) - 1 and j == 0):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)

    def format_bits(mask):
        d = mask   # tingkat M = 00
        rem = d
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        b = (d << 10 | rem) ^ 0x5412
        for i in range(6):
            put(8, i, (b >> i) & 1)
        put(8, 7, (b >> 6) & 1)
        put(8, 8, (b >> 7) & 1)
        put(7, 8, (b >> 8) & 1)
        for i in range(9, 15):
            put(14 - i, 8, (b >> i) & 1)
        for i in range(8):
            put(size - 1 - i, 8, (b >> i) & 1)
        for i in range(8, 15):
            put(8, size - 15 + i, (b >> i) & 1)
        put(8, size - 8, True)
    format_bits(0)
    if v >= 7:
        rem = v
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        b = v << 12 | rem
        for i in range(18):
            bit = (b >> i) & 1
            put(size - 11 + i % 3, i // 3, bit)
            put(i // 3, size - 11 + i % 3, bit)

    i, right = 0, size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not fn[y][x] and i < len(out) * 8:
                    mod[y][x] = bool((out[i >> 3] >> (7 - (i & 7))) & 1)
                    i += 1
        right -= 2

    masks = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0, lambda x, y: (x + y) % 3 == 0,
             lambda x, y: (x // 3 + y // 2) % 2 == 0, lambda x, y: x * y % 2 + x * y % 3 == 0,
             lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0, lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]

    def apply(m):
        for y in range(size):
            for x in range(size):
                if not fn[y][x] and masks[m](x, y):
                    mod[y][x] = not mod[y][x]

    def penalty():
        p = 0
        lines = [row[:] for row in mod] + [[mod[y][x] for y in range(size)] for x in range(size)]
        pat = [True, False, True, True, True, False, True]
        for ln in lines:
            run, prev = 0, None
            for c in ln:
                if c == prev:
                    run += 1
                else:
                    if run >= 5:
                        p += run - 2
                    run, prev = 1, c
            if run >= 5:
                p += run - 2
            padded = [False] * 4 + ln + [False] * 4
            for k in range(len(padded) - 6):
                if padded[k:k + 7] == pat and ((k >= 4 and padded[k - 4:k] == [False] * 4) or padded[k + 7:k + 11] == [False] * 4):
                    p += 40
        for y in range(size - 1):
            for x in range(size - 1):
                if mod[y][x] == mod[y][x + 1] == mod[y + 1][x] == mod[y + 1][x + 1]:
                    p += 3
        dark = sum(map(sum, mod))
        p += abs(dark * 20 - size * size * 10) // (size * size) * 10
        return p
    best = None
    for m in range(8):
        apply(m)
        format_bits(m)
        score = penalty()
        if best is None or score < best[0]:
            best = (score, m)
        apply(m)   # kembalikan
    apply(best[1])
    format_bits(best[1])
    return mod


def qr_svg(text, px=4):
    m = qr_matrix(text)
    n = len(m) + 8
    path = "".join(f"M{x + 4},{y + 4}h1v1h-1z" for y, row in enumerate(m) for x, c in enumerate(row) if c)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n * px}" height="{n * px}" shape-rendering="crispEdges" role="img" style="stroke:none;fill:none" stroke="none">'
            f'<rect width="{n}" height="{n}" fill="#fff" stroke="none"/><path d="{path}" fill="#000" stroke="none"/></svg>')


# =============================================================== halaman fitur tambahan
WIN10_END = datetime(2025, 10, 14, tzinfo=timezone.utc)
ACTION_KINDS = ["Perbaikan hardware", "Instal / update software", "Jaringan", "Printer", "Bantuan pengguna", "Pemeliharaan", "Lainnya"]


def form_key():
    return f'<input type="hidden" name="kunci" value="{CSRF}">'


def note_box(error="", saved=""):
    if error:
        return f'<div class="warn red" role="alert">{e(error)}</div>'
    return f'<p class="why" role="status"><b>{e(saved)}</b></p>' if saved else ""


def gb(nbytes):
    n = (nbytes or 0) / 1e9
    return f"{n:.1f} GB" if n >= 1 else f"{(nbytes or 0) / 1e6:.0f} MB"


def month_range(b):
    """Awal & akhir bulan (UTC) dari teks YYYY-MM, default bulan ini (waktu lokal)."""
    loc = now_utc().astimezone(TZ)
    m = re.fullmatch(r"(20[0-9]{2})-(0[1-9]|1[0-2])", b or "")
    y, mo = (int(m.group(1)), int(m.group(2))) if m else (loc.year, loc.month)
    start = datetime(y, mo, 1, tzinfo=TZ)
    end = datetime(y + (mo == 12), mo % 12 + 1, 1, tzinfo=TZ)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc), f"{y:04d}-{mo:02d}"


BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def month_name(key):
    y, m = key.split("-")
    return f"{BULAN[int(m) - 1]} {y}"


def month_picker(action, key, extra=""):
    return (f'<form class="rf" action="{action}"><label for="bl" class="muted">Bulan</label>'
            f'<input id="bl" type="month" name="b" value="{e(key)}">{extra}<button>Tampilkan</button></form>')


# ---------------------------------------------------------------- peremajaan PC
def cpu_info(cpu):
    """(merek, generasi/seri, layak Windows 11: True/False/None)"""
    s = str(cpu or "")
    if re.search(r"Core\(TM\) Ultra|Core Ultra", s):
        return "Intel", 15, True
    m = re.search(r"i[3579]-\s?([0-9]{4,5})", s)
    if m:
        n = m.group(1)
        gen = int(n[:2]) if len(n) == 5 else int(n[0])
        return "Intel", gen, gen >= 8
    m = re.search(r"Ryzen\s+[0-9]\s+(?:PRO\s+)?([0-9])[0-9]{3}", s)
    if m:
        return "AMD", int(m.group(1)), int(m.group(1)) >= 2
    if re.search(r"Pentium|Celeron|Core\(TM\)2|Core 2|Athlon|Atom|Sempron|Phenom", s):
        return "Lama", 0, False
    return "", None, None


def renewal(comp, now):
    """Saran peremajaan: (kategori Ganti/Upgrade/Layak/-, alasan, umur tahun atau None)."""
    inv = comp["_inv"]
    if not inv:
        return "-", ["Belum ada data inventaris"], None
    brand, gen, w11 = cpu_info(inv.get("cpu"))
    year = _num(extra_of(comp).get("tahun"), int)
    bd = parse(inv.get("bios_date"))
    if not year and bd:
        year = bd.year
    age = now.year - year if year else None
    ram = _num(inv.get("ram_gb")) or 0
    win10 = "Windows 10" in str(inv.get("os_name") or "")
    replace, upgrade = [], []
    if age is not None and age >= 7:
        replace.append(f"umur sekitar {age} tahun")
    if brand == "Lama":
        replace.append("prosesor generasi lama")
    if ram and ram < 4:
        replace.append(f"RAM hanya {ram:.0f} GB")
    if win10 and w11 is False:
        replace.append("Windows 10 sudah tidak didukung dan prosesornya tidak bisa Windows 11")
    if ram and 4 <= ram < 8:
        upgrade.append("tambah RAM ke 8 GB")
    if system_on_hdd(inv):
        upgrade.append("ganti HDD ke SSD")
    if win10 and w11:
        upgrade.append("upgrade ke Windows 11 (Windows 10 tidak dapat update keamanan sejak 14-10-2025)")
    elif win10 and w11 is None:
        upgrade.append("Windows 10 tidak dapat update keamanan lagi, cek kelayakan Windows 11")
    if replace:
        return "Ganti", replace + upgrade, age
    if upgrade:
        return "Upgrade", upgrade, age
    return "Layak", [], age


RENEW_CLASS = {"Ganti": "s1", "Upgrade": "s2", "Layak": "ok", "-": "s3"}


def renewal_rows(q=""):
    now = now_utc()
    return [(c, *renewal(c, now)) for c in overview() if match(c, q)]


def render_renewal(flt, q):
    items = renewal_rows(q)
    n = {k: sum(1 for x in items if x[1] == k) for k in RENEW_CLASS}
    if flt in RENEW_CLASS:
        items = [x for x in items if x[1] == flt]
    else:
        flt = ""
    order = {"Ganti": 0, "Upgrade": 1, "-": 2, "Layak": 3}
    items.sort(key=lambda x: (order[x[1]], -(x[3] or 0), (x[0]["hostname"] or "").lower()))
    rows = []
    for c, cat, why, age in items:
        inv = c["_inv"]
        brand, gen, w11 = cpu_info(inv.get("cpu"))
        cpu = e(short_cpu(inv.get("cpu")) or "-") + (f' <span class="muted">gen {gen}</span>' if brand == "Intel" and gen else "")
        rows.append(f"""<tr><td>{pc_link(c)}</td><td>{el(f"{inv.get('manufacturer') or ''} {inv.get('model') or ''}".strip() or "-", 170)}</td>
<td>{cpu}</td><td class="r">{num(inv.get('ram_gb'))}</td><td>{disk_text(inv)}</td><td>{e(str(inv.get('os_name') or '-').replace('Windows ', 'Win '))}</td>
<td class="r">{age if age is not None else '-'}</td><td>{tag(cat, RENEW_CLASS[cat])}</td><td class="wrap">{e('; '.join(why) or '-')}</td></tr>""")
    fl = seg([(f"/peremajaan?f={k}&q={quote(q)}", t, k == flt) for k, t in (("", "Semua"), ("Ganti", "Perlu diganti"), ("Upgrade", "Cukup upgrade"), ("Layak", "Layak"))])
    heads = [(t, c) for t, c in (("Nama PC", ""), ("Merek / model", ""), ("CPU", ""), ("RAM GB", "r"), ("Disk", ""), ("Windows", ""),
                                 ("Umur (th)", "r"), ("Saran", ""), ("Alasan", ""))]
    body = f"""<div class="sum"><div class="{'d' if n['Ganti'] else ''}"><b>{n['Ganti']}</b>perlu diganti</div><div class="{'w' if n['Upgrade'] else ''}"><b>{n['Upgrade']}</b>cukup upgrade</div>
<div class="g"><b>{n['Layak']}</b>layak</div><div><b>{n['-']}</b>belum ada data</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>Peremajaan PC</h1>{fl}<a class="btn sp" href="/peremajaan.csv">{icon("down")}Export Excel (CSV)</a></div>
{grid(heads, "".join(rows), "Tidak ada PC untuk filter ini.")}
<div class="bar foot"><span>{len(items)} PC</span><span class="sp">Diganti: umur 7 tahun ke atas, prosesor lama, RAM di bawah 4 GB, atau Windows 10 yang tidak bisa naik ke Windows 11.
Umur diambil dari tanggal BIOS (agent 1.5) atau tahun pengadaan yang diisi di halaman PC.</span></div></div></section>"""
    return page("Peremajaan PC", body, "/lainnya", q)


def export_renewal():
    out = []
    for c, cat, why, age in renewal_rows():
        inv = c["_inv"]
        out.append([c["hostname"], c["mac"], room(c["hostname"]), c["note"], inv.get("manufacturer"), inv.get("model"), inv.get("serial"),
                    inv.get("cpu"), inv.get("ram_gb"), disk_text(inv).replace("<br>", " | "), inv.get("os_name"), age, cat, "; ".join(why)])
    return csv_text(["nama_pc", "mac", "ruangan", "catatan", "merek", "model", "serial", "cpu", "ram_gb", "disk", "windows", "umur_tahun",
                     "saran", "alasan"], out)


# ---------------------------------------------------------------- catatan tindakan (untuk laporan kinerja / SKP)
def actions_of(start, end, officer=""):
    """Semua tindakan petugas di rentang waktu: perintah dari LOG-ROK + catatan manual. Terbaru dulu."""
    with db() as c:
        cmds = c.execute("""SELECT cm.*, co.hostname FROM commands cm LEFT JOIN computers co ON co.mac=cm.mac
                            WHERE cm.created>=? AND cm.created<? AND cm.officer<>'Jadwal otomatis'""", (iso(start), iso(end))).fetchall()
        notes = c.execute("""SELECT a.*, co.hostname FROM actions a LEFT JOIN computers co ON co.mac=a.mac
                             WHERE a.ts>=? AND a.ts<?""", (iso(start), iso(end))).fetchall()
    out = [{"ts": r["created"], "officer": r["officer"], "mac": r["mac"], "pc": r["hostname"] or r["mac"], "kind": CMD_TEXT.get(r["kind"], r["kind"]),
            "text": command_summary(r["kind"], r["message"], r["minutes"], cmd_args(r)), "result": r["status"], "src": "LOG-ROK"} for r in cmds]
    out += [{"ts": r["ts"], "officer": r["officer"], "mac": r["mac"], "pc": r["hostname"] or r["mac"] or "-", "kind": r["kind"], "text": r["text"],
             "result": "", "src": "manual", "id": r["id"]} for r in notes]
    if officer:
        out = [x for x in out if x["officer"].lower() == officer.lower()]
    return sorted(out, key=lambda x: x["ts"], reverse=True)


def save_action(f, now=None):
    now = now or now_utc()
    officer = officer_name(f.get("petugas", ""))
    kind, text = f.get("jenis", ""), " ".join(f.get("uraian", "").split())[:500]
    if not officer or not text:
        raise CommandError("Isi nama petugas dan uraian tindakan.")
    if kind not in ACTION_KINDS:
        raise CommandError("Pilih jenis tindakan.")
    name = f.get("pc", "").strip()
    with db() as c:
        mac = ""
        if name:
            r = c.execute("SELECT mac FROM computers WHERE upper(hostname)=? OR mac=?", (name.upper(), name.upper())).fetchone()
            if not r:
                raise CommandError(f"PC {name} tidak ditemukan. Kosongkan bila tindakan tidak terkait satu PC.")
            mac = r["mac"]
        c.execute("INSERT INTO actions(mac, ts, officer, kind, text) VALUES (?,?,?,?,?)", (mac, iso(now), officer, kind, text))
        if mac:
            add_event(c, mac, now, "tindakan", f"{kind} oleh {officer}: {text[:200]}")


def render_actions(b, officer, error="", form=None):
    start, end, key = month_range(b)
    items = actions_of(start, end)
    officers = sorted({x["officer"] for x in items}, key=str.lower)
    per = {o: sum(1 for x in items if x["officer"] == o) for o in officers}
    if officer:
        items = [x for x in items if x["officer"].lower() == officer.lower()]
    form = form or {}
    with db() as c:
        names = [r["hostname"] for r in c.execute("SELECT hostname FROM computers WHERE hostname<>'' ORDER BY hostname").fetchall()]
    opts = "".join(f'<option{" selected" if form.get("jenis") == k else ""}>{e(k)}</option>' for k in ACTION_KINDS)
    dl = "".join(f'<option value="{e(n)}">' for n in names[:2000])
    add = f"""<form method="post" action="/tindakan" class="set">{form_key()}
<label for="tp">Nama petugas</label><input id="tp" name="petugas" required maxlength="60" value="{e(form.get('petugas', ''))}" autocomplete="name">
<label for="tc">PC</label><input id="tc" name="pc" list="pcs" maxlength="100" value="{e(form.get('pc', ''))}" placeholder="kosongkan bila tidak terkait satu PC">
<label for="tj">Jenis</label><select id="tj" name="jenis">{opts}</select>
<label for="tu">Uraian</label><textarea id="tu" name="uraian" required maxlength="500" placeholder="mis. Ganti keyboard rusak, instal printer baru">{e(form.get('uraian', ''))}</textarea>
<span></span><div><button class="go">Simpan catatan</button></div></form><datalist id="pcs">{dl}</datalist>"""
    rows = "".join(f"""<tr><td>{fmt_local(x['ts'])}</td><td>{e(x['officer'])}</td><td>{f'<a href="/pc/{e(x["mac"])}">{e(x["pc"])}</a>' if x['mac'] else '-'}</td>
<td>{e(x['kind'])}</td><td class="wrap">{e(x['text'])}</td><td>{tag(x['result'], CMD_CLASS.get(x['result'], 'inf')) if x['result'] else tag('catatan', 's3')}</td></tr>""" for x in items)
    who = seg([(f"/tindakan?b={key}", f"Semua ({sum(per.values())})", not officer)] +
              [(f"/tindakan?b={key}&p={quote(o)}", f"{o} ({n})", o.lower() == officer.lower()) for o, n in per.items()])
    heads = [(t, "") for t in ("Waktu", "Petugas", "PC", "Jenis", "Uraian", "Hasil")]
    body = f"""{panel("Catat tindakan", note_box(error) + add, "tindakan di luar LOG-ROK", pad=True)}
<section class="panel list"><div class="in"><div class="bar"><h1>Tindakan {month_name(key)}</h1>{month_picker("/tindakan", key)}
<a class="btn sp" href="/tindakan.csv?b={key}">{icon("down")}Export Excel (CSV)</a></div><div class="bar">{who}</div>
{grid(heads, rows, "Belum ada tindakan di bulan ini.")}
<div class="bar foot"><span>{len(items)} tindakan</span><span class="sp">Perintah jarak jauh dari LOG-ROK tercatat otomatis. Bisa dipakai sebagai bahan laporan kinerja / SKP.</span></div></div></section>"""
    return page("Tindakan", body, "/lainnya")


def export_actions(b):
    start, end, key = month_range(b)
    rows = [[fmt_local(x["ts"]), x["officer"], x["pc"], x["kind"], x["text"], x["result"] or "catatan", x["src"]] for x in actions_of(start, end)]
    return csv_text(["waktu", "petugas", "pc", "jenis", "uraian", "hasil", "sumber"], rows)


# ---------------------------------------------------------------- laporan bulanan
def render_report(b):
    start, end, key = month_range(b)
    now = now_utc()
    stop = min(end, now)
    with db() as c:
        sess = c.execute("SELECT * FROM sessions WHERE start<? AND (end_ts IS NULL OR end_ts>=?)", (iso(end), iso(start))).fetchall()
        cmds = c.execute("SELECT kind, status FROM commands WHERE created>=? AND created<?", (iso(start), iso(end))).fetchall()
        tix = c.execute("SELECT status FROM tickets WHERE ts>=? AND ts<?", (iso(start), iso(end))).fetchall()
        usb = c.execute("SELECT COUNT(*) AS n FROM events WHERE type='flashdisk' AND ts>=? AND ts<?", (iso(start), iso(end))).fetchone()["n"]
        net = c.execute("SELECT mac, SUM(rx) AS rx, SUM(tx) AS tx FROM net_daily WHERE day>=? AND day<? GROUP BY mac",
                        (start.astimezone(TZ).strftime("%Y-%m-%d"), end.astimezone(TZ).strftime("%Y-%m-%d"))).fetchall()
    comps = overview()
    names = {c["mac"]: c for c in comps}
    hours, long_n = {}, set()
    for s in sess:
        st, en = parse(s["start"]), parse(s["end_ts"]) or now
        h = max(0.0, (min(en, stop) - max(st, start)).total_seconds() / 3600)
        hours[s["mac"]] = hours.get(s["mac"], 0) + h
        if en - st >= timedelta(hours=LONG_HOURS) and names.get(s["mac"], {}).get("role") != "pelayanan":
            long_n.add(s["mac"])
    total_h = sum(hours.values())
    kwh = total_h * WATT / 1000
    sev = {k: sum(1 for c in comps for p in c["problems"] if p[0] == k) for k in (1, 2, 3)}
    by_kind = {}
    for r in cmds:
        d = by_kind.setdefault(CMD_TEXT.get(r["kind"], r["kind"]), {"n": 0, "ok": 0})
        d["n"] += 1
        d["ok"] += r["status"] == "selesai"
    acts = actions_of(start, end)
    per = {}
    for x in acts:
        per[x["officer"]] = per.get(x["officer"], 0) + 1
    ren = [renewal(c, now)[0] for c in comps]
    top = sorted(hours.items(), key=lambda x: -x[1])[:10]
    data_top = sorted(net, key=lambda r: -((r["rx"] or 0) + (r["tx"] or 0)))[:10]
    probs_top = {}
    for c in comps:
        for s_, t in c["problems"]:
            k = t.split(":")[0].split("(")[0].strip()
            probs_top[k] = probs_top.get(k, 0) + 1

    def tbl(heads, rows, empty="-"):
        return history(heads, "".join(rows), empty)
    facts = kv([("PC terdaftar", str(len(comps))), ("PC yang menyala di bulan ini", str(sum(1 for h in hours.values() if h > 0))),
                ("Total jam nyala", f"{total_h:,.0f} jam".replace(",", ".")), ("Perkiraan listrik", f"{kwh:,.0f} kWh, Rp {rupiah(kwh * TARIF)}".replace(",", ".")),
                ("PC biasa yang pernah menyala 24 jam+", str(len(long_n))), ("Flashdisk tercolok", f"{usb} kali")])
    probs = kv([("Masalah tinggi", str(sev[1])), ("Masalah sedang", str(sev[2])), ("Masalah rendah", str(sev[3])),
                ("PC tanpa masalah", str(sum(1 for c in comps if not c["problems"])))])
    renew = kv([("Perlu diganti", str(ren.count("Ganti"))), ("Cukup upgrade", str(ren.count("Upgrade"))), ("Layak", str(ren.count("Layak")))])
    tick = kv([(TICKET_STATUS[k], str(sum(1 for r in tix if r["status"] == k))) for k in TICKET_STATUS] + [("Total laporan", str(len(tix)))])
    body = f"""<section class="panel cmd lap"><div class="in"><div class="ph"><h1>Laporan {month_name(key)}</h1></div><div class="pb">
<div class="acts noprint">{month_picker("/laporan", key)}<button type="button" class="go" onclick="print()">Cetak / simpan PDF</button></div>
<p class="why">Dibuat {fmt_local(now)} oleh {APP} v{VERSION}. Listrik dihitung dari jam nyala x {WATT:.0f} W x Rp {rupiah(TARIF)}/kWh.
{'Bulan ini belum selesai: angka sampai hari ini.' if end > now else ''}</p></div></div></section>
<div class="cols">{panel("Ringkasan pemakaian", facts)}{panel("Kondisi PC saat ini", probs + '<div class="pb">' + tbl(("Masalah terbanyak", "PC"), [f"<tr><td>{e(k)}</td><td class=r>{v}</td></tr>" for k, v in sorted(probs_top.items(), key=lambda x: -x[1])[:8]], "Tidak ada masalah.") + "</div>")}</div>
<div class="cols">{panel("Tindakan jarak jauh", tbl(("Jenis", "Jumlah", "Berhasil"), [f"<tr><td>{e(k)}</td><td class=r>{v['n']}</td><td class=r>{v['ok']}</td></tr>" for k, v in sorted(by_kind.items())], "Tidak ada."))}
{panel("Tindakan per petugas", tbl(("Petugas", "Jumlah"), [f"<tr><td>{e(k)}</td><td class=r>{v}</td></tr>" for k, v in sorted(per.items(), key=lambda x: -x[1])], "Tidak ada."))}</div>
<div class="cols">{panel("Lapor ke IT dari pengguna", tick)}{panel("Peremajaan", renew)}</div>
<div class="cols">{panel("10 PC paling lama menyala", tbl(("PC", "Jam nyala", "Jenis"), [f"<tr><td>{e((names.get(m) or {}).get('hostname') or m)}</td><td class=r>{h:,.0f}</td><td>{e(ROLE_SHORT.get((names.get(m) or {}).get('role'), '-'))}</td></tr>".replace(",", ".") for m, h in top]))}
{panel("10 PC paling boros data jaringan", tbl(("PC", "Unduh", "Unggah"), [f"<tr><td>{e((names.get(r['mac']) or {}).get('hostname') or r['mac'])}</td><td class=r>{gb(r['rx'])}</td><td class=r>{gb(r['tx'])}</td></tr>" for r in data_top], "Belum ada data (perlu agent 1.5)."))}</div>
<p class="kredit">{APP} v{VERSION} · {e(CREDIT)}</p>"""
    return page(f"Laporan {month_name(key)}", body, "/lainnya")


# ---------------------------------------------------------------- label QR
def render_labels(rm, host):
    comps = [c for c in overview() if c["hostname"]]
    rooms = sorted({room(c["hostname"]) for c in comps})
    pick = [c for c in comps if room(c["hostname"]) == rm] if rm else []
    with db() as d:
        idn = identity(d)
    base = "http://" + re.sub(r"[^A-Za-z0-9.:\-\[\]]", "", host or "localhost:8080")
    cards = "".join(f"""<div class="lbl">{qr_svg(f"{base}/pc/{c['mac']}", 3)}<div><b>{e(c['hostname'])}</b><span>{e(c['note'] or room(c['hostname']))}</span>
<span class="mono">{e(c['mac'])}</span><span class="muted">{e(idn['unit'])} · {e(idn['org'])}</span></div></div>""" for c in pick)
    fl = seg([(f"/label?r={quote(r)}", f"{r} ({sum(1 for c in comps if room(c['hostname']) == r)})", r == rm) for r in rooms])
    body = f"""<section class="panel list short noprint"><div class="in"><div class="bar"><h1>Label QR</h1><span>Pilih ruangan, lalu cetak dan tempel di casing PC.
Scan dengan HP untuk membuka halaman PC (HP harus terhubung ke jaringan yang sama dengan server).</span>
{'<button type="button" class="go sp" onclick="print()">Cetak</button>' if pick else ''}</div><div class="pb">{fl or 'Belum ada PC.'}</div></div></section>
<div class="labels">{cards or '<p class="why noprint">Pilih ruangan di atas.</p>'}</div>"""
    return page("Label QR", body, "/lainnya")


# ---------------------------------------------------------------- jaringan
def ping_cell(h, key):
    r = (h.get("ping") or {}).get(key)
    if not isinstance(r, dict):
        return "-"
    ms, loss = _num(r.get("ms")), _num(r.get("loss")) or 0
    if loss >= 100:
        return tag("putus", "s1")
    txt = f"{ms:.0f} ms" if ms is not None else "-"
    if loss:
        txt += f", {loss:.0f}% hilang"
    return tag(txt, "s2") if loss >= 50 or (ms or 0) >= 200 else e(txt)


def link_text(net):
    st = net.get("stats") if isinstance(net.get("stats"), dict) else {}
    link = _num(st.get("link_mbps"))
    sp = (f"{link / 1000:g} Gbps" if link >= 1000 else f"{link:.0f} Mbps") if link else ""
    w = net.get("wifi") if isinstance(net.get("wifi"), dict) else {}
    if net.get("type") == "WiFi" or w:
        sig = _num(w.get("signal"))
        return f"Wi-Fi {e(w.get('ssid') or '')} " + (tag(f"{sig:.0f}%", "s2" if sig < 40 else "ok") if sig is not None else "") + (f" {sp}" if sp else "")
    if net.get("type") == "LAN":
        return "LAN " + (tag(sp, "s2" if link <= 100 else "ok") if sp else "")
    return e(net.get("type") or "-")


def usage(days=7):
    since = (now_utc() - timedelta(days=days - 1)).astimezone(TZ).strftime("%Y-%m-%d")
    today = now_utc().astimezone(TZ).strftime("%Y-%m-%d")
    with db() as c:
        rows = c.execute("SELECT mac, day, rx, tx FROM net_daily WHERE day>=?", (since,)).fetchall()
    week, day = {}, {}
    for r in rows:
        t = (r["rx"] or 0) + (r["tx"] or 0)
        week[r["mac"]] = week.get(r["mac"], 0) + t
        if r["day"] == today:
            day[r["mac"]] = day.get(r["mac"], 0) + t
    return day, week


def render_network(flt, q):
    comps = [c for c in overview() if match(c, q)]
    with db() as d:
        targets = ping_targets(settings(d))
    day, week = usage()
    def bad(c):
        return bool(net_problems(c["_health"])) or any(t.startswith("IP bentrok") for _, t in c["problems"])
    n_new = sum(1 for c in comps if ver(c["agent_version"]) >= NEW_AGENT)
    stats = {"bentrok": sum(1 for c in comps if any(t.startswith("IP bentrok") for _, t in c["problems"])),
             "lambat": sum(1 for c in comps if c["online"] and net_problems(c["_health"])),
             "wifi": sum(1 for c in comps if c["online"] and (c["_health"].get("net") or {}).get("type") == "WiFi")}
    if flt == "masalah":
        comps = [c for c in comps if c["online"] and bad(c)]
    elif flt == "boros":
        comps = sorted([c for c in comps if week.get(c["mac"])], key=lambda c: -week.get(c["mac"], 0))
    elif flt == "ruangan":
        pass
    else:
        flt = ""
    fl = seg([(f"/jaringan?f={k}&q={quote(q)}", t, k == flt) for k, t in (("", "Semua"), ("masalah", "Bermasalah"), ("boros", "Paling boros data"), ("ruangan", "Per ruangan"))])
    cols = [("gateway", "Gateway"), ("server", "Server LOG-ROK")] + [(t, t) for t in targets]
    if flt == "ruangan":
        groups = {}
        for c in comps:
            if c["online"]:
                groups.setdefault(room(c["hostname"]), []).append(c)
        rows = []
        for rm, cs in sorted(groups.items()):
            cells = []
            for k, _ in cols:
                vals = [(c["_health"].get("ping") or {}).get(k) for c in cs]
                vals = [v for v in vals if isinstance(v, dict)]
                ok = [_num(v.get("ms")) for v in vals if (_num(v.get("loss")) or 0) < 100 and _num(v.get("ms")) is not None]
                fail = sum(1 for v in vals if (_num(v.get("loss")) or 0) >= 100)
                cells.append("-" if not vals else (f"{sum(ok) / len(ok):.0f} ms" if ok else "") + (" " + tag(f"{fail} putus", "s1") if fail else ""))
            rows.append(f"<tr><td><b>{e(rm)}</b></td><td class=r>{len(cs)}</td>" + "".join(f"<td>{x}</td>" for x in cells) +
                        f"<td class=r>{sum(1 for c in cs if net_problems(c['_health']))}</td><td class=r>{gb(sum(week.get(c['mac'], 0) for c in cs))}</td></tr>")
        heads = [("Ruangan", ""), ("PC online", "r")] + [(f"Ping {t}", "") for _, t in cols] + [("PC bermasalah", "r"), ("Data 7 hari", "r")]
        table = grid(heads, "".join(rows), "Belum ada PC yang menyala.")
    else:
        rows = []
        for c in comps[:1000]:
            h = c["_health"]
            net = h.get("net") or {}
            st = net.get("stats") if isinstance(net.get("stats"), dict) else {}
            pk = _num(st.get("pkts_in"), int)
            err = (_num(st.get("err_in"), int) or 0) + (_num(st.get("err_out"), int) or 0)
            errs = (tag(f"{err / pk * 100:.1f}%", "s2") if pk and err / pk > 0.01 else f"{err / pk * 100:.2f}%") if pk else "-"
            new = ver(c["agent_version"]) >= NEW_AGENT
            pings = "".join(f"<td>{ping_cell(h, k) if c['online'] else '-'}</td>" for k, _ in cols)
            rows.append(f"""<tr><td>{pc_link(c)}</td><td>{e(room(c['hostname']))}</td><td class="mono">{e(c['ip'])}</td><td>{state(c['online'])}</td>
<td>{link_text(net) if new else '<span class="muted">perlu agent 1.5</span>'}</td>{pings}<td class="r">{errs}</td>
<td class="r">{gb(day.get(c['mac'])) if new else '-'}</td><td class="r">{gb(week.get(c['mac'])) if new else '-'}</td></tr>""")
        heads = ([("Nama PC", ""), ("Ruangan", ""), ("IP", ""), ("Status", ""), ("Koneksi", "")] + [(f"Ping {t}", "") for _, t in cols] +
                 [("Paket rusak", "r", "Persentase paket rusak di kartu jaringan sejak PC menyala"), ("Data hari ini", "r"), ("Data 7 hari", "r")])
        table = grid(heads, "".join(rows), "Tidak ada PC untuk filter ini.")
    body = f"""<div class="sum"><div class="{'d' if stats['bentrok'] else ''}"><b>{stats['bentrok']}</b>IP bentrok</div>
<div class="{'w' if stats['lambat'] else ''}"><b>{stats['lambat']}</b>jaringan bermasalah</div><div><b>{stats['wifi']}</b>PC lewat Wi-Fi</div>
<div class="g"><b>{n_new}</b>PC dengan agent 1.5</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>Jaringan</h1>{fl}<a class="btn sp" href="/pengaturan#pantau">Atur alamat yang di-ping</a></div>
{table}
<div class="bar foot"><span>{len(comps)} PC</span><span class="sp">Diperbarui tiap laporan PC (5 menit). Ping: 2x per alamat per laporan. Data jaringan dihitung dari kartu jaringan PC, tanpa membaca isi lalu lintasnya.</span></div></div></section>"""
    return page("Jaringan", body, "/jaringan", q)


# ---------------------------------------------------------------- CPU
def cpu_bars(hours, start, n):
    """Grafik batang rata-rata CPU per jam: hours = {"YYYY-MM-DD HH": (rata, maks)}."""
    w = 4
    bars = []
    for i in range(n):
        k = (start + timedelta(hours=i)).strftime("%Y-%m-%d %H")
        if k not in hours:
            continue
        avg, mx = hours[k]
        hgt = max(1.0, avg / 100 * 60)
        col = "#e8483f" if avg >= CPU_HI_PCT else "#d0a05c" if avg >= 60 else "#4fb0a8"
        bars.append(f'<rect x="{i * w}" y="{60 - hgt:.1f}" width="{w - 1}" height="{hgt:.1f}" fill="{col}"><title>{e(k)}:00, rata-rata {avg:.0f}%, tertinggi {mx:.0f}%</title></rect>')
    days = "".join(f'<line x1="{i * w}" x2="{i * w}" y1="0" y2="60" stroke="#46557a" stroke-width="0.5"/>' for i in range(0, n, 24))
    return (f'<svg viewBox="0 0 {n * w} 60" preserveAspectRatio="none" style="width:100%;height:70px;display:block" role="img" '
            f'aria-label="Grafik CPU per jam">{days}<line x1="0" x2="{n * w}" y1="{60 - CPU_HI_PCT * 0.6}" y2="{60 - CPU_HI_PCT * 0.6}" '
            f'stroke="#e8483f" stroke-width="0.6" stroke-dasharray="3 3"/>{"".join(bars)}</svg>')


def top_programs(rows, limit=5):
    """Program yang paling sering muncul di 3 besar pemakai CPU: [(nama, kali, rata-rata %)]."""
    agg = {}
    for r in rows:
        for t in jlist(r["top"]):
            a = agg.setdefault(t.get("n"), [0, 0.0])
            a[0] += 1
            a[1] += t.get("p") or 0
    return [(n, k, tot / k) for n, (k, tot) in sorted(agg.items(), key=lambda x: -x[1][1])[:limit]]


def cpu_panel(c):
    now = now_utc()
    start = (now - timedelta(days=7)).astimezone(TZ).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    with db() as d:
        hr = d.execute("SELECT hour, total, n, mx FROM cpu_hourly WHERE mac=? AND hour>=?", (c["mac"], start.strftime("%Y-%m-%d %H"))).fetchall()
        smp = d.execute("SELECT top FROM cpu_samples WHERE mac=? AND ts>=? AND top IS NOT NULL", (c["mac"], iso(now - timedelta(days=1)))).fetchall()
    if not hr:
        return panel("Pemakaian CPU", '<p class="why">Belum ada riwayat. Rata-rata CPU dan program penyebabnya perlu agent 1.6.</p>', pad=True)
    hours = {r["hour"]: (r["total"] / max(1, r["n"]), r["mx"]) for r in hr}
    avg7 = sum(r["total"] for r in hr) / max(1, sum(r["n"] for r in hr))
    busy = sum(1 for v in hours.values() if v[0] >= CPU_HI_PCT)
    progs = "".join(f"<tr><td>{e(n)}</td><td class=r>{k}x</td><td class=r>{p:.0f}%</td></tr>" for n, k, p in top_programs(smp))
    body = (f'<div class="pb">{cpu_bars(hours, start, 7 * 24)}<p class="why">7 hari terakhir per jam. Rata-rata {avg7:.0f}%, '
            f'{busy} jam di atas {CPU_HI_PCT}% (garis merah). Arahkan kursor ke batang untuk melihat jamnya.</p>'
            f'<h2>Program pemakai CPU terbesar (24 jam)</h2>{history(("Program", "Masuk 3 besar", "Rata-rata"), progs, "Belum ada data program.")}</div>')
    return panel("Pemakaian CPU", body, "agent 1.6")


def render_cpu(day, q):
    loc = now_utc().astimezone(TZ)
    m = re.fullmatch(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]", day or "")
    day = day if m else loc.strftime("%Y-%m-%d")
    comps = {c["mac"]: c for c in overview()}
    try:
        d0 = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=TZ)
    except ValueError:
        d0, day = loc.replace(hour=0, minute=0, second=0, microsecond=0), loc.strftime("%Y-%m-%d")
    with db() as d:
        hr = d.execute("SELECT mac, hour, total, n, mx FROM cpu_hourly WHERE hour>=? AND hour<=?", (day + " 00", day + " 23")).fetchall()
        smp = d.execute("SELECT mac, top FROM cpu_samples WHERE ts>=? AND ts<? AND top IS NOT NULL",
                        (iso(d0.astimezone(timezone.utc)), iso((d0 + timedelta(days=1)).astimezone(timezone.utc)))).fetchall()
    per = {}
    for r in hr:
        p = per.setdefault(r["mac"], {"t": 0.0, "n": 0, "mx": 0.0, "busy": 0})
        p["t"] += r["total"]
        p["n"] += r["n"]
        p["mx"] = max(p["mx"], r["mx"] or 0)
        p["busy"] += (r["total"] / max(1, r["n"])) >= CPU_HI_PCT
    tops = {}
    for r in smp:
        tops.setdefault(r["mac"], []).append(r)
    rows = []
    for mac, p in sorted(per.items(), key=lambda x: -x[1]["t"] / max(1, x[1]["n"])):
        c = comps.get(mac)
        if not c or not match(c, q):
            continue
        avg = p["t"] / max(1, p["n"])
        prog = ", ".join(f"{n} ({pp:.0f}%)" for n, _, pp in top_programs(tops.get(mac, []), 3))
        rows.append(f'<tr><td>{pc_link(c)}</td><td>{e(room(c["hostname"]))}</td><td class="r{" bad" if avg >= CPU_HI_PCT else ""}">{meter(avg, 60, CPU_HI_PCT)}{avg:.0f}%</td>'
                    f'<td class="r">{p["mx"]:.0f}%</td><td class="r">{p["busy"]}</td><td class=wrap>{e(prog) or "-"}</td></tr>')
    picker = (f'<form class="rf" action="/cpu"><label for="hh" class="muted">Tanggal</label><input id="hh" type="date" name="h" value="{e(day)}">'
              f'<input type="hidden" name="q" value="{e(q)}"><button>Tampilkan</button></form>')
    heads = [("Nama PC", ""), ("Ruangan", ""), ("Rata-rata", "r", "Rata-rata CPU selama PC menyala hari itu."),
             ("Tertinggi", "r", "Rata-rata 5 menit tertinggi hari itu."), (f"Jam ≥{CPU_HI_PCT}%", "r", f"Jumlah jam dengan rata-rata CPU {CPU_HI_PCT}% atau lebih."),
             ("Program pemakai terbesar", "")]
    body = f"""<section class="panel list"><div class="in"><div class="bar"><h1>Pemakaian CPU</h1>{picker}</div>
{grid(heads, "".join(rows), "Belum ada data CPU untuk tanggal ini (perlu agent 1.6).")}
<div class="bar foot"><span>{len(rows)} PC</span><span class="sp">Urut dari rata-rata tertinggi. Masuk PC Bermasalah bila rata-rata {CPU_HI_PCT}% atau lebih selama {CPU_HI_MIN} menit.
Riwayat per jam disimpan {CPU_HOUR_DAYS} hari, nama program {CPU_SAMPLE_DAYS} hari.</span></div></div></section>"""
    return page("Pemakaian CPU", body, "/cpu", q)


# ---------------------------------------------------------------- catatan cetak
def print_rows(start, end):
    with db() as d:
        return d.execute("SELECT * FROM print_jobs WHERE ts>=? AND ts<? ORDER BY ts", (iso(start), iso(end))).fetchall()


def print_source(r, comps):
    """PC asal dokumen: nama PC di catatan (printer dibagikan PC lain) atau PC yang melaporkan."""
    c = comps.get(r["mac"])
    return r["src"] or (c["hostname"] if c else r["mac"])


def print_panel(c):
    since = now_utc() - timedelta(days=30)
    with db() as d:
        rows = d.execute("""SELECT printer, COUNT(*) AS n, SUM(pages*copies) AS pg, SUM(CASE WHEN color=1 THEN pages*copies ELSE 0 END) AS col
                            FROM print_jobs WHERE mac=? AND ts>=? GROUP BY printer ORDER BY pg DESC""", (c["mac"], iso(since))).fetchall()
    if not rows:
        note = "Belum ada catatan cetak 30 hari terakhir." if ver(c["agent_version"]) >= (1, 6) else "Catatan cetak perlu agent 1.6."
        return panel("Catatan cetak", f'<p class="why">{note}</p>', pad=True)
    body = "".join(f"<tr><td>{e(r['printer'] or '-')}</td><td class=r>{r['n']}</td><td class=r>{r['pg'] or 0}</td><td class=r>{r['col'] or 0}</td></tr>" for r in rows)
    total = sum(r["pg"] or 0 for r in rows)
    return panel("Catatan cetak", history(("Printer", "Dokumen", "Halaman", "Warna"), body, ""), f"30 hari: {total} halaman")


def render_prints(b, q):
    start, end, key = month_range(b)
    comps_l = overview()
    comps = {c["mac"]: c for c in comps_l}
    by_host = {(c["hostname"] or "").upper(): c for c in comps_l}
    jobs = print_rows(start, end)
    per_pc, per_pr, per_room = {}, {}, {}
    for r in jobs:
        src = print_source(r, comps)
        if q and q.lower() not in f"{src} {r['printer']} {r['username']}".lower():
            continue
        pg = (r["pages"] or 0) * (r["copies"] or 1)
        col = pg if r["color"] else 0
        for bag, k in ((per_pc, src), (per_pr, r["printer"] or "-"), (per_room, room(src))):
            a = bag.setdefault(k, {"n": 0, "pg": 0, "col": 0, "users": {}})
            a["n"] += 1
            a["pg"] += pg
            a["col"] += col
            if r["username"]:
                a["users"][r["username"]] = a["users"].get(r["username"], 0) + pg

    def table(bag, first, link=False):
        out = ""
        for k, a in sorted(bag.items(), key=lambda x: -x[1]["pg"]):
            top_user = max(a["users"].items(), key=lambda x: x[1])[0] if a["users"] else "-"
            c = by_host.get(str(k).upper()) if link else None
            name = pc_link(c) if c else e(k)
            out += f"<tr><td>{name}</td><td class=r>{a['n']}</td><td class=r>{a['pg']}</td><td class=r>{a['col']}</td><td>{el(top_user, 160)}</td></tr>"
        return history((first, "Dokumen", "Halaman", "Warna", "User terbanyak"), out, "Belum ada catatan cetak bulan ini.")

    total = sum(a["pg"] for a in per_pc.values())
    ndoc = sum(a["n"] for a in per_pc.values())
    colr = sum(a["col"] for a in per_pc.values())
    extra = f'<input type="hidden" name="q" value="{e(q)}">'
    body = f"""<div class="sum"><div><b>{total}</b>halaman</div><div><b>{ndoc}</b>dokumen</div><div><b>{colr}</b>halaman warna</div>
<div><b>{len(per_pc)}</b>PC</div><div><b>{len(per_pr)}</b>printer</div></div>
<section class="panel list short"><div class="in"><div class="bar"><h1>Catatan Cetak {e(month_name(key))}</h1>{month_picker("/cetak", key, extra)}
<a class="btn sp" href="/cetak.csv?b={e(key)}">{icon("down")}Export Excel (CSV)</a></div>
<div class="pb"><h2>Per PC</h2>{table(per_pc, "PC", True)}<h2>Per printer</h2>{table(per_pr, "Printer")}<h2>Per ruangan</h2>{table(per_room, "Ruangan")}</div>
<div class="bar foot"><span class="sp">Dari log cetak Windows di PC yang memakai agent 1.6. Halaman = halaman x salinan, sesuai laporan driver printer
(cetakan batal atau kertas macet tetap terhitung). Fotokopi di mesin printer tidak tercatat. Nama dokumen tidak disimpan.</span></div></div></section>"""
    return page("Catatan Cetak", body, "/cetak", q)


def export_prints(b):
    start, end, key = month_range(b)
    comps = {c["mac"]: c for c in overview()}
    out = []
    for r in print_rows(start, end):
        src = print_source(r, comps)
        out.append([fmt_local(r["ts"]), src, room(src), r["username"], r["printer"], r["pages"], r["copies"],
                    (r["pages"] or 0) * (r["copies"] or 1), "ya" if r["color"] else "tidak"])
    return csv_text(["waktu", "pc", "ruangan", "user", "printer", "halaman", "salinan", "total_halaman", "warna"], out), key


# ---------------------------------------------------------------- keamanan
def render_security(t, q, error="", grp=""):
    comps = overview()
    with db() as d:
        s = settings(d)
        devs = d.execute("SELECT u.*, co.hostname FROM usb_devices u LEFT JOIN computers co ON co.mac=u.last_mac ORDER BY u.last_seen DESC LIMIT 500").fetchall()
        evs = d.execute("""SELECT ev.*, co.hostname FROM events ev LEFT JOIN computers co ON co.mac=ev.mac WHERE ev.type='flashdisk'
                           ORDER BY ev.ts DESC LIMIT 300""").fetchall()
    found = [(c, app_groups(c["_inv"], s)) for c in comps if match(c, q)]
    found = [x for x in found if x[1]]
    grp = grp if grp in APP_GROUPS else ""
    banned = [(c, [g for g in f if not grp or g[0] == grp]) for c, f in found]
    banned = [x for x in banned if x[1]]
    parts = [c for c in comps if extra_of(c).get("komp") and match(c, q)]
    blocked = sum(1 for c in comps if usb_blocked(s, c) and ver(c["agent_version"]) >= NEW_AGENT)
    lic = []
    for c in comps:
        if not match(c, q) or not c["_inv"]:
            continue
        inv = c["_inv"]
        why = [t2 for _, t2 in lic_problems(inv, s)]
        if inv.get("win_activated") is False:
            why.insert(0, "Windows belum aktif")
        if any(o.get("activated") is False for o in inv.get("office") or [] if isinstance(o, dict)):
            why.insert(0, "Office belum aktif")
        if why:
            lic.append((c, why))
    t = t if t in ("usb", "aplikasi", "lisensi", "komponen") else "usb"
    fl = seg([("/keamanan?t=usb", "Flashdisk", t == "usb"), ("/keamanan?t=aplikasi", f"Aplikasi ({len(found)})", t == "aplikasi"),
              ("/keamanan?t=lisensi", f"Lisensi ({len(lic)})", t == "lisensi"),
              ("/keamanan?t=komponen", f"Komponen berkurang ({len(parts)})", t == "komponen")])
    if t == "usb":
        rows = "".join(f"""<tr><td>{tag('dikenal', 'ok') if r['known'] else tag('tak dikenal', 's2')}</td><td>{e(r['model'] or '-')}</td>
<td class="mono">{e(r['serial'])}</td><td class="r">{num(r['size_gb'])}</td><td>{fmt_local(r['first_seen'])}</td><td>{fmt_local(r['last_seen'])}</td>
<td>{f'<a href="/pc/{e(r["last_mac"])}">{e(r["hostname"] or r["last_mac"])}</a>' if r['last_mac'] else '-'}</td>
<td><form method="post" action="/usb" class="rf">{form_key()}<input type="hidden" name="serial" value="{e(r['serial'])}">
<input name="label" value="{e(r['label'])}" maxlength="60" placeholder="mis. milik Farmasi" aria-label="Keterangan flashdisk">
<button name="known" value="{0 if r['known'] else 1}">{'Tandai tak dikenal' if r['known'] else 'Tandai dikenal'}</button></form></td></tr>""" for r in devs)
        log = "".join(f"<tr><td>{fmt_local(v['ts'])}</td><td>{pc_link(v)}</td><td class=wrap>{e(v['detail'])}</td></tr>" for v in evs)
        heads = [(x, "") for x in ("Status", "Merek / model", "Serial", "GB", "Pertama", "Terakhir", "PC terakhir", "Keterangan")]
        heads[3] = ("GB", "r")
        content = (grid(heads, rows, "Belum ada flashdisk yang tercatat (perlu agent 1.5).") +
                   f'<div class="pb"><h2>Riwayat dicolok</h2>{history(("Waktu", "PC", "Flashdisk"), log, "Belum ada.")}</div>')
        foot = (f"Pemblokiran: {USB_MODES.get(s['usb'], s['usb'])}, {blocked} PC terblokir. " + ("Flashdisk yang ditandai dikenal tidak dikirim ke Telegram. " if TELEGRAM else "") +
                "Keyboard, mouse, dan printer USB tidak ikut diblokir.")
    elif t == "aplikasi":
        counts = {k: sum(1 for _, f in found if any(g[0] == k for g in f)) for k in APP_GROUPS}
        sub = seg([(f"/keamanan?t=aplikasi&q={quote(q)}", "Semua", not grp)] +
                  [(f"/keamanan?t=aplikasi&g={k}&q={quote(q)}", f"{g[0]} ({counts[k]})", grp == k) for k, g in APP_GROUPS.items() if counts[k] or grp == k])
        rows = "".join(f"<tr><td>{pc_link(c)}</td><td>{e(room(c['hostname']))}</td><td>{el(c['username'] or '-', 150)}</td>"
                       f"<td class=wrap>{group_tags(f)}</td><td>{fmt_local(c['inventory_at'])}</td></tr>" for c, f in banned)
        content = (f'<div class="bar">{sub}</div>' +
                   grid([(x, "") for x in ("Nama PC", "Ruangan", "User", "Aplikasi terdeteksi", "Inventaris")], rows,
                        "Tidak ada aplikasi yang cocok dengan kelompok mana pun (daftar aplikasi terpasang perlu agent 1.5)."))
        counted = [g[0] for k, g in APP_GROUPS.items() if s.get(f"app_{k}_m") == "1"]
        foot = (f"Dihitung sebagai masalah: {e(', '.join(counted) or 'tidak ada')}. Merah = dihitung masalah, abu-abu = hanya dicatat. "
                "Kata kunci dicocokkan dengan nama dan penerbit aplikasi. Ubah di Pengaturan.")
    elif t == "lisensi":
        rows = "".join(f"<tr><td>{pc_link(c)}</td><td>{e(room(c['hostname']))}</td><td>{lic_text(c['_inv'])}</td>"
                       f"<td class=wrap>{''.join(tag(w, 's2') for w in why)}</td><td>{fmt_local(c['inventory_at'])}</td></tr>" for c, why in lic)
        content = grid([(x, "") for x in ("Nama PC", "Ruangan", "Jalur aktivasi", "Temuan", "Inventaris")], rows,
                       "Tidak ada tanda lisensi bermasalah (jalur aktivasi dan jejak aktivator perlu agent 1.6).")
        foot = ("Tanda, bukan bukti: KMS palsu atau di internet, sisa aktivator (KMSAuto, KMSpico, AAct), dan file hosts yang memblokir aktivasi. "
                f"Server KMS resmi: {e(s['kms_resmi'] or 'belum diisi (KMS di jaringan lokal dianggap resmi)')}. Ubah di Pengaturan.")
    else:
        rows = "".join(f"""<tr><td>{pc_link(c)}</td><td class="wrap">{'<br>'.join(f"{fmt_local(k.get('at'))}: {e(k.get('text'))}" for k in extra_of(c)['komp'])}</td>
<td><form method="post" action="/komponen/ok">{form_key()}<input type="hidden" name="mac" value="{e(c['mac'])}"><button>Sudah dicek</button></form></td></tr>""" for c in parts)
        content = grid([(x, "") for x in ("Nama PC", "Perubahan", "")], rows, "Tidak ada komponen yang berkurang.")
        foot = "RAM, disk, atau monitor yang berkurang dibanding inventaris sebelumnya. Bisa karena diganti petugas, rusak, atau dicabut."
    body = f"""{note_box(error)}<section class="panel list"><div class="in"><div class="bar"><h1>Keamanan</h1>{fl}<a class="btn sp" href="/pengaturan#pantau">Pengaturan</a></div>
{content}<div class="bar foot"><span class="sp">{foot}</span></div></div></section>"""
    return page("Keamanan", body, "/keamanan", q)


# ---------------------------------------------------------------- tiket (Lapor ke IT)
def render_tickets(st, q):
    with db() as d:
        rows = d.execute("""SELECT t.*, co.hostname, co.ip, co.note AS pcnote FROM tickets t LEFT JOIN computers co ON co.mac=t.mac
                            ORDER BY t.id DESC LIMIT 1000""").fetchall()
        lapor = settings(d)["lapor"] == "1"
    n = {k: sum(1 for r in rows if r["status"] == k) for k in TICKET_STATUS}
    st = st if st in TICKET_STATUS or st == "semua" else "baru"
    items = [r for r in rows if (st == "semua" or r["status"] == st) and (not q or q.lower() in f"{r['hostname']} {r['username']} {r['text']} {r['contact']}".lower())]
    fl = seg([(f"/tiket?s={k}", f"{t} ({n[k]})", k == st) for k, t in TICKET_STATUS.items()] + [("/tiket?s=semua", "Semua", st == "semua")])
    out = []
    for r in items:
        sel = "".join(f'<option value="{k}"{" selected" if r["status"] == k else ""}>{t}</option>' for k, t in TICKET_STATUS.items())
        out.append(f"""<tr><td>{fmt_local(r['ts'])}</td><td><a href="/pc/{e(r['mac'])}"><b>{e(r['hostname'] or r['mac'])}</b></a><br><span class="muted">{e(r['pcnote'] or room(r['hostname']))}</span></td>
<td>{e(r['username'] or '-')}<br><span class="muted">{e(r['contact'])}</span></td><td class="wrap">{e(r['text'])}</td>
<td><form method="post" action="/tiket" class="tk">{form_key()}<input type="hidden" name="id" value="{r['id']}">
<select name="status" aria-label="Status">{sel}</select><input name="petugas" value="{e(r['officer'])}" maxlength="60" placeholder="Petugas" aria-label="Petugas">
<input name="catatan" value="{e(r['note'])}" maxlength="200" placeholder="Catatan penanganan" aria-label="Catatan"><button>Simpan</button></form>
{f'<span class="muted">diubah {fmt_local(r["updated"])}</span>' if r['updated'] and r['updated'] != r['ts'] else ''}</td></tr>""")
    heads = [(x, "") for x in ("Waktu", "PC", "Pengguna", "Masalah", "Penanganan")]
    hint = ("Pengguna mengirim lewat ikon <b>Lapor ke IT</b> di desktop. Nama PC, IP, dan kondisi PC ikut tercatat otomatis."
            if lapor else "Ikon Lapor ke IT sedang dimatikan di Pengaturan.")
    body = f"""<div class="sum"><div class="{'d' if n['baru'] else ''}"><b>{n['baru']}</b>baru</div><div class="{'w' if n['proses'] else ''}"><b>{n['proses']}</b>ditangani</div>
<div class="g"><b>{n['selesai']}</b>selesai</div></div>
<section class="panel list"><div class="in"><div class="bar"><h1>Tiket</h1>{fl}</div>{grid(heads, "".join(out), "Tidak ada laporan.")}
<div class="bar foot"><span>{len(items)} laporan</span><span class="sp">{hint} Perlu agent 1.5.</span></div></div></section>"""
    return page("Tiket", body, "/tiket", q)


def save_ticket(f, now=None):
    now = now or now_utc()
    tid = f.get("id", "")
    status = f.get("status", "")
    if not tid.isdecimal() or status not in TICKET_STATUS:
        raise CommandError("Data tidak valid.")
    officer = officer_name(f.get("petugas", ""))
    if status != "baru" and not officer:
        raise CommandError("Isi nama petugas yang menangani.")
    with db() as c:
        r = c.execute("SELECT * FROM tickets WHERE id=?", (int(tid),)).fetchone()
        if not r:
            raise CommandError("Tiket tidak ditemukan.")
        note = " ".join(f.get("catatan", "").split())[:200]
        c.execute("UPDATE tickets SET status=?, officer=?, note=?, updated=? WHERE id=?", (status, officer, note, iso(now), int(tid)))
        if status != r["status"]:
            add_event(c, r["mac"], now, "tiket", f"{TICKET_STATUS[status]} oleh {officer or '-'}: {r['text'][:120]}")
            if status == "selesai":
                c.execute("INSERT INTO actions(mac, ts, officer, kind, text) VALUES (?,?,?,?,?)",
                          (r["mac"], iso(now), officer, "Bantuan pengguna", f"Tiket: {r['text'][:200]}" + (f" -> {note}" if note else "")))


# ---------------------------------------------------------------- pengumuman massal
def render_announce(error="", form=None, result=""):
    form = form or {}
    comps = overview()
    rooms = {}
    for c in comps:
        if c["online"]:
            rooms.setdefault(room(c["hostname"]), []).append(c)
    picked = set(form.get("ruang", []))
    boxes = "".join(f'<label class="ck"><input type="checkbox" name="ruang" value="{e(r)}"{" checked" if r in picked else ""}><span>{e(r)} ({len(cs)})</span></label>'
                    for r, cs in sorted(rooms.items()))
    with db() as d:
        recent = d.execute("""SELECT args, MIN(created) AS ts, officer, message, COUNT(*) AS n, SUM(CASE WHEN status='selesai' THEN 1 ELSE 0 END) AS ok,
                              SUM(CASE WHEN status IN ('menunggu','dikirim') THEN 1 ELSE 0 END) AS wait
                              FROM commands WHERE kind='umum' GROUP BY args, officer, message ORDER BY MIN(id) DESC LIMIT 30""").fetchall()
    rows = "".join(f"<tr><td>{fmt_local(r['ts'])}</td><td>{e(jload(r['args']).get('judul'))}</td><td class=wrap>{e(r['message'])}</td><td>{e(r['officer'])}</td>"
                   f"<td class=r>{r['n']}</td><td class=r>{r['ok']}</td><td class=r>{r['wait']}</td></tr>" for r in recent)
    tgt = form.get("target", "semua")
    sel = "".join(f'<option value="{k}"{" selected" if tgt == k else ""}>{t}</option>' for k, t in
                  (("semua", f"Semua PC yang menyala ({sum(c['online'] for c in comps)})"), ("ruang", "Ruangan yang dicentang"),
                   ("pelayanan", "PC pelayanan"), ("biasa", "PC biasa")))
    until = "".join(f'<option value="{m}"{" selected" if str(form.get("berlaku", "60")) == str(m) else ""}>{m} menit</option>' for m in (15, 60, 120, 240))
    msg = note_box(error, result)
    body = f"""<section class="panel cmd"><div class="in"><div class="ph"><h1>Pengumuman</h1></div><div class="pb">{msg}
<form method="post" action="/pengumuman" class="set">{form_key()}
<label for="ap">Nama petugas</label><input id="ap" name="petugas" required maxlength="60" value="{e(form.get('petugas', ''))}" autocomplete="name">
<label for="aj">Judul</label><input id="aj" name="judul" maxlength="80" value="{e(form.get('judul', 'Pemberitahuan dari Unit IT'))}">
<label for="ai">Isi</label><textarea id="ai" name="pesan" required maxlength="300" placeholder="mis. Jaringan akan maintenance pukul 22.00-23.00. Mohon simpan pekerjaan Anda.">{e(form.get('pesan', ''))}</textarea>
<label for="at">Kirim ke</label><select id="at" name="target">{sel}</select>
<span>Ruangan</span><div class="boxes">{boxes or '<span class="muted">Belum ada PC yang menyala.</span>'}</div>
<label for="ab">Berlaku</label><select id="ab" name="berlaku">{until}</select>
<span></span><div><button class="go">Kirim pengumuman</button></div></form>
<p class="why">Pengumuman tampil di jendela resmi pada PC yang sedang menyala dengan agent 1.5. PC yang menyala dalam masa berlaku juga menerimanya.
PC yang sedang menjalankan perintah lain dilewati.</p></div></div></section>
<section class="panel list"><div class="in"><div class="bar"><h1>Riwayat pengumuman</h1></div>
{grid([(x, "r" if x in ("PC", "Tampil", "Menunggu") else "") for x in ("Waktu", "Judul", "Isi", "Petugas", "PC", "Tampil", "Menunggu")], rows, "Belum ada pengumuman.")}</div></section>"""
    return page("Pengumuman", body, "/lainnya")


def send_announce(f, now=None):
    """Buat perintah "umum" untuk tiap PC sasaran. Hasil: teks ringkasan."""
    now = now or now_utc()
    officer = officer_name(f.get("petugas", [""])[0])
    message = " ".join(f.get("pesan", [""])[0].split())[:300]
    if not ADMIN_PASS:
        raise CommandError("Fitur ini hanya aktif bila password dashboard (LOGROK_ADMIN_PASS) sudah diisi.")
    if not officer or not message:
        raise CommandError("Isi nama petugas dan isi pengumuman.")
    target, rooms = f.get("target", ["semua"])[0], set(f.get("ruang", []))
    if target == "ruang" and not rooms:
        raise CommandError("Centang minimal satu ruangan.")
    grp = secrets.token_hex(6)
    args0 = {"judul": f.get("judul", [""])[0], "berlaku": f.get("berlaku", ["60"])[0], "grup": grp}
    sent, old, busy = 0, 0, 0
    with db() as c:
        close_stale(c, now)
        expire_commands(c, now)
        for comp in c.execute("SELECT * FROM computers").fetchall():
            if target == "ruang" and room(comp["hostname"]) not in rooms:
                continue
            if target in ("pelayanan", "biasa") and comp["role"] != target:
                continue
            if not c.execute("SELECT 1 FROM sessions WHERE mac=? AND end_ts IS NULL", (comp["mac"],)).fetchone():
                continue
            why = command_block(c, comp, "umum")
            if why:
                old += "agent" in why.lower()
                busy += "perintah" in why.lower()
                continue
            insert_command(c, comp["mac"], "umum", officer, message, None, check_args(c, comp, "umum", args0), now)
            sent += 1
    if not sent:
        raise CommandError(f"Tidak ada PC yang bisa menerima pengumuman ({old} PC agent lama, {busy} PC sedang ada perintah lain).")
    return f"Dikirim ke {sent} PC." + (f" Dilewati: {old} PC agent lama, {busy} PC sedang ada perintah lain." if old or busy else "")


# ---------------------------------------------------------------- menu Lainnya
def render_more():
    items = [("/tindakan", "Tindakan & SKP", "Catat pekerjaan petugas. Perintah jarak jauh tercatat otomatis."),
             ("/pengumuman", "Pengumuman", "Kirim pengumuman ke semua PC atau per ruangan."),
             ("/laporan", "Laporan bulanan", "Ringkasan jam nyala, listrik, masalah, dan tindakan. Siap cetak."),
             ("/peremajaan", "Peremajaan PC", "PC yang perlu diganti atau cukup di-upgrade."),
             ("/label", "Label QR", "Cetak label untuk ditempel di casing PC."),
             ("/cpu", "Pemakaian CPU", "PC yang CPU-nya paling sibuk dan program penyebabnya."),
             ("/cetak", "Catatan Cetak", "Jumlah halaman per PC, printer, dan ruangan."),
             ("/log", "Log Kejadian", "Semua kejadian: nyala, mati, ganti IP, perintah."),
             ("/agent", "Agent", "Versi agent di tiap PC dan update otomatis."),
             ("/pengaturan", "Pengaturan", "Identitas instansi, pemantauan, matikan otomatis.")]
    if ADMIN_PASS and is_admin():
        items.append(("/pengguna", "Akun petugas", "Buat akun tiap petugas dan lihat log siapa melakukan apa."))
    if ADMIN_PASS:
        items.append(("/akun", "Akun saya", "Ganti password akun Anda."))
    cards = "".join(f'<a class="kt" href="{u}"><b>{e(t)}</b><span>{e(d)}</span></a>' for u, t, d in items)
    return page("Lainnya", f'<section class="panel cmd"><div class="in"><div class="ph"><h1>Lainnya</h1></div><div class="kts">{cards}</div></div></section>', "/lainnya")


def settings_panels(error="", saved="", which=""):
    """Panel pengaturan fitur tambahan di halaman Pengaturan."""
    with db() as c:
        s = settings(c)
        res = jload((c.execute("SELECT v FROM server_state WHERE k='tg_hasil'").fetchone() or {}).get("v"))

    def ck(name, label):
        return f'<label class="ck"><input type="checkbox" name="{name}" value="1"{" checked" if s[name] == "1" else ""}><span>{label}</span></label>'

    def msg(w):
        return note_box(error if which == w else "", saved if which == w else "")
    usb = "".join(f'<option value="{k}"{" selected" if s["usb"] == k else ""}>{t}</option>' for k, t in USB_MODES.items())
    app_fields = ('<span></span><p class="why"><b>Kelompok aplikasi.</b> Kata kunci dipisah koma, dicocokkan dengan nama dan penerbit aplikasi '
                  'terpasang. Yang tidak dicentang tetap tercatat di Keamanan, tetapi tidak masuk PC Bermasalah.</p>' +
                  "".join(f'<label for="ag_{k}">{e(g[0])}</label><div><textarea id="ag_{k}" name="app_{k}" maxlength="1500">{e(s["app_" + k])}</textarea>'
                          f'{ck("app_" + k + "_m", "Hitung sebagai masalah")}</div>' for k, g in APP_GROUPS.items()))
    pantau = f"""{msg("fitur")}<form method="post" action="/pengaturan/fitur" class="set">{form_key()}
<label for="sp">Alamat yang di-ping</label><input id="sp" name="ping" value="{e(s['ping'])}" maxlength="300" placeholder="mis. 10.10.1.5, simrs.rsud.local">
<span></span><p class="why">Selain gateway dan server LOG-ROK. Maksimal 5 alamat, mis. server SIMRS, PACS, printer jaringan.</p>
<label for="si">Cek internet</label><input id="si" name="inet" value="{e(s['inet'])}" maxlength="63" placeholder="mis. 8.8.8.8 atau google.com">
<span></span><p class="why">Satu alamat di internet. Bila ping ke alamat ini berhasil, kartu PC menampilkan tanda terhubung ke internet. Kosongkan untuk mematikan.</p>
<label for="su">Flashdisk</label><select id="su" name="usb">{usb}</select>
{'<span></span>' + ck("usb_beritahu", "Kirim pemberitahuan saat flashdisk tak dikenal dicolok") if TELEGRAM else ""}
{app_fields}
<label for="sk2">Server KMS resmi</label><input id="sk2" name="kms_resmi" value="{e(s['kms_resmi'])}" maxlength="300" placeholder="kosong = semua KMS di jaringan lokal dianggap resmi">
<span></span>{ck("lapor", "Tampilkan ikon <b>Lapor ke IT</b> di desktop PC pengguna")}
<span></span><div><button class="go">Simpan</button></div></form>"""
    jadwal = f"""{msg("jadwal")}<form method="post" action="/pengaturan/jadwal" class="set">{form_key()}
<span></span>{ck("jadwal", "Matikan otomatis PC biasa yang masih menyala")}
<label for="sj">Mulai pukul</label><input id="sj" type="time" name="jadwal_jam" value="{e(s['jadwal_jam'])}" required>
<label for="sk">Kecuali ruangan</label><input id="sk" name="jadwal_kecuali" value="{e(s['jadwal_kecuali'])}" maxlength="300" placeholder="mis. IGD, ICU, LAB">
<span></span><div><button class="go">Simpan</button></div></form>
<p class="why">Hanya PC berjenis <b>PC biasa</b> dengan agent 1.5. PC pelayanan tidak pernah dimatikan. Pengguna melihat peringatan 10 menit dan bisa menekan
<b>Tunda 1 jam</b>. Berlaku sampai pukul 05.00. Ruangan ditebak dari nama PC, mis. FARMASI-037 = FARMASI.</p>"""
    kinds = set(s["tg_jenis"].split(","))
    boxes = "".join(f'<label class="ck"><input type="checkbox" name="tg_jenis" value="{k}"{" checked" if k in kinds else ""}><span>{e(t)}</span></label>'
                    for k, t in TG_KINDS.items())
    last = ""
    if res.get("at"):
        last = f'<p class="why">Pengiriman terakhir {fmt_local(res["at"])}: ' + (tag("gagal", "s1") + " " + e(res["error"]) if res.get("error") else tag("berhasil", "ok")) + "</p>"
    tg = f"""{msg("telegram")}<form method="post" action="/pengaturan/telegram" class="set">{form_key()}
<label for="tt">Token bot</label><input id="tt" name="tg_token" type="password" autocomplete="off" maxlength="120" placeholder="{'tersimpan, kosongkan bila tidak diganti' if s['tg_token'] else '123456789:ABC...'}">
<label for="tc">Chat ID</label><input id="tc" name="tg_chat" value="{e(s['tg_chat'])}" maxlength="40" placeholder="mis. -1001234567890 (grup) atau 123456789">
<span>Kirim bila</span><div class="boxes">{boxes}</div>
<span></span><div><button class="go">Simpan</button><button name="uji" value="1">Kirim pesan uji</button>{'<button name="hapus" value="1">Hapus token</button>' if s['tg_token'] else ''}</div></form>{last}
<details class="more"><summary>Cara membuat bot Telegram</summary><ol><li>Di Telegram, buka <b>@BotFather</b>, kirim <b>/newbot</b>, ikuti langkahnya, lalu salin token yang diberikan.</li>
<li>Buat grup untuk tim IT, tambahkan bot itu ke grup, lalu kirim satu pesan apa saja di grup.</li>
<li>Buka <span class="mono">https://api.telegram.org/bot&lt;token&gt;/getUpdates</span> di browser. Angka <b>chat id</b> grup diawali tanda minus.</li>
<li>Isi token dan Chat ID di sini, lalu klik <b>Kirim pesan uji</b>.</li></ol>Server LOG-ROK perlu akses internet ke api.telegram.org.</details>"""
    tamu = f"""{msg("tamu")}<form method="post" action="/pengaturan/tamu" class="set">{form_key()}
<span></span>{ck("tamu", "Tampilkan tombol <b>Masuk sebagai tamu</b> di halaman login")}
<span></span><div><button class="go">Simpan</button></div></form>
<p class="why">Tamu masuk tanpa password dan hanya melihat peta, daftar Paling capek, dan uptime tiap PC. IP, user, masalah, dan inventaris tidak dikirim.
Bila dimatikan, tamu yang sedang membuka peta ikut keluar.</p>"""
    return (panel("Pemantauan &amp; keamanan", pantau, "agent 1.5", pad=True).replace('<section class="panel', '<section id="pantau" class="panel', 1) +
            panel("Matikan otomatis", jadwal, "hemat listrik", pad=True) + (panel("Akses tamu", tamu, pad=True) if ADMIN_PASS else "") + (panel("Pemberitahuan Telegram", tg, pad=True) if TELEGRAM else ""))


def save_feature_settings(which, f):
    """f: dict nama -> daftar nilai (parse_qs)."""
    def one(k):
        return " ".join(f.get(k, [""])[0].split())
    new = {}
    if which == "fitur":
        new = {"ping": one("ping")[:300], "usb": one("usb") if one("usb") in USB_MODES else "tidak",
               "lapor": "1" if one("lapor") else "0", "inet": one("inet").strip()[:63]}
        new["kms_resmi"] = ", ".join(w for w in banned_list(f.get("kms_resmi", [""])[0]) if re.fullmatch(r"[A-Za-z0-9.\-:]{3,80}", w))[:300]
        for k in APP_GROUPS:
            new["app_" + k] = ", ".join(banned_list(f.get("app_" + k, [""])[0]))[:1500]
            new["app_" + k + "_m"] = "1" if one("app_" + k + "_m") else "0"
        if TELEGRAM:   # selama Telegram mati, kotak ini tidak tampil: nilai lama dibiarkan
            new["usb_beritahu"] = "1" if one("usb_beritahu") else "0"
        bad = [t for t in re.split(r"[\s,;]+", new["ping"]) if t and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,62}", t)]
        if new["inet"] and not inet_target(new):
            bad.append(new["inet"])
        if bad:
            raise CommandError(f"Alamat tidak valid: {', '.join(bad)}")
    elif which == "tamu":
        new = {"tamu": "1" if one("tamu") else "0"}
    elif which == "jadwal":
        if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", one("jadwal_jam")):
            raise CommandError("Isi jam dengan format JJ:MM.")
        new = {"jadwal": "1" if one("jadwal") else "0", "jadwal_jam": one("jadwal_jam"), "jadwal_kecuali": one("jadwal_kecuali")[:300].upper()}
    elif which == "telegram":
        with db() as c:
            cur_s = settings(c)
        token = one("tg_token") or cur_s["tg_token"]
        if one("hapus"):
            token = ""
        chat = one("tg_chat")
        if chat and not re.fullmatch(r"-?[0-9]{3,20}|@[A-Za-z0-9_]{4,40}", chat):
            raise CommandError("Chat ID berupa angka (grup diawali tanda minus), atau @namachannel.")
        if token and not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_\-]{20,80}", token):
            raise CommandError("Token bot tidak sesuai format (contoh: 123456789:ABC...).")
        new = {"tg_token": token, "tg_chat": chat, "tg_jenis": ",".join(k for k in f.get("tg_jenis", []) if k in TG_KINDS)}
        with db() as c:
            if token != cur_s["tg_token"] or chat != cur_s["tg_chat"]:
                c.execute("DELETE FROM server_state WHERE k IN ('tg_aktif','tg_hasil')")
    with db() as c:
        for k, v in new.items():
            put_state(c, "set_" + k, v)
    if which == "telegram" and one("uji"):
        if not (new["tg_token"] and new["tg_chat"]):
            raise CommandError("Isi token bot dan Chat ID dulu.")
        with db() as c:
            idn = identity(c)
        err = send_telegram(new["tg_token"], new["tg_chat"], f"LOG-ROK terhubung. Pemberitahuan untuk {idn['unit']}, {idn['org']} akan dikirim ke sini.")
        with db() as c:
            put_state(c, "tg_hasil", json.dumps({"at": iso(now_utc()), "error": err}))
        if err:
            raise CommandError("Tersimpan, tetapi pesan uji gagal: " + err)
        return "Tersimpan. Pesan uji terkirim, cek Telegram."
    return "Tersimpan."


# =============================================================== LOGIN
SESSION_COOKIE = "logrok_sesi"
SESSION_SHORT, SESSION_LONG = 12 * 3600, 30 * 86400
CREDIT = "Dikembangkan oleh Bachrun Alich Qodrah · Divisi End User Support · 2026"
SLIDES = [   # gambar dari data simulasi, bukan PC sungguhan, karena halaman login terbuka untuk siapa saja di jaringan
    ("Peta PC", "Satu orang satu PC. Lobi untuk yang menyala, kemah untuk yang mati. Makin merah, makin lama menyala."),
    ("Kartu PC", "Klik orangnya untuk melihat uptime, masalah, dan mengirim pengingat restart."),
    ("Online / Offline", "PC yang lupa dimatikan, lengkap dengan lama menyala dan pemakaian listriknya."),
    ("PC Bermasalah", "Disk hampir penuh, antivirus mati, Windows belum aktif, diurutkan dari yang paling berbahaya."),
    ("Rincian PC", "Jaringan, riwayat IP, Reliability Monitor, dan inventaris dalam satu halaman."),
    ("Inventaris", "Merek, CPU, RAM, disk, dan lisensi semua PC. Bisa diunduh ke Excel."),
]
_fails, _fails_lock = {}, threading.Lock()   # IP -> [salah berturut-turut, dikunci sampai]


def _session_key():
    """Kunci sesi berasal dari password dan token: password diganti, semua sesi lama ikut tidak berlaku."""
    return hashlib.sha256(b"logrok-sesi\0" + ADMIN_PASS.encode() + b"\0" + TOKEN.encode()).digest()


def make_session(remember, now=None, user=None):
    """Isi cookie sesi. Admin (password dashboard): exp.ingat.tanda. Akun petugas: exp.ingat.nama.versi.tanda;
    versi berasal dari hash password, jadi password diganti atau akun dinonaktifkan = sesinya ikut tidak berlaku."""
    body = f"{int((now or time.time()) + (SESSION_LONG if remember else SESSION_SHORT))}.{1 if remember else 0}"
    if user and user.get("role") == GUEST_ROLE:
        body += f".{GUEST_USER}.{GUEST_USER}"   # tamu tanpa akun: penanda tetap, bukan hash password
    elif user and user.get("username") != ADMIN_USER:
        body += f".{user['username']}.{user_ver(user)}"
    return body + "." + hmac.new(_session_key(), body.encode(), "sha256").hexdigest()


def valid_session(value, now=None):
    """Pengguna pemilik sesi (dict) atau False."""
    parts = (value or "").split(".")
    if len(parts) not in (3, 5):
        return False
    exp, rem, sig = parts[0], parts[1], parts[-1]
    if not exp.isdecimal() or rem not in ("0", "1"):
        return False
    good = hmac.new(_session_key(), ".".join(parts[:-1]).encode(), "sha256").hexdigest()
    if not (hmac.compare_digest(sig.encode(), good.encode()) and int(exp) > (now or time.time())):
        return False
    if len(parts) == 3:
        return dict(ADMIN)
    if parts[2] == GUEST_USER and parts[3] == GUEST_USER:
        return dict(GUEST) if guest_allowed() else False   # akses tamu dimatikan: sesi tamu yang ada ikut berakhir
    u = get_user(parts[2])
    return u if u and u["active"] and hmac.compare_digest(user_ver(u).encode(), parts[3].encode()) else False


# ---- akun petugas: tiap orang punya nama pengguna dan password sendiri, jadi tindakan tercatat atas namanya
ADMIN_USER = "admin"
ADMIN = {"username": ADMIN_USER, "name": "Admin", "role": "admin", "active": 1}
USER_ROLES = {"petugas": "Petugas", "admin": "Admin (boleh mengatur akun)"}
# tamu: masuk tanpa password lewat tombol di halaman login, hanya boleh melihat peta Dashboard dan kartu PC
GUEST_USER = GUEST_ROLE = "tamu"
GUEST = {"username": GUEST_USER, "name": "Tamu", "role": GUEST_ROLE, "active": 1}
GUEST_PATHS = ("/", "/api/peta")


def guest_allowed():
    with db() as c:
        return settings(c)["tamu"] == "1"


def is_guest():
    u = me()
    return bool(u and u.get("role") == GUEST_ROLE)
PW_MIN = 8


def hash_pw(pw, salt=None, n=200_000):
    salt = salt or secrets.token_bytes(16)
    return f"pbkdf2_sha256${n}${salt.hex()}${hashlib.pbkdf2_hmac('sha256', pw.encode(), salt, n).hex()}"


def check_pw(pw, stored):
    try:
        _, n, salt, h = stored.split("$")
        return hmac.compare_digest(hash_pw(pw, bytes.fromhex(salt), int(n)).split("$")[3], h)
    except (ValueError, AttributeError):
        return False


def user_ver(u):
    return hashlib.sha256(u["pw"].encode()).hexdigest()[:12]


def get_user(username):
    if not re.fullmatch(r"[a-z0-9_-]{3,32}", username or ""):
        return None
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(r) if r else None


def me():
    """Pengguna yang sedang login pada permintaan ini (None bila dashboard tanpa password)."""
    return getattr(_req, "user", None)


def is_admin():
    u = me()
    return not ADMIN_PASS or bool(u and u["role"] == "admin")


def officer_name(given):
    """Nama petugas untuk catatan: akun petugas selalu memakai namanya sendiri; admin bersama tetap mengetik nama."""
    u = me()
    if u and u["username"] != ADMIN_USER:
        return u["name"][:60]
    return " ".join(str(given or "").split())[:60]


def log_user(act, detail="", username=None, ip=None, now=None):
    u = me()
    who = username or (u["username"] if u else "-")
    env = getattr(_req, "env", None) or {}
    with db() as c:
        c.execute("INSERT INTO user_log(ts, username, act, detail, ip) VALUES (?,?,?,?,?)",
                  (iso(now or now_utc()), who[:40], act[:40], str(detail)[:400], (ip if ip is not None else env.get("REMOTE_ADDR", ""))[:45]))


SECRET_FIELDS = {"kunci", "sandi", "sandi2", "pw", "password", "token", "tg_token"}


def post_detail(raw):
    """Ringkasan isi formulir untuk log aktivitas, tanpa password dan kunci formulir."""
    try:
        f = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
    except ValueError:
        return ""
    return "; ".join(f"{k}={','.join(v)[:80]}" for k, v in f.items() if k not in SECRET_FIELDS and not k.startswith("id_logo"))[:400]


def user_check(username, password):
    """Cek login. Nama kosong atau "admin" = password dashboard; selainnya akun petugas yang aktif."""
    username = (username or "").strip().lower()
    if username in ("", ADMIN_USER):
        return dict(ADMIN) if ADMIN_PASS and hmac.compare_digest(password.encode(), ADMIN_PASS.encode()) else None
    u = get_user(username)
    if u and u["active"] and check_pw(password, u["pw"]):
        return u
    if not u:
        hash_pw(password)   # waktu sama dengan akun yang ada, supaya nama pengguna tidak bisa ditebak dari lamanya jawaban
    return None


def _cookie(environ, name):
    for part in environ.get("HTTP_COOKIE", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return ""


def _same_origin(environ):
    """Formulir POST harus datang dari halaman LOG-ROK sendiri. Browser lama tanpa header Origin tetap diterima."""
    o = environ.get("HTTP_ORIGIN")
    return not o or o.split("://", 1)[-1] == environ.get("HTTP_HOST", "")


def safe_next(n):
    return n if n.startswith("/") and not n.startswith("//") and "\\" not in n and not n.startswith("/login") else "/"


def login_wait(ip, now=None):
    with _fails_lock:
        f = _fails.get(ip)
        return max(0, int(f[1] - (now or time.time()) + .999)) if f else 0


def login_attempt(ip, password, now=None, username="", out=None):
    """Hasil: (berhasil, detik tunggu). Lima kali salah: dikunci 30 detik, berlipat sampai 15 menit.
    out (dict) diisi pengguna yang berhasil masuk."""
    now = now or time.time()
    if login_wait(ip, now):
        return False, login_wait(ip, now)
    u = user_check(username, password) if ADMIN_PASS else None
    ok = bool(u)
    if ok and out is not None:
        out.update(u)
    with _fails_lock:
        if ok:
            _fails.pop(ip, None)
            return True, 0
        if len(_fails) > 5000:
            _fails.clear()
        f = _fails.setdefault(ip, [0, 0])
        f[0] += 1
        if f[0] >= 5:
            f[1] = now + min(900, 30 * 2 ** (f[0] - 5))
        return False, max(0, int(f[1] - now + .999))


LOGIN_CSS = """
body.masuk{display:block;min-height:100dvh;background:linear-gradient(rgb(10 14 24/.8),rgb(10 14 24/.8)),var(--bg) url(/peta.jpg) center/cover fixed}
.lg{padding:0;overflow:visible}
.lg{display:grid;grid-template-columns:minmax(380px,1fr) minmax(0,1.35fr);min-height:100dvh}
.lg>.kiri{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;padding:32px 24px}
.kartu{width:min(400px,100%);background:var(--gold)}.kartu>.in{padding:24px 26px 22px}
.merek{display:flex;align-items:center;gap:12px;margin-bottom:20px}.merek img{background:var(--bg);clip-path:var(--px);padding:5px;box-sizing:content-box}
.merek b{display:block;font-size:24px;font-weight:800;line-height:1.1}.merek span{color:var(--soft);font-size:14px}
.org{display:flex;align-items:center;gap:10px;margin:-6px 0 18px;padding:8px 10px;background:var(--pan2);clip-path:var(--px);font-size:14px;line-height:1.25}
.org img{width:34px;height:34px;object-fit:contain;background:#fff;padding:2px;flex:none}.org span{color:var(--soft)}
.kartu h1{font-size:22px;margin:0 0 4px}.kartu .why{margin:0 0 16px}
.kartu form{display:grid;gap:8px}.kartu label{color:var(--soft);font-size:14px}
.pw{display:flex;gap:6px}.pw input{flex:1;height:40px;font-size:16px}.pw button{height:40px;flex:none;width:68px}
.kartu .ck{margin:4px 0 8px;font-size:14px}.kartu button.go{height:42px;font-size:16px}
.kartu form.tamu{margin-top:14px;padding-top:14px;border-top:2px dashed var(--edge);display:grid;gap:6px;text-align:center}
.kartu form.tamu button{height:38px;font-size:15px}.kartu form.tamu span{color:var(--soft);font-size:13px}
.kartu .warn{margin:0 0 14px}
.kredit{margin:0;color:var(--soft);font-size:12.5px;line-height:1.45;text-align:center;opacity:.85}.kredit b{color:var(--ink);font-weight:600}
.lg>.kanan{display:flex;flex-direction:column;justify-content:center;gap:14px;padding:32px clamp(20px,4vw,56px);background:rgb(8 11 19/.6);border-left:2px solid var(--edge)}
.kanan h2{font-size:15px;font-weight:600;color:var(--soft);margin:0}
.layar{background:var(--gold);clip-path:var(--px);padding:2px}.layar>.in{clip-path:var(--px);overflow:hidden;background:#0b0e16}
.rel{display:flex;transition:transform .7s cubic-bezier(.3,.9,.3,1)}
.rel figure{flex:0 0 100%;margin:0}.rel img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;object-position:top left;background:#151b28}
.rel figcaption{padding:12px 16px 14px;border-top:2px solid var(--edge);min-height:72px}.rel figcaption b{display:block;font-size:18px}.rel figcaption span{color:var(--soft)}
.titik{display:flex;gap:6px;flex-wrap:wrap}
.titik button{width:34px;height:12px;padding:0;background:var(--pan3);box-shadow:var(--naik);position:relative;overflow:hidden}
.titik button:active{padding:0}.titik button[aria-current=true]{background:var(--edge)}
.titik button[aria-current=true] i{position:absolute;inset:0;background:var(--sun);transform-origin:left;animation:isi 6s linear both}
.kanan:hover .titik i,.kanan:focus-within .titik i{animation-play-state:paused}
@keyframes isi{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.diam .rel{transition:none}.diam .titik i{animation:none!important;transform:none}
@media(max-width:900px){.lg{grid-template-columns:1fr;min-height:0}.lg>.kanan{border-left:0;border-top:2px solid var(--edge);padding:20px 12px 28px}.lg>.kiri{padding:24px 12px}}
"""

LOGIN_JS = """
(function(){
if(self!==top){try{top.location.replace('/login?next='+encodeURIComponent(top.location.pathname+top.location.search));return}catch(x){}}
var l=document.querySelector('.lihat'),pw=document.getElementById('sandi');
if(l)l.onclick=function(){var s=pw.type=='password';pw.type=s?'text':'password';l.textContent=s?'Tutup':'Lihat';l.setAttribute('aria-pressed',s);pw.focus()};
var r=document.querySelector('.rel');if(!r)return;
var f=[].slice.call(r.children),d=[].slice.call(document.querySelectorAll('.titik button')),i=0,t=0,diam=document.documentElement.classList.contains('diam');
function ke(n){i=(n+f.length)%f.length;r.style.transform='translateX('+(-100*i)+'%)';
 f.forEach(function(x,k){x.inert=k!=i;var g=x.querySelector('img');if(k==(i+1)%f.length&&g.loading=='lazy')g.loading='eager'});
 d.forEach(function(b,k){b.setAttribute('aria-current',k==i);b.innerHTML=k==i?'<i></i>':''})}
function jalan(){clearInterval(t);if(!diam&&!document.hidden)t=setInterval(function(){if(!box.matches(':hover,:focus-within'))ke(i+1)},6000)}
var box=document.querySelector('.kanan');
d.forEach(function(b,k){b.onclick=function(){ke(k);jalan()}});
document.addEventListener('visibilitychange',jalan);ke(0);jalan();
})();
"""


def render_login(error="", nxt="/", who=""):
    with db() as c:
        idn = identity(c)
    org = (f'<div class="org">{f"""<img alt="" src="data:image/png;base64,{e(idn["logo"])}">""" if idn["logo"] else ""}'
           f'<div><b>{e(idn["org"])}</b><br><span>{e(idn["unit"])}</span></div></div>') if idn["org"] != "RSUD" or idn["logo"] else ""
    err = f'<div class="warn red" role="alert">{e(error)}</div>' if error else ""
    tamu = ('<form method="post" action="/login" class="tamu"><input type="hidden" name="tamu" value="1"><button>Masuk sebagai tamu</button>'
            '<span>Hanya melihat peta dan kartu PC, tanpa password</span></form>') if guest_allowed() else ""
    figs = "".join(f'<figure><img src="/sorot/{n}.jpg" alt="Contoh tampilan {e(t)}" width="1440" height="810"{" loading=lazy" if n > 1 else ""}>'
                   f'<figcaption><b>{e(t)}</b><span>{e(d)}</span></figcaption></figure>' for n, (t, d) in enumerate(SLIDES, 1))
    dots = "".join(f'<button type="button" aria-label="Tampilan {n}: {e(t)}"></button>' for n, (t, _) in enumerate(SLIDES, 1))
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Masuk · {APP}</title>{PWA_HEAD}
<script>try{{if(localStorage.getItem("logrok-diam")=="1")document.documentElement.classList.add("diam")}}catch(x){{}}</script>
<style>{CSS}{LOGIN_CSS}</style></head><body class="masuk">
<main class="lg"><section class="kiri"><div class="panel kartu"><div class="in">
<div class="merek"><img class="f" data-logo alt="" width="48" height="48"><div><b>{APP}</b><span>{APP_LONG}</span></div></div>{org}
<h1>Masuk</h1><p class="why">Pantau nyala-mati, masalah, dan inventaris PC.</p>{err}
<form method="post" action="/login"><input type="hidden" name="next" value="{e(nxt)}">
<label for="pengguna">Nama pengguna</label>
<input id="pengguna" name="pengguna" value="{e(who)}" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="32" placeholder="kosongkan bila memakai password admin">
<label for="sandi">Password</label>
<div class="pw"><input id="sandi" name="sandi" type="password" autocomplete="current-password" required><button type="button" class="lihat" aria-pressed="false" aria-controls="sandi">Lihat</button></div>
<label class="ck"><input type="checkbox" name="ingat" value="1"><span>Tetap masuk di komputer ini (30 hari)</span></label>
<button class="go">Masuk</button></form>{tamu}</div></div>
<p class="kredit">Dikembangkan oleh <b>Bachrun Alich Qodrah</b><br>Divisi End User Support · 2026</p></section>
<section class="kanan" aria-label="Sekilas tampilan {APP}" aria-roledescription="carousel"><h2>Sekilas {APP}</h2>
<div class="layar"><div class="in"><div class="rel" aria-live="polite">{figs}</div></div></div><div class="titik">{dots}</div></section></main>
<script src="/orang.js"></script><script>{LOGIN_JS}</script></body></html>"""


def post_login(start_response, environ, raw):
    f = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
    nxt = safe_next(f.get("next", "/"))
    if not _same_origin(environ):
        return _resp(start_response, 403, "Formulir tidak dikenal.")
    ip = environ.get("REMOTE_ADDR", "")
    if f.get("tamu") == "1" and not guest_allowed():
        return _resp(start_response, 403, render_login("Akses tamu sedang dimatikan.", nxt))
    if f.get("tamu") == "1":   # tamu: tanpa password, sesi pendek, hanya peta
        log_user("masuk", "tamu", username=GUEST_USER, ip=ip)
        return _resp(start_response, 303, "", extra={"Location": "/", "Set-Cookie": f"{SESSION_COOKIE}={make_session(False, user=GUEST)}; Path=/; HttpOnly; SameSite=Lax"})
    who, user = (f.get("pengguna") or "").strip().lower()[:32], {}
    ok, wait = login_attempt(ip, f.get("sandi", ""), username=who, out=user)
    if not ok:
        if not wait:
            log_user("gagal masuk", "", username=who or ADMIN_USER, ip=ip)
        msg = f"Terlalu banyak percobaan. Coba lagi dalam {wait} detik." if wait else "Password salah, atau nama pengguna tidak dikenal."
        return _resp(start_response, 429 if wait else 401, render_login(msg, nxt, who))
    log_user("masuk", "", username=user["username"], ip=ip)
    rem = f.get("ingat") == "1"
    ck = f"{SESSION_COOKIE}={make_session(rem, user=user)}; Path=/; HttpOnly; SameSite=Lax" + (f"; Max-Age={SESSION_LONG}" if rem else "")
    return _resp(start_response, 303, "", extra={"Location": nxt, "Set-Cookie": ck})


# =============================================================== HTTP (WSGI)
STATUS = {200: "200 OK", 303: "303 See Other", 304: "304 Not Modified", 400: "400 Bad Request", 401: "401 Unauthorized", 403: "403 Forbidden",
          404: "404 Not Found", 413: "413 Payload Too Large", 429: "429 Too Many Requests", 500: "500 Internal Server Error"}


_req = threading.local()   # permintaan yang sedang dilayani thread ini (environ, pengguna)
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
       "font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'self'")


def _resp(start_response, code, body, ctype="text/html; charset=utf-8", extra=None, zip_ok=True):
    data = body.encode("utf-8") if isinstance(body, str) else body
    env = getattr(_req, "env", None) or {}
    extra = dict(extra or {})
    # halaman dan JSON dikompres gzip: 3-6x lebih kecil, terasa di HP dan Wi-Fi lemah
    if zip_ok and len(data) > 1400 and ctype.startswith(("text/", "application/json")) and "gzip" in env.get("HTTP_ACCEPT_ENCODING", ""):
        data = gzip.compress(data, 5)
        extra.update({"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    headers = {"Content-Type": ctype, "Content-Length": str(len(data)), "Cache-Control": "no-store",
               "X-Frame-Options": "SAMEORIGIN", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", **extra}
    if ctype.startswith("text/html"):
        headers["Content-Security-Policy"] = CSP
    start_response(STATUS.get(code, f"{code} X"), list(headers.items()))
    return [data]


def _authorized(environ):
    _req.user = None
    if not ADMIN_PASS:
        return True
    u = valid_session(_cookie(environ, SESSION_COOKIE))
    if u:
        _req.user = u
        return True
    h = environ.get("HTTP_AUTHORIZATION", "")   # tetap diterima untuk skrip dan alat lain
    if h.startswith("Basic "):
        try:
            name, _, pw = base64.b64decode(h[6:]).decode("utf-8").partition(":")
            u = user_check(name, pw)
            if u:
                _req.user = u
                return True
        except (ValueError, UnicodeDecodeError):
            pass
    return False


def _json(start_response, code, obj):
    return _resp(start_response, code, json.dumps(obj, default=str), "application/json")


def app(environ, start_response):
    """Aplikasi WSGI utama (dijalankan oleh run_local.py)."""
    _req.env = environ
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
    if path == "/api/agent" and method == "GET":
        if not hmac.compare_digest(environ.get("HTTP_X_TOKEN", "").encode(), TOKEN.encode()):
            return _json(start_response, 401, {"ok": False, "error": "token salah"})
        rel = agent_release()
        return _json(start_response, 200, {k: rel[k] for k in ("version", "script", "signature")}) if rel else _json(start_response, 404, {"ok": False})
    if path == "/api/ping":
        return _json(start_response, 200, {"ok": True, "app": APP, "version": VERSION})

    # ---- halaman login dan file yang boleh dibuka sebelum login (tanpa data PC)
    if path == "/login":
        if method == "POST":
            return post_login(start_response, environ, environ["wsgi.input"].read(length) if length else b"")
        if not ADMIN_PASS or _authorized(environ):
            return _resp(start_response, 303, "", extra={"Location": safe_next(g("next"))})
        return _resp(start_response, 200, render_login(nxt=safe_next(g("next") or "/")))
    if path == "/keluar" and method == "POST":
        if not _same_origin(environ):
            return _resp(start_response, 403, "Formulir tidak dikenal.")
        if ADMIN_PASS and _authorized(environ):
            log_user("keluar")
        return _resp(start_response, 303, "", extra={"Location": "/login" if ADMIN_PASS else "/",
                                                     "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
    if path in ("/manifest.webmanifest", "/sw.js") or re.fullmatch(r"/ikon-(192|512|maskable-512)\.png", path):
        kind = {"webmanifest": "application/manifest+json", "js": "text/javascript; charset=utf-8", "png": "image/png"}[path.rsplit(".", 1)[1]]
        return static(start_response, environ, path[1:], kind, "no-cache" if path == "/sw.js" else "private, max-age=86400")
    if path == "/sofia-sans.woff2":
        return static(start_response, environ, "sofia-sans.woff2", "font/woff2", "private, max-age=604800")
    if path in ("/orang.js", "/peta.js"):
        return static(start_response, environ, path[1:], "text/javascript; charset=utf-8")
    if path == "/peta.jpg":
        return static(start_response, environ, "peta.jpg", "image/jpeg", "private, max-age=86400")
    if path in ("/jalur1.webp", "/jalur2.webp"):
        return static(start_response, environ, path[1:], "image/webp", "private, max-age=86400")
    m = re.fullmatch(r"/sorot/([1-9])\.jpg", path)
    if m and int(m.group(1)) <= len(SLIDES):
        try:
            return _resp(start_response, 200, asset(f"sorot/{m.group(1)}.jpg"), "image/jpeg", {"Cache-Control": "private, max-age=86400"})
        except OSError:
            return _resp(start_response, 404, "Tidak ditemukan")

    # ---- dashboard (pakai password admin bila diset)
    if not _authorized(environ):
        if method == "GET" and not path.startswith("/api/"):
            back = path + ("?" + environ["QUERY_STRING"] if environ.get("QUERY_STRING") else "")
            return _resp(start_response, 303, "", extra={"Location": "/login?next=" + quote(back, safe="")})
        return _resp(start_response, 401, "Perlu login")
    if is_guest() and not (method == "GET" and path in GUEST_PATHS and (path != "/" or not (g("f") or g("q") or g("p")))):
        return _resp(start_response, 403, page("Akses tamu", panel("Akses tamu", '<p class="why">Akun tamu hanya bisa melihat peta dan kartu PC. '
                                                                 '<a href="/">Kembali ke peta</a>, atau keluar lalu masuk dengan akun petugas.</p>', pad=True), "/"))
    if method == "POST" and not _same_origin(environ):   # semua formulir dashboard harus datang dari halaman LOG-ROK sendiri
        return _resp(start_response, 403, "Formulir tidak dikenal.")
    if method == "POST" and ADMIN_PASS:   # catat siapa melakukan apa: setiap formulir yang berhasil masuk log aktivitas
        body = environ["wsgi.input"].read(length) if length else b""
        environ["wsgi.input"] = io.BytesIO(body)
        real_sr = start_response

        def start_response(status, headers, *a):
            if int(status[:3]) < 400 and path != "/pengguna":
                try:
                    log_user(POST_ACT.get(path, path), post_detail(body))
                except Exception:
                    pass
            return real_sr(status, headers, *a)
    try:
        if path in ("/pengguna", "/akun"):
            return users_page(start_response, environ, method, path, length, g)
        if method == "POST" and path == "/role":
            raw = environ["wsgi.input"].read(length) if length else b""
            update_settings(parse_qs(raw.decode("utf-8"), keep_blank_values=True))
            back = environ.get("HTTP_REFERER") or "/"
            return _resp(start_response, 303, "", extra={"Location": back})
        if method == "POST" and path == "/pengaturan":
            raw = environ["wsgi.input"].read(length) if length else b""
            f = {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()}
            if not hmac.compare_digest(f.get("kunci", "").encode(), CSRF.encode()):
                return _resp(start_response, 403, "Formulir sudah kedaluwarsa. Kembali, muat ulang halaman, lalu coba lagi.")
            try:
                save_identity(f)
            except CommandError as ex:
                return _resp(start_response, 400, render_identity(str(ex), f))
            return _resp(start_response, 303, "", extra={"Location": "/pengaturan?ok=1"})
        if method == "POST" and path == "/agent":
            raw = environ["wsgi.input"].read(length) if length else b""
            return post_agent(start_response, parse_qs(raw.decode("utf-8")))
        if method == "POST" and path in ("/perintah", "/perintah/batal"):
            raw = environ["wsgi.input"].read(length) if length else b""
            return post_command(start_response, path, {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()})
        if method == "POST" and path in POST_PAGES:
            raw = environ["wsgi.input"].read(length) if length else b""
            f = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
            if not hmac.compare_digest(f.get("kunci", [""])[0].encode(), CSRF.encode()):
                return _resp(start_response, 403, "Formulir sudah kedaluwarsa. Kembali, muat ulang halaman, lalu coba lagi.")
            return POST_PAGES[path](start_response, f, environ)
        if method != "GET":
            return _resp(start_response, 404, "Tidak ditemukan")
        if path == "/nyala" or (path == "/" and (g("f") or g("q") or g("p"))):   # bentuk kedua: bookmark versi lama
            return _resp(start_response, 200, render_power(g("f"), g("q"), g("p"), g("s"), g("d")))
        if path == "/":
            return static(start_response, environ, "dashboard.html", "text/html; charset=utf-8", "private, no-cache")
        if path == "/api/peta":
            return _json(start_response, 200, map_data())
        if path == "/masalah":
            return _resp(start_response, 200, render_problems(g("q")))
        if path == "/inventaris":
            return _resp(start_response, 200, render_inventory(g("f"), g("q"), g("p")))
        if path == "/pengaturan":
            return _resp(start_response, 200, render_identity(saved=g("ok") == "1"))
        if path == "/agent":
            return _resp(start_response, 200, render_agent(g("q")))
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
        if path == "/jaringan":
            return _resp(start_response, 200, render_network(g("f"), g("q")))
        if path == "/keamanan":
            return _resp(start_response, 200, render_security(g("t"), g("q"), grp=g("g")))
        if path == "/tiket":
            return _resp(start_response, 200, render_tickets(g("s"), g("q")))
        if path == "/lainnya":
            return _resp(start_response, 200, render_more())
        if path == "/tindakan":
            return _resp(start_response, 200, render_actions(g("b"), g("p")))
        if path == "/laporan":
            return _resp(start_response, 200, render_report(g("b")))
        if path == "/peremajaan":
            return _resp(start_response, 200, render_renewal(g("f"), g("q")))
        if path == "/cpu":
            return _resp(start_response, 200, render_cpu(g("h"), g("q")))
        if path == "/cetak":
            return _resp(start_response, 200, render_prints(g("b"), g("q")))
        if path == "/cetak.csv":
            data, key = export_prints(g("b"))
            return _resp(start_response, 200, data, "text/csv; charset=utf-8", {"Content-Disposition": f"attachment; filename=logrok-cetak-{key}.csv"})
        if path == "/label":
            return _resp(start_response, 200, render_labels(g("r"), environ.get("HTTP_HOST", "")))
        if path == "/pengumuman":
            return _resp(start_response, 200, render_announce())
        if path in ("/tindakan.csv", "/peremajaan.csv"):
            data = export_actions(g("b")) if path == "/tindakan.csv" else export_renewal()
            return _resp(start_response, 200, data, "text/csv; charset=utf-8",
                         {"Content-Disposition": f"attachment; filename=logrok-{path[1:-4]}.csv"})
        if path == "/api/computers":
            return _json(start_response, 200, [{k: v for k, v in c.items() if not k.startswith("_")} for c in overview()])
    except Exception:  # catat lengkap di konsol server, pengguna hanya melihat pesan umum (tanpa isi query atau path file)
        ref = secrets.token_hex(3)
        print(f"[{ref}] {method} {path}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
        return _resp(start_response, 500, f"Terjadi kesalahan di server (kode {ref}). Kode ini tercatat di konsol server.")
    return _resp(start_response, 404, "Tidak ditemukan")


# =============================================================== akun petugas dan log aktivitas
POST_ACT = {"/perintah": "buat perintah", "/perintah/batal": "batalkan perintah", "/role": "ubah pengaturan PC", "/tindakan": "catat tindakan",
            "/tiket": "ubah tiket", "/usb": "ubah flashdisk", "/komponen/ok": "tandai komponen", "/pengumuman": "kirim pengumuman",
            "/pengaturan": "ubah identitas", "/pengaturan/fitur": "ubah fitur", "/pengaturan/jadwal": "ubah jadwal", "/pengaturan/tamu": "ubah akses tamu",
            "/pengaturan/telegram": "ubah telegram", "/agent": "atur update agent", "/akun": "ganti password sendiri"}


def clean_username(v):
    v = (v or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{3,32}", v) or v in (ADMIN_USER, GUEST_USER):
        raise CommandError("Nama pengguna 3-32 huruf kecil, angka, - atau _, dan bukan \"admin\" atau \"tamu\".")
    return v


def clean_pw(pw, pw2):
    if len(pw or "") < PW_MIN:
        raise CommandError(f"Password minimal {PW_MIN} karakter.")
    if pw != pw2:
        raise CommandError("Ulangi password tidak sama.")
    return pw


def save_user(f, now=None):
    """Aksi formulir akun: tambah, ubah (nama, peran), sandi (reset), status (aktif/nonaktif)."""
    now = now or now_utc()
    act = f.get("aksi", "")
    name = " ".join(f.get("nama", "").split())[:60]
    role = f.get("peran", "petugas")
    if role not in USER_ROLES:
        raise CommandError("Peran tidak dikenal.")
    with db() as c:
        if act == "tambah":
            un = clean_username(f.get("pengguna"))
            if not name:
                raise CommandError("Isi nama lengkap petugas.")
            pw = clean_pw(f.get("sandi"), f.get("sandi2"))
            if c.execute("SELECT 1 FROM users WHERE username=?", (un,)).fetchone():
                raise CommandError(f"Nama pengguna {un} sudah dipakai.")
            c.execute("INSERT INTO users(username, name, role, pw, active, created, updated) VALUES (?,?,?,?,1,?,?)",
                      (un, name, role, hash_pw(pw), iso(now), iso(now)))
            done, det, what = f"Akun {un} dibuat.", f"{un} ({name}, {USER_ROLES[role]})", "buat akun"
        else:
            un = (f.get("pengguna") or "").strip().lower()
            u = c.execute("SELECT * FROM users WHERE username=?", (un,)).fetchone()
            if not u:
                raise CommandError("Akun tidak ditemukan.")
            if act == "ubah":
                if not name:
                    raise CommandError("Nama tidak boleh kosong.")
                c.execute("UPDATE users SET name=?, role=?, updated=? WHERE username=?", (name, role, iso(now), un))
                done, det, what = f"Akun {un} diperbarui.", f"{un}: {name}, {USER_ROLES[role]}", "ubah akun"
            elif act == "sandi":
                c.execute("UPDATE users SET pw=?, updated=? WHERE username=?", (hash_pw(clean_pw(f.get("sandi"), f.get("sandi2"))), iso(now), un))
                done, det, what = f"Password {un} diganti. Sesi lamanya otomatis keluar.", un, "reset password akun"
            elif act == "status":
                on = 0 if u["active"] else 1
                if not on and (me() or {}).get("username") == un:
                    raise CommandError("Tidak bisa menonaktifkan akun sendiri.")
                c.execute("UPDATE users SET active=?, updated=? WHERE username=?", (on, iso(now), un))
                done, det, what = f"Akun {un} {'diaktifkan' if on else 'dinonaktifkan'}.", un, "aktifkan akun" if on else "nonaktifkan akun"
            else:
                raise CommandError("Aksi tidak dikenal.")
    log_user(what, det)
    return done


def change_own_pw(f):
    u = me()
    if not u or u["username"] == ADMIN_USER:
        raise CommandError("Password admin diatur di config.env (LOGROK_ADMIN_PASS).")
    if not check_pw(f.get("lama", ""), u["pw"]):
        raise CommandError("Password lama salah.")
    with db() as c:
        c.execute("UPDATE users SET pw=?, updated=? WHERE username=?", (hash_pw(clean_pw(f.get("sandi"), f.get("sandi2"))), iso(now_utc()), u["username"]))
    return "Password diganti. Silakan masuk lagi dengan password baru."


def render_users(error="", saved="", who="", form=None):
    form = form or {}
    with db() as c:
        users = c.execute("SELECT * FROM users ORDER BY active DESC, lower(name)").fetchall()
        q = "SELECT * FROM user_log" + (" WHERE username=?" if who else "") + " ORDER BY id DESC LIMIT 300"
        logs = c.execute(q, (who,) if who else ()).fetchall()

    def ropt(cur):
        return "".join(f'<option value="{k}"{" selected" if k == cur else ""}>{e(t)}</option>' for k, t in USER_ROLES.items())
    add = f"""<form method="post" action="/pengguna" class="set">{form_key()}<input type="hidden" name="aksi" value="tambah">
<label for="un">Nama pengguna</label><input id="un" name="pengguna" required maxlength="32" pattern="[a-z0-9_\\-]{{3,32}}" autocapitalize="none" spellcheck="false" autocomplete="off" value="{e(form.get('pengguna', ''))}" placeholder="mis. budi (huruf kecil, untuk login)">
<label for="nm">Nama lengkap</label><input id="nm" name="nama" required maxlength="60" value="{e(form.get('nama', ''))}" placeholder="tercatat sebagai petugas">
<label for="pr">Peran</label><select id="pr" name="peran">{ropt(form.get('peran', 'petugas'))}</select>
<label for="s1">Password</label><input id="s1" name="sandi" type="password" required minlength="{PW_MIN}" autocomplete="new-password">
<label for="s2">Ulangi</label><input id="s2" name="sandi2" type="password" required minlength="{PW_MIN}" autocomplete="new-password">
<span></span><div><button class="go">Buat akun</button></div></form>"""
    rows = ""
    for u in users:
        un = e(u["username"])
        edit = (f'<form method="post" action="/pengguna" class="rf">{form_key()}<input type="hidden" name="aksi" value="ubah"><input type="hidden" name="pengguna" value="{un}">'
                f'<input name="nama" value="{e(u["name"])}" maxlength="60" required aria-label="Nama {un}"><select name="peran" aria-label="Peran {un}">{ropt(u["role"])}</select><button>Simpan</button></form>')
        pw = (f'<form method="post" action="/pengguna" class="rf">{form_key()}<input type="hidden" name="aksi" value="sandi"><input type="hidden" name="pengguna" value="{un}">'
              f'<input name="sandi" type="password" minlength="{PW_MIN}" required placeholder="password baru" autocomplete="new-password" aria-label="Password baru {un}">'
              f'<input name="sandi2" type="password" minlength="{PW_MIN}" required placeholder="ulangi" autocomplete="new-password" aria-label="Ulangi password {un}"><button>Ganti</button></form>')
        st = (f'<form method="post" action="/pengguna">{form_key()}<input type="hidden" name="aksi" value="status"><input type="hidden" name="pengguna" value="{un}">'
              f'<button class="{"red" if u["active"] else "grn"}">{"Nonaktifkan" if u["active"] else "Aktifkan"}</button></form>')
        rows += (f'<tr><td><b>{un}</b><br>{tag("aktif", "ok") if u["active"] else tag("nonaktif", "s3")}</td><td>{edit}</td><td>{pw}</td><td>{st}</td>'
                 f'<td><a href="/pengguna?u={quote(u["username"])}">Lihat log</a></td></tr>')
    lrows = "".join(f'<tr><td>{fmt_local(r["ts"], "%d-%m-%Y %H:%M:%S")}</td><td>{e(r["username"])}</td><td>{e(r["act"])}</td>'
                    f'<td class="wrap">{e(r["detail"])}</td><td>{e(r["ip"])}</td></tr>' for r in logs)
    names = [("/pengguna", "Semua", not who)] + [(f"/pengguna?u={quote(x)}", x, x == who) for x in [ADMIN_USER] + [u["username"] for u in users]]
    body = f"""{panel("Tambah akun petugas", note_box(error, saved) + add, "tiap petugas login dengan akunnya sendiri", pad=True)}
<section class="panel list"><div class="in"><div class="bar"><h1>Akun petugas</h1><span class="sp muted">Admin bersama tetap bisa masuk dengan password dashboard (nama pengguna kosong atau admin).</span></div>
{grid([(t, "") for t in ("Akun", "Nama dan peran", "Reset password", "Status", "")], rows, "Belum ada akun petugas.")}</div></section>
<section class="panel list"><div class="in"><div class="bar"><h1>Log aktivitas</h1></div><div class="bar">{seg(names)}</div>
{grid([(t, "") for t in ("Waktu", "Pengguna", "Aktivitas", "Rincian", "IP")], lrows, "Belum ada aktivitas.")}
<div class="bar foot"><span>{len(logs)} aktivitas terbaru</span><span class="sp">Masuk, keluar, gagal masuk, dan setiap formulir yang disimpan tercatat di sini. Password tidak pernah dicatat.</span></div></div></section>"""
    return page("Akun petugas", body, "/lainnya")


def render_account(error="", saved=""):
    u = me() or ADMIN
    if u["username"] == ADMIN_USER:
        inner = '<p class="why">Anda masuk sebagai admin bersama. Password admin diatur di config.env (LOGROK_ADMIN_PASS).</p>'
    else:
        inner = f"""<form method="post" action="/akun" class="set">{form_key()}
<label for="l0">Password lama</label><input id="l0" name="lama" type="password" required autocomplete="current-password">
<label for="l1">Password baru</label><input id="l1" name="sandi" type="password" required minlength="{PW_MIN}" autocomplete="new-password">
<label for="l2">Ulangi</label><input id="l2" name="sandi2" type="password" required minlength="{PW_MIN}" autocomplete="new-password">
<span></span><div><button class="go">Ganti password</button></div></form>"""
    who = f'<p class="why">Masuk sebagai <b>{e(u["name"])}</b> ({e(u["username"])}, {e(USER_ROLES.get(u["role"], u["role"]))}).</p>'
    return page("Akun saya", panel("Akun saya", note_box(error, saved) + who + inner, pad=True), "/lainnya")


def _form(environ, length):
    raw = environ["wsgi.input"].read(length) if length else b""
    return {k: v[0] for k, v in parse_qs(raw.decode("utf-8"), keep_blank_values=True).items()}


def users_page(start_response, environ, method, path, length, g):
    """/akun: ganti password sendiri. /pengguna: kelola akun dan log aktivitas (khusus admin)."""
    expired = "Formulir sudah kedaluwarsa. Kembali, muat ulang halaman, lalu coba lagi."
    if path == "/akun":
        if method == "POST":
            f = _form(environ, length)
            if not hmac.compare_digest(f.get("kunci", "").encode(), CSRF.encode()):
                return _resp(start_response, 403, expired)
            try:
                change_own_pw(f)
            except CommandError as ex:
                return _resp(start_response, 400, render_account(str(ex)))
            return _resp(start_response, 303, "", extra={"Location": "/login", "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})
        return _resp(start_response, 200, render_account())
    if not ADMIN_PASS:
        return _resp(start_response, 200, page("Akun petugas", panel("Akun petugas", '<p class="why">Akun petugas hanya berlaku bila password dashboard (LOGROK_ADMIN_PASS) sudah diisi di config.env.</p>', pad=True), "/lainnya"))
    if not is_admin():
        return _resp(start_response, 403, page("Akun petugas", panel("Akun petugas", '<p class="why">Halaman ini hanya untuk admin.</p>', pad=True), "/lainnya"))
    if method == "POST":
        f = _form(environ, length)
        if not hmac.compare_digest(f.get("kunci", "").encode(), CSRF.encode()):
            return _resp(start_response, 403, expired)
        try:
            done = save_user(f)
        except CommandError as ex:
            return _resp(start_response, 400, render_users(str(ex), form=f if f.get("aksi") == "tambah" else None))
        return _resp(start_response, 200, render_users(saved=done))
    return _resp(start_response, 200, render_users(who=g("u").lower()[:32]))


def _back(start_response, url):
    return _resp(start_response, 303, "", extra={"Location": url})


def _first(f):
    return {k: v[0] for k, v in f.items()}


def post_action(start_response, f, env):
    try:
        save_action(_first(f))
    except CommandError as ex:
        return _resp(start_response, 400, render_actions("", "", str(ex), _first(f)))
    return _back(start_response, "/tindakan")


def post_ticket(start_response, f, env):
    try:
        save_ticket(_first(f))
    except CommandError as ex:
        return _resp(start_response, 400, e(ex))
    return _back(start_response, env.get("HTTP_REFERER") or "/tiket")


def post_usb(start_response, f, env):
    g = _first(f)
    with db() as c:
        c.execute("UPDATE usb_devices SET known=?, label=? WHERE serial=?",
                  (1 if g.get("known") == "1" else 0, " ".join(g.get("label", "").split())[:60], g.get("serial", "")))
    return _back(start_response, "/keamanan?t=usb")


def post_parts_ok(start_response, f, env):
    mac = _first(f).get("mac", "")
    with db() as c:
        if extra_of(c.execute("SELECT extra FROM computers WHERE mac=?", (mac,)).fetchone() or {"extra": None}).get("komp"):
            set_extra(c, mac, lambda x: x.pop("komp", None))
            add_event(c, mac, now_utc(), "komponen", "ditandai sudah dicek petugas")
    return _back(start_response, env.get("HTTP_REFERER") or "/keamanan?t=komponen")


def post_announce(start_response, f, env):
    form = {**_first(f), "ruang": f.get("ruang", [])}
    try:
        done = send_announce(f)
    except CommandError as ex:
        return _resp(start_response, 400, render_announce(str(ex), form))
    return _resp(start_response, 200, render_announce(result=done))


def post_feature(which):
    def run(start_response, f, env):
        try:
            done = save_feature_settings(which, f)
        except CommandError as ex:
            return _resp(start_response, 400, render_identity(str(ex), which=which))
        return _resp(start_response, 200, render_identity(which=which, info=done))
    return run


POST_PAGES = {"/tindakan": post_action, "/tiket": post_ticket, "/usb": post_usb, "/komponen/ok": post_parts_ok,
              "/pengumuman": post_announce, "/pengaturan/fitur": post_feature("fitur"), "/pengaturan/jadwal": post_feature("jadwal"),
              "/pengaturan/tamu": post_feature("tamu"), **({"/pengaturan/telegram": post_feature("telegram")} if TELEGRAM else {})}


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
            mins, kind = f.get("menit", ""), f.get("k", "")
            args = {k: f.get(k, "") for k in ("nama", "mode", "ip", "prefix", "gateway", "dns1", "dns2")}
            args.update(winsock=f.get("winsock") == "1", recycle=f.get("recycle") == "1")
            create_command(mac, kind, f.get("petugas"), f.get("pesan"), int(mins) if mins.isdecimal() else 0,
                           f.get("diingatkan") == "1" or f.get("yakin") == "1", args=args)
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
        usb, year = g("usb"), g("tahun")
        if usb in USB_PC and usb != extra_of(comp).get("usb", "ikut"):
            set_extra(c, mac, lambda x: x.update(usb=usb))
            add_event(c, mac, now_utc(), "ubah-usb", USB_PC[usb])
        if year is not None:
            y = year.strip()
            if y == "" or (y.isdecimal() and 1995 <= int(y) <= now_utc().year):
                set_extra(c, mac, lambda x: x.update(tahun=int(y) if y else None))
        exp = comp["ip"] if g("expected_ip_now") else g("expected_ip")
        if exp is not None and exp.strip() != (comp["expected_ip"] or ""):
            exp = exp.strip()[:64]
            c.execute("UPDATE computers SET expected_ip=? WHERE mac=?", (exp, mac))
            add_event(c, mac, now_utc(), "kunci-ip", f"dikunci ke {exp}" if exp else "kunci IP dilepas")
