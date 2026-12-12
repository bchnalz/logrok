"""Uji logika inti LOG-ROK:  python -m unittest discover tests"""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

TMP = tempfile.mkdtemp()
os.environ["LOGROK_DB"] = os.path.join(TMP, "test.db")
os.environ["LOGROK_TOKEN"] = "rahasia"
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logrok import app as L  # noqa: E402

T0 = datetime(2026, 12, 1, 0, 30, tzinfo=timezone.utc)   # 07:30 WIB


def rep(mac="AA:BB:CC:00:00:01", event="heartbeat", t=T0, boot=None, **kw):
    body = {"event": event, "mac": mac, "hostname": kw.pop("hostname", "PC-01"), "ip": kw.pop("ip", "10.0.0.5"),
            "boot_time": L.iso(boot) if boot else None}
    body.update(kw)
    return L.handle_report(body, now=t)


def sessions(mac="AA-BB-CC-00-00-01"):
    with L.db() as c:
        return c.execute("SELECT * FROM sessions WHERE mac=? ORDER BY id", (mac,)).fetchall()


def wsgi(method, path, body=b"", headers=None):
    env = {"REQUEST_METHOD": method, "PATH_INFO": path.split("?")[0], "QUERY_STRING": path.partition("?")[2],
           "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    env.update(headers or {})
    out = {}

    def sr(status, h):
        out["status"] = int(status.split()[0])
        out["headers"] = dict(h)
    data = b"".join(L.app(env, sr))
    return out["status"], data.decode("utf-8")


class T(unittest.TestCase):
    def setUp(self):
        L._ready = False
        if os.path.exists(L.DB_PATH):
            os.remove(L.DB_PATH)
        L.init_db()

    def test_parse_dotted_time(self):
        # agent 1.7 di Windows berpemisah jam titik mengirim 17.00.00, bukan 17:00:00
        want = datetime(2026, 12, 11, 17, 0, tzinfo=timezone.utc)
        self.assertEqual(L.parse("2026-12-11T17.00.00Z"), want)
        self.assertEqual(L.parse("2026-12-11T17:00:00Z"), want)
        self.assertEqual(L.parse("2026-12-11T17:00:00.1234567Z"), want.replace(microsecond=123456))

    def test_on_off_shutdown(self):
        boot = T0 - timedelta(minutes=2)
        rep(event="startup", boot=boot)
        for i in range(1, 10):
            rep(t=T0 + timedelta(minutes=5 * i), boot=boot)
        rep(event="shutdown", t=T0 + timedelta(minutes=50))
        s = sessions()
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0]["start"], L.iso(boot))
        self.assertEqual(s[0]["end_reason"], "shutdown")

    def test_timeout_and_new_session(self):
        boot = T0
        rep(event="startup", boot=boot)
        rep(t=T0 + timedelta(minutes=5), boot=boot)
        # listrik padam, nyala lagi besok
        boot2 = T0 + timedelta(days=1)
        rep(event="startup", t=boot2 + timedelta(minutes=1), boot=boot2)
        s = sessions()
        self.assertEqual(len(s), 2)
        self.assertEqual(s[0]["end_reason"], "timeout")
        self.assertEqual(s[0]["end_ts"], L.iso(T0 + timedelta(minutes=5)))

    def outage(self, down, up, gone=T0 + timedelta(minutes=5)):
        """PC lapor sampai menit ke-5, server mati pada menit down dan hidup lagi pada menit up."""
        L._watch = True
        self.addCleanup(setattr, L, "_watch", False)
        rep(event="startup", boot=T0)
        rep(t=gone, boot=T0)
        for m in (down, up):
            with L.db() as c:
                L.close_stale(c, T0 + timedelta(minutes=m))

    def run_server(self, start, end):
        """Server hidup dan mencatat tiap menit."""
        for m in range(start, end + 1):
            with L.db() as c:
                L.close_stale(c, T0 + timedelta(minutes=m))

    def test_server_outage_keeps_session(self):
        self.outage(6, 46)
        self.run_server(47, 51)
        rep(t=T0 + timedelta(minutes=51), boot=T0)
        s = sessions()
        self.assertEqual([(x["start"], x["end_ts"]) for x in s], [(L.iso(T0), None)])
        with L.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM events WHERE type='mati'").fetchone()["n"], 0)
        self.run_server(52, 64)   # batas normal berlaku lagi sesudahnya
        self.assertEqual(sessions()[0]["end_reason"], "timeout")

    def test_server_outage_pc_really_off(self):
        self.outage(6, 46)
        self.run_server(47, 57)
        self.assertIsNone(sessions()[0]["end_ts"])
        self.run_server(58, 59)
        self.assertEqual(sessions()[0]["end_ts"], L.iso(T0 + timedelta(minutes=5)))

    def test_server_outage_pc_rebooted(self):
        self.outage(6, 46)
        rep(t=T0 + timedelta(minutes=50), boot=T0 + timedelta(minutes=30))
        s = sessions()
        self.assertEqual([x["end_reason"] for x in s], ["restart", None])
        self.assertEqual(s[1]["start"], L.iso(T0 + timedelta(minutes=30)))

    def test_server_outage_too_long(self):
        self.outage(6, 70)
        self.assertEqual(sessions()[0]["end_reason"], "timeout")

    def test_server_outage_twice(self):
        self.outage(6, 26)
        self.run_server(27, 28)
        self.run_server(45, 50)
        rep(t=T0 + timedelta(minutes=50), boot=T0)
        self.assertEqual(len(sessions()), 1)

    def log(self, at, *segs, boot=T0, event="heartbeat"):
        """Laporan pada menit ke-at dengan catatan PC: (mulai, terakhir, boot, dimatikan) dalam menit."""
        now = T0 + timedelta(minutes=at)
        raw = ";".join(f"{int((at - a) * 60)} {int((at - b) * 60)} {int((T0 + timedelta(minutes=bt)).timestamp())} {off}"
                       for a, b, bt, off in segs)
        return rep(t=now, boot=T0 + timedelta(minutes=segs[-1][2]) if segs else boot, event=event, log=raw)

    def shape(self):
        m = lambda v: None if v is None else round((L.parse(v) - T0).total_seconds() / 60)   # noqa: E731
        return [(m(s["start"]), m(s["end_ts"]), s["end_reason"]) for s in sessions()]

    def events(self, typ):
        with L.db() as c:
            return c.execute("SELECT * FROM events WHERE type=? ORDER BY ts", (typ,)).fetchall()

    def lost(self, at=300):
        """PC lapor sampai menit ke-5, lalu server menganggapnya mati."""
        rep(event="startup", boot=T0)
        rep(t=T0 + timedelta(minutes=5), boot=T0)
        with L.db() as c:
            L.close_stale(c, T0 + timedelta(minutes=at))
        self.assertEqual(self.shape(), [(0, 5, "timeout")])

    def test_log_reopens_session(self):
        self.lost()
        self.assertTrue(self.log(300, (5, 300, 0, 0))["log"])
        self.assertEqual(self.shape(), [(0, None, None)])
        self.assertEqual(len(self.events("mati")), 0)
        self.assertEqual(len(self.events("nyala")), 1)

    def test_log_fast_startup_during_outage(self):
        self.lost()   # dimatikan menit 60, nyala lagi menit 120 dengan jam boot lama
        self.log(300, (5, 60, 0, 1), (120, 300, 0, 0))
        self.assertEqual(self.shape(), [(0, 60, "shutdown"), (120, None, None)])

    def test_log_off_right_after_report(self):
        for back in (7, 300):   # nyala lagi sebelum dan sesudah batas 12 menit
            with self.subTest(back=back):
                self.setUp()
                rep(event="startup", boot=T0)
                rep(t=T0 + timedelta(minutes=5), boot=T0)
                for _ in range(2):   # dikirim dua kali
                    self.log(back, (4.9, 5, 0, 1), (back, back, 0, 0))
                self.assertEqual(self.shape(), [(0, 5, "shutdown"), (back, None, None)])
                self.assertEqual(len(self.events("mati")), 1)

    def test_log_next_day(self):
        self.lost()   # tiga masa nyala; yang terakhir baru mulai saat melapor
        self.log(1500, (5, 60, 0, 0), (200, 400, 198, 1), (1500, 1500, 1499, 0))
        self.assertEqual(self.shape(), [(0, 60, "timeout"), (198, 400, "shutdown"), (1499, None, None)])

    def test_log_restart_and_final_shutdown(self):
        self.lost()
        self.log(300, (5, 60, 0, 0), (62, 300, 61, 1), event="shutdown")
        self.assertEqual(self.shape(), [(0, 60, "restart"), (61, 300, "shutdown")])
        self.assertEqual(len(self.events("mati")), 2)

    def test_log_off_proven_within_server_grace(self):
        self.outage(6, 46)   # sesi masih terbuka karena server mati, tapi catatan PC bilang sempat mati
        self.log(47, (5, 8, 0, 1), (40, 47, 0, 0))
        self.assertEqual(self.shape(), [(0, 8, "shutdown"), (40, None, None)])

    def test_log_sent_twice_and_garbage(self):
        self.lost()
        self.log(300, (5, 60, 0, 1), (120, 300, 0, 0))
        want = self.shape()
        self.log(301, (5, 60, 0, 1), (120, 301, 0, 0))   # balasan pertama hilang di jalan
        self.assertEqual(self.shape(), want)
        for bad in ("x", "1 2 3 0", "9999999 1 1 0", [1], {"a": 1}, "-1 0 0 0", "5 0 9999999999 0"):
            self.assertTrue(rep(t=T0 + timedelta(minutes=302), boot=T0, log=bad)["ok"])
        self.assertEqual(self.shape(), want)

    def test_log_stopped_writing(self):
        self.lost()   # mis. disk PC penuh: catatan berhenti di menit 60, jangan dianggap nyala terus
        self.log(300, (5, 60, 0, 0))
        self.assertEqual(self.shape(), [(0, 60, "timeout"), (300, None, None)])

    def test_restart_between_heartbeats(self):
        rep(event="startup", boot=T0)
        rep(t=T0 + timedelta(minutes=5), boot=T0)
        rep(t=T0 + timedelta(minutes=10), boot=T0 + timedelta(minutes=8))
        s = sessions()
        self.assertEqual([x["end_reason"] for x in s], ["restart", None])

    def test_fast_startup_old_boot_time(self):
        rep(event="startup", boot=T0)
        rep(event="shutdown", t=T0 + timedelta(hours=9))
        nxt = T0 + timedelta(days=1)
        rep(event="startup", t=nxt, boot=T0)   # fast startup: jam boot masih yang lama
        self.assertEqual(sessions()[1]["start"], L.iso(nxt))

    def test_24h_flag_and_role(self):
        boot = T0
        rep(event="startup", boot=boot, t=T0)
        for i in range(1, 26 * 12):
            rep(t=T0 + timedelta(minutes=5 * i), boot=boot)
        L.now_utc = lambda: T0 + timedelta(minutes=5 * (26 * 12 - 1), seconds=30)
        try:
            c = L.overview()[0]
            self.assertEqual(c["flag"], "konfirmasi")
            L.update_settings({"mac": [c["mac"]], "role": ["biasa"], "note": ["Ruang arsip"]})
            self.assertEqual(L.overview()[0]["flag"], "matikan")
            L.update_settings({"mac": [c["mac"]], "role": ["pelayanan"]})
            self.assertEqual(L.overview()[0]["flag"], "ok-pelayanan")
        finally:
            L.now_utc = lambda: datetime.now(timezone.utc).replace(microsecond=0)

    def test_ip_change_and_lock(self):
        rep(event="startup", boot=T0, ip="10.0.0.5")
        L.update_settings({"mac": ["AA-BB-CC-00-00-01"], "expected_ip_now": ["1"]})
        rep(t=T0 + timedelta(minutes=5), boot=T0, ip="10.0.9.9")
        with L.db() as c:
            hist = c.execute("SELECT old_ip, new_ip FROM ip_history ORDER BY id").fetchall()
            ev = [r["type"] for r in c.execute("SELECT type FROM events")]
        self.assertEqual(hist[-1], {"old_ip": "10.0.0.5", "new_ip": "10.0.9.9"})
        self.assertIn("ganti-ip", ev)
        self.assertIn("kunci-ip", ev)
        c = L.overview()[0]
        self.assertTrue(any("IP tidak sesuai" in t for _, t in c["problems"]))

    def test_mac_migration(self):
        rep(event="startup", boot=T0)
        rep(mac="AA-BB-CC-00-00-99", prev_mac="AA-BB-CC-00-00-01", t=T0 + timedelta(minutes=5), boot=T0)
        with L.db() as c:
            macs = [r["mac"] for r in c.execute("SELECT mac FROM computers")]
        self.assertEqual(macs, ["AA-BB-CC-00-00-99"])
        self.assertEqual(len(sessions("AA-BB-CC-00-00-99")), 1)

    def test_problems_from_inventory(self):
        inv = {"antivirus": [{"name": "Defender", "enabled": False, "uptodate": True}],
               "last_update": L.iso(T0 - timedelta(days=60)), "disks": [{"model": "X", "type": "HDD", "size_gb": 500, "health": "Warning"}],
               "win_activated": False, "bsod_7d": 3, "ram_gb": 4}
        rep(event="startup", boot=T0, inventory=inv, health={"c_free_gb": 3, "c_total_gb": 100})
        txt = " | ".join(t for _, t in L.overview()[0]["problems"])
        for k in ("Antivirus mati", "Windows Update terakhir", "Disk bermasalah", "Windows belum aktif", "Blue screen", "Disk C: hampir penuh"):
            self.assertIn(k, txt)
        self.assertEqual(L.upgrade_hint(inv), ["RAM 4 GB", "masih HDD"])

    def test_printer_and_reliability(self):
        ps = [{"name": "A<b>", "default": False, "network": True}, {"name": "EPSON", "default": True}, {"name": "PDF"}]
        out = L.printer_text({"printers": ps})
        self.assertTrue(out.startswith("<b>EPSON</b> (default)<details"))
        self.assertIn("Lihat 2 printer lain", out)
        self.assertIn("<li>A&lt;b&gt; (jaringan)</li>", out)
        self.assertNotIn("<details", L.printer_text({"printers": ps[1:2]}))
        self.assertIn("belum diketahui", L.printer_text({"printers": ps[2:]}))
        self.assertEqual(L.printer_text({}), "-")
        rel = {"index": 4.6, "items": [{"kind": "update", "name": "KB1", "count": 9}, {"kind": "hang", "name": "EXCEL.EXE", "count": 6, "last": L.iso(T0)},
                                       {"kind": "lain", "name": "x", "count": 99}, "rusak", {"kind": "crash", "count": "x"}]}
        rep(event="startup", boot=T0, inventory={"printers": ps, "reliability": rel})
        self.assertIn("Aplikasi sering bermasalah: EXCEL.EXE 6x dalam 7 hari", [t for _, t in L.overview()[0]["problems"]])
        page = L.render_pc("AA-BB-CC-00-00-01")
        for k in ("4,6 dari 10", "Tidak merespons", "Update gagal", "KB1"):
            self.assertIn(k, page)
        self.assertIn("EPSON", L.export_inventory())
        for bad in ("x", {"index": "x", "items": "y"}, {"items": None}, None):
            rep(inventory={"reliability": bad})
            self.assertIn("Reliability Monitor", L.render_pc("AA-BB-CC-00-00-01"))

    def test_http_token_and_pages(self):
        body = json.dumps({"event": "startup", "mac": "AA-BB-CC-00-00-05", "hostname": "X"}).encode()
        self.assertEqual(wsgi("POST", "/api/report", body, {"HTTP_X_TOKEN": "salah"})[0], 401)
        st, out = wsgi("POST", "/api/report", body, {"HTTP_X_TOKEN": "rahasia"})
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(out)["need_inventory"])
        self.assertEqual(wsgi("POST", "/api/report", b"{bad", {"HTTP_X_TOKEN": "rahasia"})[0], 400)
        for p in ("/", "/nyala", "/nyala?f=nyala", "/?f=tindakan&p=2", "/masalah", "/inventaris", "/log", "/pc/AA-BB-CC-00-00-05", "/export.csv", "/inventaris.csv"):
            st, out = wsgi("GET", p)
            self.assertEqual(st, 200, p)
            self.assertNotIn("Error:", out)

    def test_map_data(self):
        now = L.now_utc()
        rep(event="startup", boot=now - timedelta(hours=30), t=now, inventory={"cpu": "Intel(R) Core(TM) i3-7100 CPU @ 3.90GHz", "ram_gb": 4})
        st, out = wsgi("GET", "/api/peta")
        self.assertEqual(st, 200)
        d = json.loads(out)
        pc = next(p for p in d["pcs"] if p["mac"] == "AA-BB-CC-00-00-01")
        self.assertEqual((pc["name"], pc["role"], pc["inv"]), ("PC-01", "belum", "Intel Core i3-7100, RAM 4 GB"))
        self.assertIsNone(pc["ss"][-1][1])
        self.assertAlmostEqual((d["now"] - pc["ss"][-1][0]) / 3600, 30, delta=0.1)

    def test_dashboard_is_offline(self):
        page = L.asset("dashboard.html").decode("utf-8")
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertEqual(L.asset("sofia-sans.woff2")[:4], b"wOF2")
        self.assertEqual(L.asset("peta.jpg")[:3], bytes((255, 216, 255)))
        for text in (L.asset("orang.js").decode("utf-8"), L.asset("peta.js").decode("utf-8"), wsgi("GET", "/peta.js")[1], L.page("Uji", "")):
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)

    def test_cleanup(self):
        rep(event="startup", boot=T0 - timedelta(days=800), t=T0 - timedelta(days=800))
        rep(event="shutdown", t=T0 - timedelta(days=800) + timedelta(hours=1))
        n_ev, n_sess, _ = L.cleanup()
        self.assertGreater(n_ev, 0)
        self.assertEqual(n_sess, 1)



