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
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote

APP = "LOG-ROK"
APP_LONG = "LOG Rekam Operasional Komputer"
VERSION = "1.0"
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
CREATE INDEX IF NOT EXISTS ix_ip_mac ON ip_history(mac, ts)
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
    for t in ("sessions", "events", "ip_history"):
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
    return {"ok": True, "mac": mac, "need_inventory": need_inv}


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
CSS = """
*{box-sizing:border-box}body{font-family:system-ui,"Segoe UI",Arial,sans-serif;margin:0;background:#f3f5f8;color:#1d2733}
a{color:#1d4f91}
header{background:#1d3557;color:#fff;padding:10px 24px;display:flex;align-items:center;gap:20px;flex-wrap:wrap}
header .brand{display:flex;flex-direction:column;margin-right:10px;line-height:1.15}
header .brand b{font-size:20px;letter-spacing:.04em}header .brand span{font-size:11px;color:#a9c1df}
header a{color:#d6e4f5;text-decoration:none;font-size:14px}
header a.act{color:#fff;font-weight:700;border-bottom:2px solid #f1c40f}
header form{margin-left:auto}header input{width:260px}
main{padding:18px 24px;max-width:1500px;margin:auto}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin-bottom:16px}
.card{background:#fff;border-radius:8px;padding:13px 15px;box-shadow:0 1px 2px #0001;text-decoration:none;color:inherit;display:block}
.card .n{font-size:26px;font-weight:700}.card .l{font-size:13px;color:#5a6b7d}
.card.warn .n{color:#c0392b}.card.info .n{color:#b9770e}.card.good .n{color:#1e8449}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 2px #0001;font-size:14px}
th,td{padding:7px 10px;border-bottom:1px solid #e8ecf0;text-align:left;vertical-align:top}
th{background:#eef2f6;font-size:12px;text-transform:uppercase;color:#4a5a6b;letter-spacing:.03em}
tr:hover td{background:#fafcfe}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
.on{background:#27ae60}.off{background:#b3bcc6}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;font-weight:600;margin:1px 2px 1px 0}
.b-matikan,.s1{background:#fdecea;color:#c0392b}.b-konfirmasi,.s2{background:#fef5e7;color:#b9770e}
.b-ok-pelayanan,.ok{background:#e9f7ef;color:#1e8449}.b-pernah-24j{background:#f4ecf7;color:#7d3c98}.s3{background:#eef2f6;color:#4a5a6b}
.mono{font-family:Consolas,monospace;font-size:13px}
select,input,button{font:inherit;font-size:13px;padding:4px 6px;border:1px solid #c5ced8;border-radius:5px;background:#fff;color:#1d2733}
button{background:#1d3557;color:#fff;border:0;padding:5px 11px;cursor:pointer}
h2{font-size:17px;margin:20px 0 10px}h3{font-size:15px;margin:18px 0 8px}.muted{color:#6b7b8c;font-size:12.5px}
.filters{margin:0 0 10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.filters a{padding:4px 11px;border-radius:14px;background:#fff;border:1px solid #c5ced8;color:#1d2733;text-decoration:none;font-size:13px}
.filters a.act{background:#1d3557;color:#fff;border-color:#1d3557}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:16px}
.kv td:first-child{color:#5a6b7d;width:38%}
.box{background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 2px #0001}
footer{text-align:center;color:#8a99a8;font-size:12px;padding:18px}
"""

FLAG_TEXT = {
    "matikan": "Nyala ≥24 jam – harus dimatikan",
    "konfirmasi": "Nyala ≥24 jam – pelayanan?",
    "ok-pelayanan": "PC pelayanan",
    "pernah-24j": "Pernah nyala ≥24 jam",
}
ROLE_TEXT = {"belum": "Belum ditentukan", "pelayanan": "Pelayanan (boleh 24 jam)", "biasa": "PC biasa"}
SEV_TEXT = {1: "Tinggi", 2: "Sedang", 3: "Rendah"}


def e(x):
    return html.escape(str(x if x is not None else ""))


