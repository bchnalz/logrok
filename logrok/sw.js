/* LOG-ROK service worker.
   - File tampilan (font, skrip, gambar) disimpan di HP supaya aplikasi cepat terbuka; diperbarui diam-diam di latar.
   - Halaman dan data PC TIDAK disimpan di perangkat (data internal RS); bila server tidak terjangkau tampil halaman pemberitahuan. */
const CACHE = 'logrok-v1';
const STATIC = ['/sofia-sans.woff2', '/orang.js', '/peta.js', '/peta.jpg', '/jalur1.webp', '/jalur2.webp', '/ikon-192.png', '/ikon-512.png'];
const OFFLINE = `<!DOCTYPE html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#10141f"><title>Tidak terhubung · LOG-ROK</title>
<style>body{margin:0;min-height:100dvh;display:grid;place-items:center;background:#10141f;color:#f2f3f7;font:16px/1.5 system-ui,sans-serif;text-align:center;padding:24px;box-sizing:border-box}
img{width:96px;height:96px;image-rendering:pixelated}h1{font-size:22px;margin:16px 0 6px}p{color:#b3bdd2;margin:0 0 18px}
button{font:inherit;font-weight:700;color:#2a1c04;background:#f2b51e;border:0;padding:10px 18px;box-shadow:inset 0 0 0 2px #14121c,inset 0 -5px 0 rgb(0 0 0/.22);cursor:pointer}</style></head>
<body><div><img src="/ikon-192.png" alt=""><h1>Server LOG-ROK tidak terjangkau</h1><p>Pastikan HP tersambung ke jaringan rumah sakit, lalu coba lagi.</p>
<button onclick="location.reload()">Coba lagi</button></div></body></html>`;

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.allSettled(STATIC.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== CACHE).map(n => caches.delete(n)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (STATIC.includes(u.pathname)) {   // pakai salinan dulu, perbarui di latar
    e.respondWith(caches.open(CACHE).then(async c => {
      const hit = await c.match(r);
      const net = fetch(r).then(res => { if (res.ok) c.put(r, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    }));
    return;
  }
  if (r.mode === 'navigate') {   // halaman: selalu dari server; bila gagal, pemberitahuan
    e.respondWith(fetch(r).catch(() => new Response(OFFLINE, {headers: {'Content-Type': 'text/html; charset=utf-8'}})));
  }
});