class Login(unittest.TestCase):
    def setUp(self):
        T.setUp(self)
        L.ADMIN_PASS = "rahasia-uji"
        L._fails.clear()

    def tearDown(self):
        L.ADMIN_PASS = ""

    def post(self, form, ip="10.0.0.9", origin=None):
        body = L.urlencode(form).encode() if hasattr(L, "urlencode") else "&".join(f"{k}={v}" for k, v in form.items()).encode()
        env = {"REMOTE_ADDR": ip, "HTTP_HOST": "srv:8080", "CONTENT_TYPE": "application/x-www-form-urlencoded"}
        if origin:
            env["HTTP_ORIGIN"] = origin
        out = {}
        e = {"REQUEST_METHOD": "POST", "PATH_INFO": "/login", "QUERY_STRING": "", "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body), **env}
        data = b"".join(L.app(e, lambda st, h: out.update(st=int(st.split()[0]), h=dict(h))))
        return out["st"], out["h"], data.decode()

    def get(self, path, cookie=""):
        out = {}
        e = {"REQUEST_METHOD": "GET", "PATH_INFO": path.split("?")[0], "QUERY_STRING": path.partition("?")[2], "CONTENT_LENGTH": "0",
             "wsgi.input": io.BytesIO(b""), "HTTP_COOKIE": cookie}
        data = b"".join(L.app(e, lambda st, h: out.update(st=int(st.split()[0]), h=dict(h))))
        return out["st"], out["h"], data

    def test_redirect_and_public(self):
        st, h, _ = self.get("/nyala?f=tindakan")
        self.assertEqual((st, h["Location"]), (303, "/login?next=%2Fnyala%3Ff%3Dtindakan"))
        self.assertEqual(self.get("/api/peta")[0], 401)
        self.assertNotIn("WWW-Authenticate", self.get("/api/peta")[1])
        st, _, body = self.get("/login?next=/pc/AA")
        self.assertEqual(st, 200)
        self.assertIn(b'name="next" value="/pc/AA"', body)
        self.assertIn(b"Bachrun Alich Qodrah", body)
        self.assertEqual(self.get("/orang.js")[0], 200)
        self.assertEqual(self.get("/sorot/9.jpg")[0], 303)   # bukan gambar slide: perlu login
        self.assertEqual(self.get("/sorot/../app.py")[0], 303)
        for bad in ("//evil.example/x", "https://evil.example", "/\\evil", "/login?next=/"):
            self.assertEqual(L.safe_next(bad), "/")

    def test_login_session(self):
        st, h, body = self.post({"sandi": "salah", "next": "/log"})
        self.assertEqual(st, 401)
        self.assertIn("Password salah", body)
        st, h, _ = self.post({"sandi": "rahasia-uji", "next": "//evil.example"})
        self.assertEqual((st, h["Location"]), (303, "/"))
        self.assertNotIn("Max-Age", h["Set-Cookie"])
        self.assertIn("HttpOnly", h["Set-Cookie"])
        st, h, _ = self.post({"sandi": "rahasia-uji", "next": "/log", "ingat": "1"})
        self.assertEqual(h["Location"], "/log")
        self.assertIn(f"Max-Age={L.SESSION_LONG}", h["Set-Cookie"])
        ck = h["Set-Cookie"].split(";")[0]
        self.assertEqual(self.get("/log", ck)[0], 200)
        self.assertEqual(self.get("/api/peta", "a=b; " + ck)[0], 200)
        self.assertEqual(self.get("/login", ck)[1]["Location"], "/")
        exp, rem, sig = ck.split("=", 1)[1].split(".")
        for forged in (f"{int(exp) + 999}.{rem}.{sig}", f"{exp}.{rem}.{sig[:-1]}{'1' if sig[-1] == '0' else '0'}", "", "x.y.z"):
            self.assertEqual(self.get("/log", "logrok_sesi=" + forged)[0], 303)
        self.assertFalse(L.valid_session(L.make_session(False, now=1000), now=1000 + L.SESSION_SHORT + 1))
        L.ADMIN_PASS = "password-baru"          # ganti password: sesi lama tidak berlaku
        self.assertEqual(self.get("/log", ck)[0], 303)

    def test_rate_limit_and_origin(self):
        for i in range(4):
            self.assertEqual(self.post({"sandi": "x"})[0], 401)
        st, _, body = self.post({"sandi": "x"})
        self.assertEqual(st, 429)
        self.assertEqual(self.post({"sandi": "rahasia-uji"})[0], 429)   # benar pun ditolak selama dikunci
        self.assertEqual(self.post({"sandi": "rahasia-uji"}, ip="10.0.0.10")[0], 303)
        self.assertEqual(L.login_attempt("10.0.0.9", "rahasia-uji", now=time.time() + 31), (True, 0))
        self.assertEqual(self.post({"sandi": "rahasia-uji"}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post({"sandi": "rahasia-uji"}, origin="http://srv:8080")[0], 303)
        L.ADMIN_PASS = ""
        self.assertEqual(self.get("/login")[1]["Location"], "/")
        self.assertEqual(self.get("/log")[0], 200)

    def form(self, path, form, cookie):
        from urllib.parse import urlencode
        body = urlencode(form).encode()
        out = {}
        e = {"REQUEST_METHOD": "POST", "PATH_INFO": path, "QUERY_STRING": "", "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body),
             "HTTP_COOKIE": cookie, "HTTP_HOST": "srv:8080", "REMOTE_ADDR": "10.0.0.7"}
        data = b"".join(L.app(e, lambda st, h: out.update(st=int(st.split()[0]), h=dict(h))))
        return out["st"], out["h"], data.decode()

    def test_user_accounts(self):
        admin = self.post({"sandi": "rahasia-uji"})[1]["Set-Cookie"].split(";")[0]
        st, _, body = self.form("/pengguna", {"kunci": L.CSRF, "aksi": "tambah", "pengguna": "budi", "nama": "Budi Santoso",
                                              "peran": "petugas", "sandi": "rahasia123", "sandi2": "rahasia123"}, admin)
        self.assertEqual(st, 200)
        self.assertIn("Akun budi dibuat", body)
        self.assertEqual(self.form("/pengguna", {"kunci": L.CSRF, "aksi": "tambah", "pengguna": "admin", "nama": "X",
                                                 "sandi": "rahasia123", "sandi2": "rahasia123"}, admin)[0], 400)
        self.assertEqual(self.post({"pengguna": "budi", "sandi": "salahsalah"})[0], 401)
        st, h, _ = self.post({"pengguna": "Budi", "sandi": "rahasia123"})
        self.assertEqual(st, 303)
        ck = h["Set-Cookie"].split(";")[0]
        self.assertEqual(self.get("/log", ck)[0], 200)
        self.assertIn(b"Budi Santoso", self.get("/tindakan", ck)[2])
        self.assertIn(b'name="petugas" value="Budi Santoso" readonly', self.get("/tindakan", ck)[2])
        self.assertEqual(self.get("/pengguna", ck)[0], 403)          # petugas biasa tidak boleh mengatur akun
        # nama petugas diambil dari akun, bukan dari isian formulir
        st, _, _ = self.form("/tindakan", {"kunci": L.CSRF, "petugas": "Orang Lain", "jenis": L.ACTION_KINDS[0], "uraian": "ganti mouse"}, ck)
        self.assertEqual(st, 303)
        with L.db() as c:
            self.assertEqual(c.execute("SELECT officer FROM actions ORDER BY id DESC").fetchone()["officer"], "Budi Santoso")
            acts = [r["act"] for r in c.execute("SELECT act FROM user_log WHERE username='budi' ORDER BY id").fetchall()]
            self.assertEqual(acts, ["gagal masuk", "masuk", "catat tindakan"])
            self.assertFalse(any("rahasia123" in (r["detail"] or "") for r in c.execute("SELECT detail FROM user_log").fetchall()))
        # nonaktif atau ganti password: sesi lama langsung tidak berlaku
        self.form("/pengguna", {"kunci": L.CSRF, "aksi": "status", "pengguna": "budi"}, admin)
        self.assertEqual(self.get("/log", ck)[0], 303)
        self.assertEqual(self.post({"pengguna": "budi", "sandi": "rahasia123"})[0], 401)
        self.form("/pengguna", {"kunci": L.CSRF, "aksi": "status", "pengguna": "budi"}, admin)
        ck = self.post({"pengguna": "budi", "sandi": "rahasia123"})[1]["Set-Cookie"].split(";")[0]
        self.form("/pengguna", {"kunci": L.CSRF, "aksi": "sandi", "pengguna": "budi", "sandi": "baru-12345", "sandi2": "baru-12345"}, admin)
        self.assertEqual(self.get("/log", ck)[0], 303)
        self.assertEqual(self.get("/pengguna?u=budi", admin)[0], 200)

    def test_guest_sees_only_map(self):
        rep(t=L.now_utc(), ip="10.0.0.5")
        self.assertIn('name="tamu"', self.get("/login")[2].decode())
        st, h, _ = self.post({"tamu": "1"})
        self.assertEqual((st, h["Location"]), (303, "/"))
        self.assertNotIn("Max-Age", h["Set-Cookie"])   # sesi tamu tidak diingat
        ck = h["Set-Cookie"].split(";")[0]
        self.assertEqual(self.get("/", ck)[0], 200)
        st, _, body = self.get("/api/peta", ck)
        d = json.loads(body)
        self.assertEqual(st, 200)
        self.assertTrue(d["tamu"])
        p = d["pcs"][0]
        self.assertEqual((p["name"], p["ip"], p["user"], p["inv"], p["net"], p["gw"]), ("PC-01", "", "", "", None, None))
        self.assertTrue(p["ss"])   # uptime tetap ada
        for path in ("/nyala", "/?f=tindakan", "/masalah", "/inventaris", "/pc/AA-BB-CC-00-00-01", "/log", "/pengguna", "/pengaturan", "/agent"):
            self.assertEqual(self.get(path, ck)[0], 403, path)
        self.assertEqual(self.form("/role", {"mac": "AA-BB-CC-00-00-01", "role": "biasa"}, ck)[0], 403)
        self.assertEqual(self.form("/perintah", {"mac": "AA-BB-CC-00-00-01", "k": "pesan"}, ck)[0], 403)
        # petugas tetap melihat semuanya, dan nama "tamu" tidak bisa dipakai untuk akun
        admin = self.post({"sandi": "rahasia-uji"})[1]["Set-Cookie"].split(";")[0]
        d = json.loads(self.get("/api/peta", admin)[2])
        self.assertFalse(d["tamu"])
        self.assertEqual(d["pcs"][0]["ip"], "10.0.0.5")
        with self.assertRaises(L.CommandError):
            L.clean_username("tamu")
        # cookie tamu yang diubah jadi akun lain ditolak
        self.assertEqual(self.get("/api/peta", ck.replace(".tamu.tamu.", ".admin.tamu."))[0], 401)
        # akses tamu dimatikan di Pengaturan: tombol hilang, login tamu ditolak, sesi tamu yang ada ikut berakhir
        self.assertIn("Akses tamu", self.get("/pengaturan", admin)[2].decode())
        self.assertEqual(self.form("/pengaturan/tamu", {"kunci": L.CSRF}, admin)[0], 200)
        self.assertNotIn('name="tamu"', self.get("/login")[2].decode())
        self.assertEqual(self.post({"tamu": "1"})[0], 403)
        self.assertEqual(self.get("/api/peta", ck)[0], 401)
        self.form("/pengaturan/tamu", {"kunci": L.CSRF, "tamu": "1"}, admin)
        self.assertEqual(self.post({"tamu": "1"})[0], 303)

    def test_post_from_other_site_rejected(self):
        admin = self.post({"sandi": "rahasia-uji"})[1]["Set-Cookie"].split(";")[0]
        body = b"mac=x&role=biasa"
        out = {}
        e = {"REQUEST_METHOD": "POST", "PATH_INFO": "/role", "QUERY_STRING": "", "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body),
             "HTTP_COOKIE": admin, "HTTP_HOST": "srv:8080", "HTTP_ORIGIN": "http://evil.example"}
        b"".join(L.app(e, lambda st, h: out.update(st=int(st.split()[0]))))
        self.assertEqual(out["st"], 403)

    def test_static_etag_and_gzip(self):
        st, h, _ = self.get("/peta.js")
        self.assertEqual(st, 200)
        out = {}
        e = {"REQUEST_METHOD": "GET", "PATH_INFO": "/peta.js", "QUERY_STRING": "", "CONTENT_LENGTH": "0", "wsgi.input": io.BytesIO(b""),
             "HTTP_IF_NONE_MATCH": h["ETag"], "HTTP_ACCEPT_ENCODING": "gzip"}
        data = b"".join(L.app(e, lambda st, hh: out.update(st=int(st.split()[0]))))
        self.assertEqual((out["st"], data), (304, b""))
        for path in ("/manifest.webmanifest", "/sw.js", "/ikon-192.png"):
            self.assertEqual(self.get(path)[0], 200)

M = "AA-BB-CC-00-00-01"


class Commands(unittest.TestCase):
    def setUp(self):
        T.setUp(self)
        L.ADMIN_PASS = "uji"
        self.hb(0)
        L.update_settings({"mac": [M], "role": ["biasa"]})

    def tearDown(self):
        L.ADMIN_PASS = ""

    def hb(self, minute, boot=T0, ver="1.1", event="heartbeat"):
        return rep(t=T0 + timedelta(minutes=minute), boot=boot, agent_version=ver, event=event)

    def test_map_remind(self):
        def get():
            p = L.map_data()["pcs"][0]
            return p["ingat"], p["cmd"]
        rep(t=L.now_utc(), boot=L.now_utc() - timedelta(hours=1), agent_version="1.1")
        self.assertEqual(get()[0], "bisa")
        L.create_command(M, "pesan", "Budi", "Mohon restart")
        self.assertEqual(get()[1], "Pesan restart: menunggu")
        with L.db() as c:
            c.execute("UPDATE computers SET agent_version='1.0'")
        self.assertEqual(get()[0], "lama")
        L.ADMIN_PASS = ""
        self.assertEqual(get()[0], "")

    def make(self, minute=1, kind="restart", **kw):
        args = {"officer": "Budi", "message": "Mohon restart", "minutes": 5, "confirmed": True}
        args.update(kw)
        L.create_command(M, kind, now=T0 + timedelta(minutes=minute), **args)

    def st(self, cid, state, minute):
        return L.handle_command({"mac": M, "id": cid, "state": state, "users": True}, now=T0 + timedelta(minutes=minute))["go"]

    def last(self):
        with L.db() as c:
            return c.execute("SELECT * FROM commands ORDER BY id DESC LIMIT 1").fetchone()

    def refused(self, text, **kw):
        with self.assertRaises(L.CommandError) as cm:
            self.make(**kw)
        self.assertIn(text, str(cm.exception))

    def test_message(self):
        self.make(kind="pesan")
        cmd = self.hb(5)["command"]
        self.assertEqual((cmd["kind"], cmd["message"]), ("pesan", "Mohon restart"))
        self.assertNotIn("command", self.hb(6))          # hanya diserahkan satu kali
        self.assertTrue(self.st(cmd["id"], "mulai", 6))
        self.st(cmd["id"], "tampil", 6)
        self.assertEqual(self.last()["status"], "selesai")
        self.assertFalse(self.st(cmd["id"], "siap", 20))  # pesan tidak pernah berubah jadi restart

    def test_restart_full(self):
        self.make()
        cid = self.hb(5)["command"]["id"]
        self.assertTrue(self.st(cid, "mulai", 5))
        self.assertTrue(self.st(cid, "tampil", 5))
        self.assertFalse(self.st(cid, "siap", 7))         # belum waktunya
        self.assertTrue(self.st(cid, "cek", 8))
        self.assertTrue(self.st(cid, "siap", 10))
        self.assertFalse(self.st(cid, "siap", 10))        # izin hanya satu kali
        self.hb(10)
        self.assertEqual(self.last()["status"], "restart")
        self.hb(12, boot=T0 + timedelta(minutes=11), event="startup")
        self.assertEqual(self.last()["status"], "selesai")

    def test_cancel_and_role_change_stop_restart(self):
        self.make()
        cid = self.hb(5)["command"]["id"]
        self.st(cid, "tampil", 5)
        L.cancel_command(M, cid, now=T0 + timedelta(minutes=7))
        self.assertFalse(self.st(cid, "cek", 8))
        self.assertFalse(self.st(cid, "siap", 10))
        self.make(minute=11)
        cid = self.hb(12)["command"]["id"]
        self.st(cid, "tampil", 12)
        L.update_settings({"mac": [M], "role": ["pelayanan"]})
        self.assertFalse(self.st(cid, "siap", 17))
        self.assertEqual(self.last()["status"], "batal")

    def test_refusals(self):
        self.refused("Ingatkan pengguna", confirmed=False)
        self.refused("nama petugas", officer="  ")
        self.refused("hitung mundur", minutes=0)
        L.update_settings({"mac": [M], "role": ["pelayanan"]})
        self.refused("PC pelayanan")
        self.make(kind="pesan")
        self.refused("Masih ada perintah", kind="pesan")
        L.update_settings({"mac": [M], "role": ["belum"]})
        self.refused("PC sedang offline", minute=60)
        self.hb(61, ver="1.0")
        self.refused("versi lama", minute=62)
        L.ADMIN_PASS = ""
        self.refused("password")

    def test_expired_is_never_delivered(self):
        self.make()
        self.assertNotIn("command", self.hb(5, ver="1.0"))
        self.assertNotIn("command", self.hb(10, event="startup"))
        self.assertNotIn("command", self.hb(17))
        self.assertEqual(self.last()["status"], "kedaluwarsa")

    def release(self, version):
        import tempfile
        L.RELEASE = os.path.join(tempfile.mkdtemp(), "agent.json")
        with open(L.RELEASE, "w", encoding="utf-8") as f:
            json.dump({"version": version, "script": "c2tyaXA=", "signature": "dHRk", "published": L.iso(T0)}, f)

    def test_update_rollout(self):
        real = L.RELEASE
        self.addCleanup(setattr, L, "RELEASE", real)
        self.assertNotIn("agent", self.hb(1, ver="1.4"))
        self.release("1.5")
        self.assertNotIn("agent", self.hb(2, ver="1.4"))            # terbit tidak berarti dikirim
        for args in (("semua", "1.5", []), ("uji", "1.5", []), ("uji", "1.5", ["lain"]), ("uji", "1.4", [M]), ("x", "1.5", [M])):
            self.assertRaises(L.CommandError, L.set_rollout, *args)
        L.set_rollout("uji", "1.5", [M])
        self.assertEqual(self.hb(3, ver="1.4")["agent"], "1.5")
        self.assertNotIn("agent", self.hb(4, ver="1.3"))            # belum bisa memperbarui diri
        self.assertNotIn("agent", rep(mac="AA:BB:CC:00:00:02", t=T0 + timedelta(minutes=4), boot=T0, agent_version="1.4"))
        self.hb(5, ver="1.4")
        L.create_command(M, "pesan", "Budi", "Halo", now=T0 + timedelta(minutes=5))
        out = rep(t=T0 + timedelta(minutes=6), boot=T0, agent_version="1.5", verify=True)
        self.assertFalse({"command", "agent"} & set(out))           # percobaan tidak mengambil perintah
        self.assertEqual(L.overview()[0]["agent_version"], "1.4")
        self.assertIn("command", self.hb(7, ver="1.5"))
        L.set_rollout("semua", "1.5", [])
        self.assertEqual(rep(mac="AA:BB:CC:00:00:02", t=T0 + timedelta(minutes=8), boot=T0, agent_version="1.4")["agent"], "1.5")
        self.release("1.6")                                         # rilis baru mulai dari berhenti lagi
        self.assertNotIn("agent", self.hb(9, ver="1.5"))
        for q in ("", "x"):
            self.assertIn("1.6", L.render_agent(q))
        st, out = wsgi("GET", "/api/agent", b"", {"HTTP_X_TOKEN": "rahasia"})
        self.assertEqual((st, json.loads(out)["version"]), (200, "1.6"))
        self.assertEqual(wsgi("GET", "/api/agent", b"", {"HTTP_X_TOKEN": "salah"})[0], 401)

    def test_identity(self):
        import base64
        png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nxx").decode()
        for bad in ({"org": "", "unit": "IT"}, {"org": "A", "unit": "B", "logo": "data:image/svg+xml;base64,AAAA"}, {"org": "A", "unit": "B", "logo": png[:30]}):
            self.assertRaises(L.CommandError, L.save_identity, bad)
        L.save_identity({"org": "RSUD <Uji>", "unit": "Instalasi TI", "contact": "ext. 1", "logo": png})
        self.make(1, kind="pesan")
        cmd = self.hb(2)["command"]
        self.assertEqual((cmd["org"], cmd["unit"], cmd["contact"], cmd["officer"]), ("RSUD <Uji>", "Instalasi TI", "ext. 1", "Budi"))
        self.assertTrue(cmd["logo"])
        self.assertIn("RSUD &lt;Uji&gt;", L.render_identity())
        L.save_identity({"org": "A", "unit": "B", "hapus_logo": "1"})
        with L.db() as c:
            self.assertEqual(L.identity(c), {"org": "A", "unit": "B", "contact": "", "logo": ""})

    def test_http(self):
        import base64
        from urllib.parse import urlencode
        real, L.now_utc = L.now_utc, lambda: T0 + timedelta(minutes=2)
        try:
            auth = {"HTTP_AUTHORIZATION": "Basic " + base64.b64encode(b"admin:uji").decode()}
            form = {"mac": M, "k": "restart", "petugas": "<b>Budi", "menit": "10", "diingatkan": "1"}

            def post(path, headers=auth, **kw):
                return wsgi("POST", path, urlencode({**form, **kw}).encode(), headers)
            for k in ("pesan", "restart"):
                st, out = wsgi("GET", f"/perintah?mac={M}&k={k}", b"", auth)
                self.assertEqual(st, 200)
            self.assertIn("menyimpan", out)
            self.assertEqual(post("/perintah", headers={}, kunci=L.CSRF)[0], 401)
            self.assertEqual(post("/perintah")[0], 403)
            self.assertEqual(post("/perintah", kunci=L.CSRF, diingatkan="")[0], 400)
            self.assertIsNone(self.last())
            self.assertEqual(post("/perintah", kunci=L.CSRF)[0], 303)
            st, out = wsgi("GET", "/pc/" + M, b"", auth)
            self.assertIn("&lt;b&gt;Budi", out)
            self.assertNotIn("<b>Budi", out)
            self.assertEqual(post("/perintah/batal", kunci=L.CSRF, id=self.last()["id"])[0], 303)
            self.assertEqual(self.last()["status"], "batal")
            self.assertEqual(wsgi("POST", "/api/command", b"{}", {"HTTP_X_TOKEN": "salah"})[0], 401)
            self.assertEqual(wsgi("POST", "/api/command", b"{}", {"HTTP_X_TOKEN": "rahasia"})[0], 400)
        finally:
            L.now_utc = real


if __name__ == "__main__":
    unittest.main()


class Features(unittest.TestCase):
    """Fitur server untuk agent 1.5."""
    def setUp(self):
        T.setUp(self)
        L.ADMIN_PASS = "uji"
        with L.db() as c:
            for k in list(L.SETTINGS):
                c.execute("DELETE FROM server_state WHERE k=?", ("set_" + k,))
        L._tg_queue.clear()

    def tearDown(self):
        L.ADMIN_PASS = ""

    def hb(self, minute=0, ver="1.5", mac="AA:BB:CC:00:00:01", **kw):
        return rep(mac=mac, t=T0 + timedelta(minutes=minute), boot=T0 - timedelta(minutes=5), agent_version=ver, **kw)

    def setting(self, **kw):
        with L.db() as c:
            for k, v in kw.items():
                L.put_state(c, "set_" + k, v)

    def test_room(self):
        self.assertEqual(L.room("FARMASI-037"), "FARMASI")
        self.assertEqual(L.room("it-trainer-0932"), "IT-TRAINER")
        self.assertEqual(L.room("LOKET"), "LOKET")

    def test_new_commands_need_15(self):
        self.hb(ver="1.4")
        with self.assertRaises(L.CommandError):
            L.create_command(M, "printer", "Budi")
        self.hb(1)
        L.create_command(M, "printer", "Budi", now=T0 + timedelta(minutes=1))
        cmd = self.hb(2)["command"]
        self.assertEqual(cmd["kind"], "printer")
        with self.assertRaises(L.CommandError):     # matikan hanya dari jadwal
            L.create_command(M, "matikan", "Budi", minutes=10, confirmed=True)

    def test_rename_and_ip_checks(self):
        self.hb()
        self.hb(mac="AA:BB:CC:00:00:02", hostname="PC-02", ip="10.0.0.6")
        with L.db() as c:
            comp = c.execute("SELECT * FROM computers WHERE mac=?", (M,)).fetchone()
            for bad in ("PC 01", "1234", "-PC", "SANGAT-PANJANG-SEKALI", "PC-02", "pc-01"):
                with self.assertRaises(L.CommandError, msg=bad):
                    L.check_args(c, comp, "nama", {"nama": bad})
            self.assertEqual(L.check_args(c, comp, "nama", {"nama": "farmasi-01"}), {"nama": "FARMASI-01"})
            good = {"mode": "static", "ip": "10.0.0.20", "prefix": "24", "gateway": "10.0.0.1", "dns1": "10.0.0.2"}
            self.assertEqual(L.check_ip_args(c, comp, good)["dns"], ["10.0.0.2"])
            for change in ({"gateway": "10.0.1.1"}, {"ip": "10.0.0.255"}, {"ip": "10.0.0.6"}, {"dns1": ""}, {"prefix": "40"}, {"ip": "10.0.0.300"}):
                with self.assertRaises(L.CommandError, msg=str(change)):
                    L.check_ip_args(c, comp, {**good, **change})
        with self.assertRaises(L.CommandError):     # perlu konfirmasi
            L.create_command(M, "ip", "Budi", args=good)

    def test_ip_done_updates_record(self):
        self.hb()
        args = {"mode": "static", "ip": "10.0.0.20", "prefix": "24", "gateway": "10.0.0.1", "dns1": "10.0.0.2"}
        L.create_command(M, "ip", "Budi", confirmed=True, args=args, now=T0 + timedelta(minutes=1))
        cid = self.hb(2)["command"]["id"]
        st = lambda s: L.handle_command({"mac": M, "id": cid, "state": s}, now=T0 + timedelta(minutes=3))
        self.assertTrue(st("mulai")["go"])
        st("cek")
        st("selesai")
        with L.db() as c:
            self.assertEqual(c.execute("SELECT ip FROM computers WHERE mac=?", (M,)).fetchone()["ip"], "10.0.0.20")
            self.assertEqual(c.execute("SELECT status FROM commands WHERE id=?", (cid,)).fetchone()["status"], "selesai")

    def test_shutdown_schedule(self):
        self.setting(jadwal="1", jadwal_jam="21:00", jadwal_kecuali="IGD")
        at = lambda h, m=0: datetime(2026, 12, 1, h, m, tzinfo=L.TZ).astimezone(timezone.utc)
        s = {"jadwal": "1", "jadwal_jam": "21:00"}
        self.assertIsNone(L.shutdown_window(s, at(20, 59)))
        self.assertIsNotNone(L.shutdown_window(s, at(21, 0)))
        self.assertIsNotNone(L.shutdown_window(s, at(23, 30)))
        self.assertIsNone(L.shutdown_window(s, at(5, 0)))
        boot = at(7)
        rep(t=at(20), boot=boot, agent_version="1.5")
        L.update_settings({"mac": [M], "role": ["biasa"]})
        r = rep(t=at(21, 5), boot=boot, agent_version="1.5")
        self.assertEqual(r["command"]["kind"], "matikan")
        cid = r["command"]["id"]
        L.handle_command({"mac": M, "id": cid, "state": "mulai"}, now=at(21, 6))
        L.handle_command({"mac": M, "id": cid, "state": "tunda"}, now=at(21, 7))
        self.assertNotIn("command", rep(t=at(21, 30), boot=boot, agent_version="1.5"))   # masih ditunda
        self.assertEqual(rep(t=at(22, 10), boot=boot, agent_version="1.5")["command"]["kind"], "matikan")
        # PC pelayanan dan ruangan yang dikecualikan tidak dimatikan
        rep(mac="AA:BB:CC:00:00:03", hostname="IGD-01", t=at(20), boot=boot, agent_version="1.5")
        L.update_settings({"mac": ["AA-BB-CC-00-00-03"], "role": ["biasa"]})
        self.assertNotIn("command", rep(mac="AA:BB:CC:00:00:03", hostname="IGD-01", t=at(21, 10), boot=boot, agent_version="1.5"))

    def test_cfg_and_usb_block(self):
        self.hb()
        self.assertFalse(self.hb(1)["cfg"]["usb_block"])
        self.setting(usb="semua", ping="10.0.0.9, simrs.local; bad/host")
        cfg = self.hb(2)["cfg"]
        self.assertTrue(cfg["usb_block"])
        self.assertEqual(cfg["ping"], ["10.0.0.9", "simrs.local"])
        L.update_settings({"mac": [M], "usb": ["izinkan"]})
        self.assertFalse(self.hb(3)["cfg"]["usb_block"])
        self.assertNotIn("cfg", self.hb(4, ver="1.4"))

    def test_usage_tickets_usb(self):
        stats = lambda rx, boot=1: {"net": {"stats": {"rx": rx, "tx": 10, "boot": boot}}}
        now = L.now_utc()
        rep(t=now - timedelta(minutes=10), agent_version="1.5", **stats(1000))
        rep(t=now - timedelta(minutes=5), agent_version="1.5", **stats(5000))
        rep(t=now, agent_version="1.5", **stats(300, boot=2))      # restart: penghitung mulai lagi
        day, week = L.usage()
        self.assertEqual(day[M], 4000 + 300 + 0 + 10)   # laporan pertama hanya titik awal
        rep(t=now, agent_version="1.5", health={"cpu_pct": 1}, usb=[{"model": "SanDisk", "serial": "X1", "size_gb": 16}],
            tickets=[{"user": "PC\\budi", "contact": "ext 12", "text": "Printer tidak bisa"}, {"text": " "}])
        with L.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) n FROM tickets").fetchone()["n"], 1)
            self.assertEqual(c.execute("SELECT model FROM usb_devices WHERE serial='X1'").fetchone()["model"], "SanDisk")
            self.assertEqual(c.execute("SELECT COUNT(*) n FROM events WHERE type='flashdisk'").fetchone()["n"], 1)
        rep(t=now + timedelta(minutes=5), agent_version="1.5", health={"cpu_pct": 1}, usb=[{"model": "SanDisk", "serial": "X1", "size_gb": 16}])
        with L.db() as c:   # flashdisk yang sama masih terpasang: tidak dicatat lagi
            self.assertEqual(c.execute("SELECT COUNT(*) n FROM events WHERE type='flashdisk'").fetchone()["n"], 1)

    def test_parts_removed(self):
        inv = {"ram_gb": 8, "disks": [{"model": "SSD", "size_gb": 256}], "monitors": [{"serial": "M1"}]}
        rep(agent_version="1.5", inventory=inv)
        rep(t=T0 + timedelta(minutes=5), agent_version="1.5", inventory={**inv, "ram_gb": 4, "monitors": []})
        c = next(x for x in L.overview() if x["mac"] == M)
        self.assertTrue(any("omponen" in t or "RAM" in t for _, t in c["problems"]), c["problems"])

    def test_banned_apps_and_alerts(self):
        self.setting(tg_token="123456:" + "a" * 30, tg_chat="1")
        rep(agent_version="1.5", inventory={"apps": [{"n": "AnyDesk", "v": "8"}, {"n": "Notepad++"}]})
        c = next(x for x in L.overview() if x["mac"] == M)
        # Remote desktop hanya dicatat, tidak dihitung masalah
        self.assertFalse(any(t.startswith("Aplikasi terlarang") for _, t in c["problems"]), c["problems"])
        rep(t=T0 + timedelta(minutes=5), agent_version="1.6", inventory={"apps": [
            {"n": "AnyDesk"}, {"n": "KMSpico 10"}, {"n": "Counter-Strike 2", "p": "Valve"},
            {"n": "Some Game", "p": "Valve Corporation"}, {"n": "AutoCAD 2020"}, {"n": "Patriot Viper"}]})
        c = next(x for x in L.overview() if x["mac"] == M)
        texts = [t for _, t in c["problems"]]
        self.assertTrue(any(t.startswith("Aplikasi terlarang (Aktivator / crack): KMSpico") for t in texts), texts)
        self.assertTrue(any(t.startswith("Aplikasi terlarang (Game)") and "Some Game" in t for t in texts), texts)
        self.assertFalse(any("AnyDesk" in t or "AutoCAD" in t or "Patriot" in t for t in texts), texts)
        with L.db() as d:
            found = {k: n for k, _, n, _ in L.app_groups(c["_inv"], L.settings(d))}
        self.assertEqual(found["remote"], ["AnyDesk"])
        self.assertEqual(found["berbayar"], ["AutoCAD 2020"])
        with L.db() as d:
            keys = L.alert_keys(L.overview(), L.settings(d))
        self.assertTrue(any(k.startswith("terlarang:") for k in keys))

    def test_app_groups_settings(self):
        L.ADMIN_PASS = ""
        self.setting(terlarang="KMSpico, AnyDesk, Zoom")      # daftar tunggal versi lama
        with L.db() as d:
            s = L.settings(d)
        self.assertEqual(s["app_lainnya"], "Zoom")             # kata kunci yang tidak dikenal pindah ke Lainnya
        self.assertEqual(s["app_remote_m"], "0")
        form = {"kunci": [L.CSRF], "ping": [""], "usb": ["tidak"], "app_remote": ["AnyDesk"], "app_remote_m": ["1"],
                "app_game": ["Steam"], "app_lainnya": [""]}
        L.save_feature_settings("fitur", form)
        with L.db() as d:
            s = L.settings(d)
        self.assertEqual((s["app_remote"], s["app_remote_m"], s["app_game_m"], s["app_lainnya"]), ("AnyDesk", "1", "0", ""))
        rep(agent_version="1.6", inventory={"apps": [{"n": "AnyDesk"}, {"n": "Steam"}]})
        st, body = wsgi("GET", "/keamanan?t=aplikasi")
        self.assertIn("Remote desktop (1)", body)
        st, body = wsgi("GET", "/keamanan?t=aplikasi&g=game")
        self.assertIn("Steam", body)
        self.assertNotIn(">AnyDesk<", body)
        st, body = wsgi("GET", "/pengaturan")
        self.assertIn('name="app_bajakan"', body)

    def test_power_sort(self):
        L.ADMIN_PASS = ""
        rep(mac="AA:BB:CC:00:00:01", hostname="BETA", ip="10.0.0.20")
        rep(mac="AA:BB:CC:00:00:02", hostname="ALFA", ip="10.0.0.3")
        rep(mac="AA:BB:CC:00:00:03", hostname="GAMMA", ip="10.0.0.100")
        def order(qs):
            st, body = wsgi("GET", "/nyala" + qs)
            self.assertEqual(st, 200)
            return sorted(("ALFA", "BETA", "GAMMA"), key=lambda n: body.find(f"<b>{n}</b>"))
        self.assertEqual(order("?s=nama&d=0"), ["ALFA", "BETA", "GAMMA"])
        self.assertEqual(order("?s=nama&d=1"), ["GAMMA", "BETA", "ALFA"])
        self.assertEqual(order("?s=ip&d=0"), ["ALFA", "BETA", "GAMMA"])       # 10.0.0.3 < .20 < .100, bukan urutan teks
        st, body = wsgi("GET", "/nyala?s=nama&d=0")
        self.assertIn('class="srt on" href="/nyala?f=semua&amp;q=&amp;s=nama&amp;d=1"', body)
        st, body = wsgi("GET", "/nyala?s=xyz")
        self.assertEqual(st, 200)

    def test_license_signs(self):
        L.ADMIN_PASS = ""
        lic = {"act": [{"prod": "Windows", "ch": "VOLUME_KMSCLIENT", "kms": "10.3.0.9"}, {"prod": "Office", "ch": "VOLUME_KMSCLIENT", "kms": "127.0.0.2"}],
               "traces": ["SECOH-QAD.exe", "tugas AutoKMS"], "hosts": ["Adobe"]}
        rep(agent_version="1.6", inventory={"win_activated": True, "lic": lic})
        c = next(x for x in L.overview() if x["mac"] == M)
        texts = [t for _, t in c["problems"]]
        self.assertIn("Office aktif lewat KMS palsu di PC sendiri (127.0.0.2)", texts)
        self.assertFalse(any("Windows aktif lewat" in t for t in texts), texts)        # KMS di jaringan lokal dianggap resmi
        self.assertTrue(any(t.startswith("Jejak aktivator bajakan: SECOH-QAD.exe") for t in texts))
        self.assertTrue(any(t.startswith("File hosts memblokir aktivasi Adobe") for t in texts))
        self.setting(kms_resmi="10.3.0.20")
        lic["act"].append({"prod": "Windows", "ch": "VOLUME_KMSCLIENT", "kms": "kms.contoh.net:1688"})
        rep(t=T0 + timedelta(minutes=5), agent_version="1.6", inventory={"win_activated": False, "lic": lic})
        c = next(x for x in L.overview() if x["mac"] == M)
        texts = [t for _, t in c["problems"]]
        self.assertIn("Windows aktif lewat server KMS yang tidak terdaftar resmi (10.3.0.9)", texts)
        self.assertIn("Windows aktif lewat server KMS yang tidak terdaftar resmi (kms.contoh.net:1688)", texts)
        self.assertEqual(L.lic_problems({"lic": {"act": [{"prod": "Windows", "kms": "kms8.msguides.com"}]}}, {})[0][1],
                         "Windows aktif lewat server KMS di internet (kms8.msguides.com)")
        st, body = wsgi("GET", "/keamanan?t=lisensi")
        self.assertIn("Lisensi (1)", body)
        self.assertIn("Windows belum aktif", body)
        self.assertIn("volume KMS", body)

    def test_cpu_history(self):
        L.ADMIN_PASS = ""
        now = L.now_utc()
        top = [{"n": "chrome", "p": 60.5}, {"n": "MsMpEng", "p": 20}]
        for i in range(7, -1, -1):
            rep(t=now - timedelta(minutes=5 * i), boot=now - timedelta(hours=2), agent_version="1.6",
                health={"cpu_pct": 95, "cpu_top": top, "cpu_sec": 300})
        c = next(x for x in L.overview() if x["mac"] == M)
        self.assertTrue(any(t.startswith("CPU tinggi terus: rata-rata 95%") and "chrome" in t for _, t in c["problems"]), c["problems"])
        with L.db() as d:
            self.assertEqual(d.execute("SELECT COUNT(*) AS n FROM events WHERE type='cpu'").fetchone()["n"], 1)
        st, body = wsgi("GET", "/cpu")
        self.assertIn("chrome (60%)", body)
        self.assertIn("95%", body)
        st, body = wsgi("GET", "/pc/" + M)
        self.assertIn("Pemakaian CPU", body)
        self.assertIn("<svg viewBox", body)
        for i in range(1, 8):
            rep(t=now + timedelta(minutes=5 * i), boot=now - timedelta(hours=2), agent_version="1.6", health={"cpu_pct": 10})
        with L.db() as d:
            self.assertNotIn("cpu_hi", L.extra_of(d.execute("SELECT extra FROM computers WHERE mac=?", (M,)).fetchone()))
        rep(t=now + timedelta(minutes=50), agent_version="1.6", health={"cpu_pct": 250})    # nilai aneh dipotong ke 100
        with L.db() as d:
            self.assertEqual(d.execute("SELECT MAX(pct) AS m FROM cpu_samples").fetchone()["m"], 100)

    def test_print_log(self):
        L.ADMIN_PASS = ""
        now = L.now_utc()
        t = int(now.timestamp()) - 600
        jobs = [{"t": t, "u": "ani", "pr": "HP LaserJet", "pg": 3, "c": 2}, {"t": t + 60, "u": "ani", "pr": "Epson L3110", "pg": 1, "c": 1, "col": True},
                {"t": t + 120, "u": "budi", "pr": "HP LaserJet", "pg": 5, "c": 1, "pc": "\\farmasi-02"}]
        rep(t=now, hostname="FARMASI-01", agent_version="1.6", prints=jobs)
        rep(t=now + timedelta(minutes=5), hostname="FARMASI-01", agent_version="1.6", prints=jobs[:1])     # dikirim ulang
        with L.db() as d:
            self.assertEqual(d.execute("SELECT COUNT(*) AS n FROM print_jobs").fetchone()["n"], 3)
        st, body = wsgi("GET", "/cetak")
        self.assertEqual(st, 200)
        self.assertIn("<b>12</b>halaman", body)          # 3x2 + 1 + 5
        self.assertIn("<b>1</b>halaman warna", body)
        self.assertIn("FARMASI-02", body)
        st, body = wsgi("GET", "/cetak.csv")
        self.assertIn("waktu;pc;ruangan;user;printer", body.splitlines()[0])
        self.assertIn("FARMASI-02;FARMASI;budi;HP LaserJet;5;1;5;tidak", body)
        st, body = wsgi("GET", "/pc/" + M)
        self.assertIn("30 hari: 12 halaman", body)       # termasuk dokumen FARMASI-02 lewat printer yang dibagikan PC ini

    def test_qr(self):
        for text in ("x", "http://10.0.0.1:8080/pc/AA-BB-CC-00-00-01", "a" * 150):
            m = L.qr_matrix(text)
            n = len(m)
            self.assertEqual((n - 17) % 4, 0)
            self.assertTrue(all(len(r) == n for r in m))
            self.assertTrue(all(m[i][j] for i in (0, 6) for j in range(7)))   # pola pencari kiri atas
        self.assertIn("<svg", L.qr_svg("abc"))

    def test_pages_and_forms(self):
        L.ADMIN_PASS = ""
        self.hb(inventory={"apps": [{"n": "AnyDesk"}]}, usb=[{"model": "Kingston", "serial": "K1"}],
                tickets=[{"text": "Mouse rusak", "contact": "Ani"}], ping={"gateway": {"ms": 1, "loss": 0}},
                net={"stats": {"rx": 1, "tx": 1, "link_mbps": 100, "pkts_in": 10, "err_in": 0}})
        for p in ("/jaringan", "/keamanan", "/keamanan?t=usb", "/tiket", "/lainnya", "/tindakan", "/laporan", "/peremajaan",
                  "/label", "/label?r=PC", "/pengumuman", "/pengaturan", "/pc/" + M, "/tindakan.csv", "/peremajaan.csv"):
            st, body = wsgi("GET", p)
            self.assertEqual(st, 200, p + body[:300])
        st, body = wsgi("POST", "/tiket", b"kunci=salah&id=1&status=selesai")
        self.assertEqual(st, 403)
        st, _ = wsgi("POST", "/tiket", f"kunci={L.CSRF}&id=1&status=selesai&petugas=Budi".encode())
        self.assertEqual(st, 303)
        with L.db() as c:
            self.assertEqual(c.execute("SELECT status FROM tickets WHERE id=1").fetchone()["status"], "selesai")
        with L.db() as c:   # tiket selesai otomatis masuk catatan tindakan (SKP)
            self.assertEqual(c.execute("SELECT COUNT(*) n FROM actions").fetchone()["n"], 1)

    def test_telegram_off(self):
        self.assertFalse(L.TELEGRAM)
        self.setting(tg_token="123456:" + "a" * 30, tg_chat="1")
        rep(agent_version="1.5", health={"cpu_pct": 1}, tickets=[{"text": "Monitor mati"}])
        self.assertEqual(L._tg_queue, [])            # tidak ada yang diantrekan
        L.check_alerts()                             # tidak menghubungi internet
        L.ADMIN_PASS = ""
        st, body = wsgi("GET", "/pengaturan")
        self.assertNotIn("Telegram", body)
        st, _ = wsgi("POST", "/pengaturan/telegram", f"kunci={L.CSRF}&tg_chat=1".encode())
        self.assertNotEqual(st, 200)

    def test_system_on_hdd(self):
        hdd = {"type": "HDD", "size_gb": 1000}; ssd = {"type": "SSD", "size_gb": 256}
        self.assertTrue(L.system_on_hdd({"disks": [hdd]}))
        self.assertFalse(L.system_on_hdd({"disks": [ssd, hdd]}))     # Windows di SSD, HDD untuk data
        self.assertFalse(L.system_on_hdd({"disks": [ssd]}))
        self.assertFalse(L.system_on_hdd({}))
        self.assertEqual(L.upgrade_hint({"ram_gb": 8, "disks": [ssd, hdd]}), [])

    def test_bedesk_id(self):
        L.ADMIN_PASS = ""
        rep(agent_version="1.6", health={"cpu_pct": 1}, inventory={"bedesk_id": "123456789"})
        rep(mac="AA:BB:CC:00:00:02", agent_version="1.6", health={"cpu_pct": 1}, inventory={"bedesk_id": '1"><script>'})
        st, body = wsgi("GET", "/pc/AA-BB-CC-00-00-01")
        self.assertIn("123 456 789", body)
        self.assertIn('href="bedesk://123456789"', body)
        st, body = wsgi("GET", "/pc/AA-BB-CC-00-00-02")
        self.assertNotIn("bedesk://", body)
        self.assertNotIn('1"><script>', body)
        st, body = wsgi("GET", "/inventaris?q=123+456+789")
        self.assertIn("AA-BB-CC-00-00-01", body)
        self.assertNotIn("AA-BB-CC-00-00-02", body)
        st, body = wsgi("GET", "/inventaris.csv")
        self.assertIn("bedesk_id", body.splitlines()[0])
        self.assertIn("123456789", body)