def page(title, body, active="", q=""):
    nav = [("/", "Nyala / Mati"), ("/masalah", "PC Bermasalah"), ("/inventaris", "Inventaris"), ("/log", "Log Kejadian")]
    links = "".join(f'<a href="{u}" class="{"act" if u == active else ""}">{t}</a>' for u, t in nav)
    target = active if active in ("/", "/inventaris", "/masalah") else "/"
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} · {APP}</title>
<meta http-equiv="refresh" content="120"><style>{CSS}</style></head><body>
<header><div class="brand"><b>🪨 {APP}</b><span>{APP_LONG}</span></div>{links}
<form action="{target}"><input name="q" value="{e(q)}" placeholder="Cari nama / IP / MAC / serial / user..."></form></header>
<main>{body}</main><footer>{APP} v{VERSION} · {APP_LONG}</footer></body></html>"""


def pc_link(c):
    return f'<a href="/pc/{e(c["mac"])}"><b>{e(c["hostname"] or c["mac"])}</b></a>'


def role_form(c, compact=True):
    opts = "".join(f'<option value="{k}"{" selected" if c["role"] == k else ""}>{v}</option>' for k, v in ROLE_TEXT.items())
    return f"""<form method="post" action="/role" style="display:flex;gap:4px;flex-wrap:wrap">
<input type="hidden" name="mac" value="{e(c['mac'])}"><select name="role">{opts}</select>
<input name="note" placeholder="catatan, mis. Loket 1" value="{e(c['note'])}" size="13"><button>Simpan</button></form>"""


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
    links = "".join(f'<a href="{base}&p={i}" class="{"act" if i == pg else ""}">{i}</a>' for i in range(1, pages + 1))
    return part, f'<div class="filters"><span class="muted">Halaman ({len(items)} PC):</span>{links}</div>'


def render_dashboard(flt, q, pg=1):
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
    shown, pager = paginate(shown, pg, f"/?f={flt}&q={quote(q)}")
    rows = []
    for c in shown:
        status = '<span class="dot on"></span>Nyala' if c["online"] else '<span class="dot off"></span>Mati'
        since = (f'{fmt_local(c["on_since"])}<br><span class="muted">sudah {fmt_dur(c["on_dur"])}</span>' if c["online"]
                 else f'<span class="muted">terakhir {fmt_local(c["last_seen"])}</span>')
        badges = f'<span class="badge b-{c["flag"]}">{FLAG_TEXT[c["flag"]]}</span>' if c["flag"] else ""
        hi = sum(p[0] == 1 for p in c["problems"])
        if c["problems"]:
            badges += (f'<a href="/pc/{e(c["mac"])}" class="badge {"s1" if hi else "s2"}" style="text-decoration:none">'
                       f'⚠ {len(c["problems"])} masalah</a>')
        ipwarn = ' <span class="badge s1">IP beda dari kunci</span>' if c["expected_ip"] and c["ip"] != c["expected_ip"] else ""
        rows.append(f"""<tr><td>{status}</td>
<td>{pc_link(c)}<br><span class="muted">{e(c['note'])}</span></td>
<td class="mono">{e(c['mac'])}<br>{e(c['ip'])}{ipwarn}</td>
<td>{since}</td>
<td>{c['hours']:.1f} jam<br><span class="muted">≈ {c['kwh']:.1f} kWh</span></td>
<td>{fmt_dur(c['longest'])}</td><td>{badges}</td><td>{role_form(c)}</td></tr>""")
    fl = "".join(f'<a href="/?f={k}&q={quote(q)}" class="{"act" if k == flt else ""}">{t}</a>' for k, (t, _) in filters.items())
    body = f"""
