"""Uji logika inti LOG-ROK:  python -m unittest discover tests"""
import io
import json
import os
import sys
import tempfile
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

    def test_http_token_and_pages(self):
        body = json.dumps({"event": "startup", "mac": "AA-BB-CC-00-00-05", "hostname": "X"}).encode()
        self.assertEqual(wsgi("POST", "/api/report", body, {"HTTP_X_TOKEN": "salah"})[0], 401)
        st, out = wsgi("POST", "/api/report", body, {"HTTP_X_TOKEN": "rahasia"})
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(out)["need_inventory"])
        self.assertEqual(wsgi("POST", "/api/report", b"{bad", {"HTTP_X_TOKEN": "rahasia"})[0], 400)
        for p in ("/", "/?f=tindakan&p=2", "/masalah", "/inventaris", "/log", "/pc/AA-BB-CC-00-00-05", "/export.csv", "/inventaris.csv"):
            st, out = wsgi("GET", p)
            self.assertEqual(st, 200, p)
            self.assertNotIn("Error:", out)

    def test_cleanup(self):
        rep(event="startup", boot=T0 - timedelta(days=800), t=T0 - timedelta(days=800))
        rep(event="shutdown", t=T0 - timedelta(days=800) + timedelta(hours=1))
        n_ev, n_sess, _ = L.cleanup()
        self.assertGreater(n_ev, 0)
        self.assertEqual(n_sess, 1)


if __name__ == "__main__":
    unittest.main()
