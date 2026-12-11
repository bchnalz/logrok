"""Server uji LOG-ROK untuk mengerjakan peta, terpisah dari server aktif.

    python tools/peta/uji_server.py demo.db 8762

Database dibuat dengan tools/simulate.py (jangan pakai database produksi).
POST /__simpan?nama berisi data URL PNG menyimpan tangkapan ke tools/peta/tangkap/tangkap-nama.png,
dipakai untuk merender potongan peta dari konsol browser.

Mengukur kelancaran peta (Chrome headless, kartu grafis asli):
    python tools/simulate.py --pcs 500 --days 1 --db demo500.db
    python tools/peta/uji_server.py demo500.db 8764
    node tools/peta/ukur.mjs "http://127.0.0.1:8764/?uji&prof" PC500      waktu per bagian frame dan jarak antar frame
    node tools/peta/jejak.mjs "http://127.0.0.1:8764/?uji"                  jejak Chrome: berapa sibuk GPU dan thread utama
Pilihan alamat: &prof (pengukur di window.__P), &cap=N (kapasitas petak), &mutu=low|medium|high (mutu pengecilan gambar).
"""
import base64
import re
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

# /?uji&prof: pengukur waktu per bagian frame, hasilnya di window.__P (ms): [hidup, gerak peta, latar, sprite, cahaya+atas, teks, total]
UKUR = [
    (b"budget=3;", b"budget=3;const __t0=performance.now();"),
    (b"if(!still&&cam.z>.45)for(const t of tiles)PETA.gerak(t,dt);", b"const __t1=performance.now();if(!still&&cam.z>.45)for(const t of tiles)PETA.gerak(t,dt);const __t2=performance.now();"),
    (b"'pointer':'grab';draw();", b"'pointer':'grab';const __t3=performance.now();draw();const __t4=performance.now();__P.push([__t1-__t0,__t2-__t1,__D[1]-__D[0],__D[2]-__D[1],__D[3]-__D[2],__t4-__D[3],__t4-__t0]);"),
    (b"function draw(){", b"function draw(){__D[0]=performance.now();"),
    (b"  const it=[];for(const p of pcs)", b"  __D[1]=performance.now();const it=[];for(const p of pcs)"),
    (b"  /* pool 1 siang, pool 2 selalu malam */", b"  __D[2]=performance.now();"),
    (b"  /* teks dan tanda di resolusi layar", b"  __D[3]=performance.now();/* teks dan tanda di resolusi layar"),
]


def profil(body):
    for a, b in UKUR:
        assert body.count(a) == 1, a
        body = body.replace(a, b)
    i = body.rfind(b"<script", 0, body.find(b"function draw(){"))   # skrip utama yang berisi draw()
    i = body.find(b">", i) + 1
    return body[:i] + b"\nwindow.__P=[];const __D=[0,0,0,0];\n" + body[i:]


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
        if "prof" in env.get("QUERY_STRING", ""):
            body = profil(body)
        m = re.search(r"mutu=(low|medium|high)", env.get("QUERY_STRING", ""))
        if m:   # /?uji&mutu=low: mutu pengecilan gambar lain, untuk membandingkan
            body = body.replace(b"cx.imageSmoothingQuality='high'", b"cx.imageSmoothingQuality='" + m.group(1).encode() + b"'")
        m = re.search(r"cap=(\d+)", env.get("QUERY_STRING", ""))
        if m:   # /?uji&cap=N: kapasitas petak lain, untuk membandingkan
            body = re.sub(rb"CAP=\d+,", b"CAP=" + m.group(1).encode() + b",", body, count=1)
        i = body.rfind(b"\n}")
        body = body[:i] + b"\nwindow.__U={pcs:()=>pcs,cam,tiles:()=>tiles,PETA,live,go,at2,goal,setB:v=>budget=v,step,draw,zoomTo,levels,still:()=>still};" + body[i:]
        sr(st["s"], [(k, v) for k, v in st["h"] if k.lower() not in ("content-length", "etag")] + [("Content-Length", str(len(body)))])
        return [body]
    return L.app(env, sr)


make_server("127.0.0.1", int(sys.argv[2]), app, server_class=S, handler_class=Q).serve_forever()