<div class="cards">
<a class="card" href="/?f=semua"><div class="n">{len(comps)}</div><div class="l">PC terdaftar</div></a>
<a class="card good" href="/?f=nyala"><div class="n">{n_on}</div><div class="l">Sedang nyala</div></a>
<a class="card warn" href="/?f=tindakan"><div class="n">{n_mat}</div><div class="l">PC biasa nyala ≥24 jam → matikan</div></a>
<a class="card info" href="/?f=tindakan"><div class="n">{n_konf}</div><div class="l">Nyala ≥24 jam, konfirmasi: pelayanan?</div></a>
<a class="card" href="/?f=pelayanan"><div class="n">{n_pel}</div><div class="l">PC pelayanan</div></a>
<a class="card warn" href="/masalah"><div class="n">{n_prob}</div><div class="l">PC dengan masalah tingkat tinggi</div></a>
<div class="card"><div class="n">{waste:.0f} kWh</div><div class="l">7 hari, PC non-pelayanan yang pernah nyala ≥24 jam ≈ Rp {rupiah(waste * TARIF)}</div></div>
</div>
<div class="filters">{fl}<span class="muted">Mati = {OFFLINE_MIN} menit tanpa kabar · asumsi {WATT:.0f} W/PC · refresh otomatis 2 menit</span></div>
<table><tr><th>Status</th><th>Nama PC</th><th>MAC / IP</th><th>Nyala sejak</th><th>Nyala 7 hari</th><th>Terlama</th><th>Tanda</th><th>Jenis PC</th></tr>
{''.join(rows) or '<tr><td colspan=8 class="muted">Tidak ada data. Pasang agent di PC klien.</td></tr>'}</table>{pager}"""
    return page("Nyala / Mati", body, "/", q)


def render_problems(q):
    comps = [c for c in overview() if match(c, q)]
    items = [(p[0], c, p[1]) for c in comps for p in c["problems"]]
    items.sort(key=lambda x: (x[0], (x[1]["hostname"] or "").lower()))
    counts = {s: sum(1 for i in items if i[0] == s) for s in (1, 2, 3)}
    more = f'<p class="muted">Menampilkan 1000 dari {len(items)} masalah. Pakai kotak cari untuk menyaring.</p>' if len(items) > 1000 else ""
    items = items[:1000]
    rows = "".join(f"""<tr><td><span class="badge s{s}">{SEV_TEXT[s]}</span></td><td>{pc_link(c)}<br><span class="muted">{e(c['note'])}</span></td>
<td>{e(t)}</td><td class="mono">{e(c['ip'])}</td><td>{e(c['username'])}</td>
<td>{'<span class="dot on"></span>Nyala' if c['online'] else '<span class="dot off"></span>Mati'}<br><span class="muted">{fmt_local(c['last_seen'])}</span></td></tr>"""
                   for s, c, t in items)
    body = f"""<div class="cards">
<div class="card warn"><div class="n">{counts[1]}</div><div class="l">Masalah tinggi</div></div>
<div class="card info"><div class="n">{counts[2]}</div><div class="l">Masalah sedang</div></div>
<div class="card"><div class="n">{counts[3]}</div><div class="l">Masalah rendah</div></div>
<div class="card good"><div class="n">{sum(1 for c in comps if not c['problems'])}</div><div class="l">PC tanpa masalah</div></div></div>
<p class="muted">Aturan: disk C: sisa &lt;{DISK_MIN_PCT}%, disk SMART tidak sehat, antivirus tidak ada/mati/belum update, Windows Update &gt;{UPDATE_MAX_DAYS} hari,
Windows/Office belum aktif, blue screen, IP tidak sesuai kunci, RAM ≥90%, perlu restart, mati mendadak ≥3x/minggu.</p>
<table><tr><th>Tingkat</th><th>PC</th><th>Masalah</th><th>IP</th><th>User</th><th>Status</th></tr>
{rows or '<tr><td colspan=6 class="muted">Tidak ada masalah 🎉</td></tr>'}</table>{more}"""
    return page("PC Bermasalah", body, "/masalah", q)


def num(v, fmt="{:.0f}"):
    try:
        return fmt.format(float(v))
    except (TypeError, ValueError):
        return "-"


def disk_text(inv):
    return "<br>".join(f"{e(d.get('type') or '?')} {num(d.get('size_gb'))} GB" for d in inv.get("disks") or []) or "-"


def av_text(inv):
    out = []
    for a in inv.get("antivirus") or []:
        cls = "ok" if a.get("enabled") and a.get("uptodate") else ("s2" if a.get("enabled") else "s1")
        st = "aktif" if a.get("enabled") else "mati"
        if a.get("enabled") and not a.get("uptodate"):
            st = "belum update"
        out.append(f'<span class="badge {cls}">{e(a.get("name"))}: {st}</span>')
    return "".join(out) or ('<span class="badge s1">tidak ada</span>' if inv else "-")


def yesno(v, yes="aktif", no="belum aktif"):
    if v is True:
        return f'<span class="badge ok">{yes}</span>'
    if v is False:
        return f'<span class="badge s1">{no}</span>'
    return '<span class="muted">?</span>'


def render_inventory(flt, q, pg=1):
    comps = [c for c in overview() if match(c, q)]
    if flt == "upgrade":
        comps = [c for c in comps if upgrade_hint(c["_inv"])]
    elif flt == "belum":
        comps = [c for c in comps if not c["_inv"]]
    total = len(comps)
    comps, pager = paginate(comps, pg, f"/inventaris?f={flt}&q={quote(q)}")
    rows = []
    for c in comps:
        inv = c["_inv"]
        lu = parse(inv.get("last_update"))
        office = "<br>".join(f"{e(o.get('name'))} {yesno(o.get('activated'))}" for o in inv.get("office") or []) or "-"
        rows.append(f"""<tr><td>{pc_link(c)}<br><span class="muted">{e(c['username'])}</span></td>
