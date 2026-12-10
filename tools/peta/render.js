// Tempel di konsol browser pada Dashboard server uji (tools/peta/uji_server.py) untuk menyimpan potongan peta
// berikut lapisan cahayanya ke tools/peta/tangkap/tangkap-<nama>.png. x0, w dalam piksel peta (PETA.W lebar penuh).
async function rekam(nama, x0 = 0, w = PETA.W) {
  const Z = await PETA.siap(), o = document.createElement('canvas'); o.width = w * 2; o.height = PETA.H * 2;
  const c = o.getContext('2d'), k = Z.cahaya.width / PETA.W;
  c.drawImage(Z.peta(2), x0 * 2, 0, w * 2, PETA.H * 2, 0, 0, w * 2, PETA.H * 2);
  c.globalCompositeOperation = 'multiply'; c.drawImage(Z.cahaya, x0 * k, 0, w * k, Z.cahaya.height, 0, 0, w * 2, PETA.H * 2);
  await fetch('/__simpan?' + nama, { method: 'POST', body: o.toDataURL('image/png') }); return 'ok';
}
// Periksa semua tempat (slot) bisa dicapai dari satu sel jalan; mengembalikan daftar slot yang tidak terjangkau.
function cekJalan(mulaiX, mulaiY) {
  const W = Math.ceil(PETA.W / 8), ok = (i, j) => i >= 0 && j >= 0 && i < W && j < 80 && PETA.lewat(i * 8 + 4, j * 8 + 4);
  const s = [Math.floor(mulaiX / 8), Math.floor(mulaiY / 8)], lihat = new Uint8Array(W * 80), q = [s]; lihat[s[1] * W + s[0]] = 1;
  while (q.length) { const [i, j] = q.shift(); for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const I = i + a, J = j + b; if (ok(I, J) && !lihat[J * W + I]) { lihat[J * W + I] = 1; q.push([I, J]) } } }
  return PETA.TEMPAT.filter(t => !lihat[Math.floor(t[6] / 8) * W + Math.floor(t[5] / 8)]).map(t => t[0] + ':' + t[1]);
}
