#!/usr/bin/env python3
"""
Menjalankan server LOG-ROK di PC yang selalu nyala (Windows / Linux).

    python run_local.py            -> port 8080
    python run_local.py 9000       -> port lain

Pengaturan (token, password, dll) dibaca dari file config.env di folder ini
(lihat config.env.example) atau dari environment variable.
"""
import os
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

HERE = os.path.dirname(os.path.abspath(__file__))


def load_env(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env(os.path.join(HERE, "config.env"))
sys.path.insert(0, HERE)
from logrok.app import APP, APP_LONG, VERSION, ADMIN_PASS, DB_PATH, PG_URL, TOKEN, app, init_db, watch_server  # noqa: E402


class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    request_queue_size = 256   # antre koneksi saat banyak PC lapor bersamaan (pagi hari)


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("LOGROK_PORT", "8080"))
    init_db()
    if TOKEN == "ganti-token-ini":
        print("PERINGATAN: LOGROK_TOKEN masih default. Ganti di config.env sebelum dipakai sungguhan.")
    if not ADMIN_PASS:
        print("PERINGATAN: dashboard tanpa password. Isi LOGROK_ADMIN_PASS di config.env.")
    print(f"{APP} v{VERSION} ({APP_LONG})")
    print(f"Database : {'Postgres' if PG_URL else DB_PATH}")
    print(f"Dashboard: http://<IP-server>:{port}/   (Ctrl+C untuk berhenti)")
    watch_server()
    httpd = make_server("0.0.0.0", port, app, server_class=ThreadingWSGIServer, handler_class=QuietHandler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