<td>{e(inv.get('manufacturer'))}<br><span class="muted">{e(inv.get('model'))}</span></td>
<td class="mono">{e(inv.get('serial'))}</td>
<td>{e(inv.get('cpu'))}</td>
<td>{num(inv.get('ram_gb'))} GB</td><td>{disk_text(inv)}</td>
<td>{e(inv.get('os_name'))} {e(inv.get('os_version'))}<br>{yesno(inv.get('win_activated'))}</td>
<td>{office}</td><td>{av_text(inv)}</td>
<td>{fmt_local(lu, '%d-%m-%Y') if lu else '-'}</td>
<td>{''.join(f'<span class="badge s2">{t}</span>' for t in upgrade_hint(inv))}</td></tr>""")
    fl = "".join(f'<a href="/inventaris?f={k}&q={quote(q)}" class="{"act" if k == (flt or "semua") else ""}">{t}</a>'
                 for k, t in (("semua", "Semua"), ("upgrade", "Kandidat upgrade (RAM <8 GB / HDD)"), ("belum", "Belum ada data")))
    body = f"""<div class="filters">{fl}<a href="/inventaris.csv">⬇ Export Excel (CSV)</a>
<span class="muted">Data inventaris dikirim agent saat PC nyala dan tiap 24 jam.</span></div>
<table><tr><th>PC / User</th><th>Merek / Model</th><th>Serial</th><th>CPU</th><th>RAM</th><th>Disk</th><th>Windows</th><th>Office</th>
<th>Antivirus</th><th>Update terakhir</th><th>Upgrade</th></tr>{''.join(rows) or '<tr><td colspan=11 class="muted">Tidak ada data</td></tr>'}</table>{pager}
<p class="muted">{total} PC</p>"""
    return page("Inventaris", body, "/inventaris", q)


def kv(rows):
    return '<table class="kv">' + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows) + "</table>"


def render_pc(mac):
    c = next((x for x in overview() if x["mac"] == mac), None)
    if not c:
        return None
    with db() as d:
        sess = d.execute("SELECT * FROM sessions WHERE mac=? ORDER BY id DESC LIMIT 100", (mac,)).fetchall()
        ips = d.execute("SELECT * FROM ip_history WHERE mac=? ORDER BY id DESC LIMIT 50", (mac,)).fetchall()
        evs = d.execute("SELECT * FROM events WHERE mac=? ORDER BY ts DESC, id DESC LIMIT 60", (mac,)).fetchall()
    now = now_utc()
    h, inv = c["_health"], c["_inv"]
    net = h.get("net") or {}
    reason = {"shutdown": "Shutdown normal", "timeout": "Hilang kabar (mati paksa/listrik/sleep)", "restart": "Restart", None: "—"}
    srows = []
    for s in sess:
        st, en = parse(s["start"]), parse(s["end_ts"])
        dur = (en or now) - st
        style = ' style="color:#c0392b;font-weight:700"' if dur >= timedelta(hours=LONG_HOURS) else ""
        srows.append(f"<tr><td>{fmt_local(st)}</td><td>{fmt_local(en) if en else '<b>masih nyala</b>'}</td>"
                     f"<td{style}>{fmt_dur(dur)}</td><td>{reason.get(s['end_reason'], s['end_reason'])}</td></tr>")
    probs = ("".join(f'<div style="margin:3px 0"><span class="badge s{s}">{SEV_TEXT[s]}</span> {e(t)}</div>' for s, t in c["problems"])
             or '<span class="badge ok">Tidak ada masalah</span>')
    opts = "".join(f'<option value="{k}"{" selected" if c["role"] == k else ""}>{v}</option>' for k, v in ROLE_TEXT.items())

    def disk_c():
        try:
            a, b = float(h.get("c_free_gb")), float(h.get("c_total_gb"))
            return f"sisa {a:.1f} dari {b:.0f} GB ({a / b * 100:.0f}% kosong)"
        except (TypeError, ValueError, ZeroDivisionError):
            return "-"

    status = (f'<span class="dot on"></span>Nyala sejak {fmt_local(c["on_since"])} ({fmt_dur(c["on_dur"])})' if c["online"]
              else f'<span class="dot off"></span>Mati, terakhir terlihat {fmt_local(c["last_seen"])}')
    disks = "<br>".join(f"{e(dd.get('model'))} · {e(dd.get('type'))} {num(dd.get('size_gb'))} GB · {e(dd.get('health'))}"
                        for dd in inv.get("disks") or []) or "-"
    printers = "<br>".join(f"{e(p.get('name'))}{' <b>(default)</b>' if p.get('default') else ''}{' · jaringan' if p.get('network') else ''}"
                           for p in inv.get("printers") or []) or "-"
    monitors = "<br>".join(f"{e(m.get('maker'))} {e(m.get('name'))} · SN {e(m.get('serial'))}" for m in inv.get("monitors") or []) or "-"
    office = "<br>".join(f"{e(o.get('name'))} {e(o.get('version'))} {yesno(o.get('activated'))}" for o in inv.get("office") or []) or "-"
    if c["expected_ip"]:
        ipflag = (f" <span class='badge s1'>seharusnya {e(c['expected_ip'])}</span>" if c["ip"] != c["expected_ip"]
                  else " <span class='badge ok'>sesuai kunci</span>")
    else:
        ipflag = ""
    other_macs = ", ".join(m for m in net.get("all_macs") or [] if m != c["mac"]) or "-"
    body = f"""<h2>{e(c['hostname'])} <span class="muted mono">{e(c['mac'])}</span></h2>
