"""Server uji LOG-ROK untuk mengerjakan peta, terpisah dari server aktif.

    python tools/peta/uji_server.py demo.db 8762

Database dibuat dengan tools/simulate.py (jangan pakai database produksi).
POST /__simpan?nama berisi data URL PNG menyimpan tangkapan ke tools/peta/tangkap/tangkap-nama.png,
dipakai untuk merender potongan peta dari konsol browser.
"""
import base64
import os
import sys
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

os.environ["LOGROK_DB"] = sys.argv[1]
os.environ["LOGROK_OFFLINE_MIN"] = "600"
os.environ.pop("DATABASE_URL", None)
sys.dont_write_bytecode = True
AKAR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AKAR))
from logrok import app as L  # noqa: E402

TANGKAP = Path(__file__).resolve().parent / "tangkap"


class S(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Q(WSGIRequestHandler):
    def log_message(self, *a):
        pass


L.init_db()


def app(env, sr):
    if env["PATH_INFO"] == "/__simpan":
        d = env["wsgi.input"].read(int(env["CONTENT_LENGTH"])).decode()
        TANGKAP.mkdir(exist_ok=True)
        nama = "".join(c for c in env["QUERY_STRING"] if c.isalnum()) or "x"
        (TANGKAP / f"tangkap-{nama}.png").write_bytes(base64.b64decode(d.split(",")[1]))
        sr("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]
    if env["PATH_INFO"] == "/" and "uji" in env.get("QUERY_STRING", ""):
        # /?uji membuka isi skrip Dashboard ke window.__U, untuk diamati dari konsol
        st = {}
        env = {**env, "HTTP_ACCEPT_ENCODING": "", "HTTP_IF_NONE_MATCH": ""}   # isi asli, tanpa gzip dan tanpa 304
        body = b"".join(L.app(env, lambda s, h, *a: st.update(s=s, h=h)))
        i = body.rfind(b"\n}")
        body = body[:i] + b"\nwindow.__U={pcs:()=>pcs,cam,tiles:()=>tiles,PETA,live,go,at2,goal,setB:v=>budget=v};" + body[i:]
        sr(st["s"], [(k, v) for k, v in st["h"] if k.lower() not in ("content-length", "etag")] + [("Content-Length", str(len(body)))])
        return [body]
    return L.app(env, sr)


make_server("127.0.0.1", int(sys.argv[2]), app, server_class=S, handler_class=Q).serve_forever()