<p>{status} · {ROLE_TEXT.get(c['role'])} {('· ' + e(c['note'])) if c['note'] else ''}</p>
<div class="grid">
<div class="box"><h3 style="margin-top:0">Masalah</h3>{probs}
<h3>Pengaturan PC ini</h3>
<form method="post" action="/role" style="display:grid;grid-template-columns:110px 1fr;gap:6px;align-items:center">
<input type="hidden" name="mac" value="{e(c['mac'])}">
<label>Jenis PC</label><select name="role">{opts}</select>
<label>Catatan</label><input name="note" value="{e(c['note'])}" placeholder="mis. Loket 1, Ruang Arsip">
<label>Kunci IP</label><input name="expected_ip" value="{e(c['expected_ip'])}" placeholder="kosongkan = tidak dikunci">
<span></span><div><button>Simpan</button>
<button name="expected_ip_now" value="1" style="background:#5a6b7d">Kunci ke IP sekarang ({e(c['ip'])})</button></div>
</form></div>
<div class="box"><h3 style="margin-top:0">Kondisi terakhir</h3>{kv([
        ("Dilaporkan", fmt_local(h.get('at'))),
        ("CPU", f"{num(h.get('cpu_pct'))}%"),
        ("RAM terpakai", f"{num(h.get('ram_pct'))}% dari {num(h.get('ram_total_gb'), '{:.1f}')} GB"),
        ("Disk C:", disk_c()),
        ("User login", e(c['username'])),
        ("Boot terakhir", fmt_local(c['last_boot'])),
        ("Blue screen 7 hari", e(inv.get('bsod_7d', '-'))),
        ("Mati mendadak 7 hari", e(inv.get('unexpected_shutdown_7d', '-'))),
        ("Versi agent", e(c['agent_version'])),
    ])}</div>
<div class="box"><h3 style="margin-top:0">Jaringan</h3>{kv([
        ("IP", f"<span class=mono>{e(c['ip'])}</span>{ipflag}"),
        ("Subnet", e(net.get('subnet'))), ("Gateway", e(net.get('gateway'))),
        ("DNS", e(", ".join(net.get('dns') or []))), ("Koneksi", f"{e(net.get('type'))} · {e(net.get('adapter'))}"),
        ("DHCP", "ya" if net.get('dhcp') else ("tidak (IP statis)" if 'dhcp' in net else "-")),
        ("MAC lain di PC ini", f"<span class=mono>{e(other_macs)}</span>"),
    ])}
<h3>Riwayat IP</h3><table><tr><th>Waktu</th><th>Dari</th><th>Ke</th></tr>
{''.join(f"<tr><td>{fmt_local(r['ts'])}</td><td class=mono>{e(r['old_ip'] or '(pertama)')}</td><td class=mono>{e(r['new_ip'])}</td></tr>" for r in ips)}</table></div>
<div class="box"><h3 style="margin-top:0">Inventaris <span class="muted">(diperbarui {fmt_local(c['inventory_at'])})</span></h3>{kv([
        ("Merek / Model", f"{e(inv.get('manufacturer'))} {e(inv.get('model'))}"),
        ("Serial number", f"<span class=mono>{e(inv.get('serial'))}</span>"), ("BIOS", e(inv.get('bios'))),
        ("CPU", e(inv.get('cpu'))), ("RAM", f"{num(inv.get('ram_gb'))} GB"), ("Disk", disks),
        ("Windows", f"{e(inv.get('os_name'))} {e(inv.get('os_version'))} (build {e(inv.get('os_build'))}) {yesno(inv.get('win_activated'))}"),
        ("Windows diinstal", fmt_local(inv.get('os_install_date'), '%d-%m-%Y')),
        ("Office", office), ("Antivirus", av_text(inv)),
        ("Windows Update terakhir", fmt_local(inv.get('last_update'), '%d-%m-%Y')
         + (" <span class='badge s3'>perlu restart</span>" if inv.get('reboot_pending') else "")),
        ("Domain / Workgroup", e(inv.get('domain'))),
        ("Printer", printers), ("Monitor", monitors),
    ])}</div>
</div>
<div class="grid">
<div><h3>Riwayat nyala / mati</h3><table><tr><th>Nyala</th><th>Mati</th><th>Durasi</th><th>Cara mati</th></tr>{''.join(srows)}</table></div>
<div><h3>Kejadian</h3><table><tr><th>Waktu</th><th>Kejadian</th><th>Keterangan</th></tr>
{''.join(f"<tr><td>{fmt_local(v['ts'])}</td><td><b>{e(v['type'])}</b></td><td class=muted>{e(v['detail'])}</td></tr>" for v in evs)}</table></div>
</div>"""
    return page(c["hostname"] or mac, body)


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
    fl = f'<a href="/log" class="{"" if typ else "act"}">Semua</a>' + "".join(
        f'<a href="/log?t={quote(t)}" class="{"act" if t == typ else ""}">{e(t)}</a>' for t in types)
    rows = "".join(f"<tr><td>{fmt_local(v['ts'])}</td><td><a href='/pc/{e(v['mac'])}'>{e(v['hostname'])}</a></td>"
                   f"<td class=mono>{e(v['mac'])}</td><td><b>{e(v['type'])}</b></td><td class=muted>{e(v['detail'])}</td></tr>" for v in evs)
    return page("Log", f"""<div class="filters">{fl}<a href="/export.csv">⬇ Export riwayat nyala/mati (CSV)</a></div>
<table><tr><th>Waktu</th><th>PC</th><th>MAC</th><th>Kejadian</th><th>Keterangan</th></tr>{rows}</table>""", "/log")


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
STATUS = {200: "200 OK", 303: "303 See Other", 400: "400 Bad Request", 401: "401 Unauthorized",
          404: "404 Not Found", 413: "413 Payload Too Large", 500: "500 Internal Server Error"}


def _resp(start_response, code, body, ctype="text/html; charset=utf-8", extra=None):
    data = body.encode("utf-8") if isinstance(body, str) else body
    headers = [("Content-Type", ctype), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
               ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff")]
    headers += list((extra or {}).items())
    start_response(STATUS.get(code, f"{code} X"), headers)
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
    if path == "/api/report" and method == "POST":
        raw = environ["wsgi.input"].read(length) if length else b""
        tok = environ.get("HTTP_X_TOKEN", "")
        if not hmac.compare_digest(tok.encode(), TOKEN.encode()):
            return _json(start_response, 401, {"ok": False, "error": "token salah"})
        try:
            return _json(start_response, 200, handle_report(json.loads(raw.decode("utf-8-sig"))))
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
        if method != "GET":
            return _resp(start_response, 404, "Tidak ditemukan")
        if path == "/":
            return _resp(start_response, 200, render_dashboard(g("f"), g("q"), g("p")))
        if path == "/masalah":
            return _resp(start_response, 200, render_problems(g("q")))
        if path == "/inventaris":
            return _resp(start_response, 200, render_inventory(g("f"), g("q"), g("p")))
        if path == "/log":
            return _resp(start_response, 200, render_log(g("t")))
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
