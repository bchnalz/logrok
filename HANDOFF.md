# Serah terima: peta Dashboard LOG-ROK

Catatan untuk agen berikutnya yang melanjutkan pekerjaan peta di PC ini. Diperbarui 10 Desember 2026.

## Aturan

- **Jangan menyentuh server aktif** di `C:\LOG-ROK\LOG-ROK`. Membacanya boleh, mengubahnya tidak.
- **Jangan membuka atau menampilkan `config.env`** atau database aslinya, di mana pun.
- **Pemasangan hanya lewat `C:\LOG-ROK\versi-perluasan\pasang.ps1`**, dan pengguna sendiri yang menjalankannya sebagai administrator:
  ```powershell
  Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File C:\LOG-ROK\versi-perluasan\pasang.ps1'
  ```
  Skrip ini:
  - mencadangkan `app.py`, `dashboard.html`, dan `peta.js` lama ke `C:\LOG-ROK\program-sebelum-perluasan-2026-12-09`;
  - menghentikan task `LOG-ROK Server`;
  - menyalin `app.py`, `dashboard.html`, `peta.js`, `jalur1.webp`, dan `jalur2.webp` dari `versi-perluasan\logrok\`;
  - lalu menyalakan server lagi dan menunggu `/api/ping`.

  Berkas lain tidak ikut tersalin. Kalau berkas baru perlu dipasang, tambahkan ke daftar `$file`.
- **Alur kerja:**
  1. Edit di folder ini.
  2. Uji di server uji.
  3. Salin berkas ke `C:\LOG-ROK\versi-perluasan\logrok\`.
  4. Minta pengguna menjalankan `pasang.ps1`.
  5. Cek hasilnya:
     - Bandingkan berkas server aktif dengan paket memakai `cmp`.
     - Pastikan `curl http://127.0.0.1:8080/api/ping` menjawab 200.
     - Pastikan `peta.js` yang dikirim server sama dengan paket.

  Halaman lain sekarang dialihkan ke `/login` (app.py v1.9), jadi Dashboard aktif hanya bisa dilihat setelah login.
- **Git:**
  - Folder ini bukan repo git sendiri. Ia hanya folder untracked di dalam repo `C:\Users\netrsudsda\dev`, yang remote-nya `it-support-app`. Jangan commit di sana.
  - Repo LOG-ROK ada di `https://github.com/bchnalz/logrok`, cabang `main`.
  - Untuk push: clone repo itu ke folder sementara, salin isi folder ini ke clone tanpa `config.env`, `*.db` dan `__pycache__`, lalu commit dan push dari clone.
- **Berbagi berkas:** `app.py` dan `dashboard.html` juga diubah oleh sesi lain ("Logrok"). Pakai edit kecil yang terarah, jangan menulis ulang seluruh berkas.

## Server uji dan alat (`tools/peta/`)

- **Buat database demo:**
  ```
  python tools/simulate.py --pcs 60 --days 7 --db demo.db
  ```
  Kalau semua PC tampak mati, data demonya sudah basi. Buat ulang dengan perintah yang sama.
- **`uji_server.py`:**
  ```
  python tools/peta/uji_server.py demo.db 8762
  ```
  Server uji di http://127.0.0.1:8762/. `POST /__simpan?nama` menyimpan PNG ke `tools/peta/tangkap/`.
- **`render.js`:** tempel di konsol browser pada server uji.
  - `rekam('nama', x0, w)` merender potongan peta beserta cahayanya.
  - `cekJalan(x, y)` mendaftar tempat (slot) yang tidak bisa dicapai dari titik jalan (x, y).
- **`gridsheet.py`:** memotong ilustrasi acuan menjadi lembar bergaris koordinat peta, untuk menjiplak bentuk ke kode.
- **`banding.py`:** menempel acuan dan hasil render berdampingan.
- **Panel browser aplikasi:** transisi CSS membeku di sana, jadi animasi seperti kabut atau pintu tidak bisa dinilai dari situ.
- **Tes:** jalankan `python -B -m unittest discover -s tests` (57 tes) setiap kali selesai mengubah sesuatu.

## Cara kerja `logrok/peta.js`

Seluruh peta digambar lewat kode Canvas 2D di dalam IIFE `PETA`, tanpa aset dari internet. Gambar statis dibuat sekali di `gambar()`; efek bergerak digambar per frame di `bawah()` (di bawah orang) dan `atas()` (di atas orang).

### Koordinat internal

Satu satuan sama dengan satu piksel peta. Peta disimpan 2x untuk zoom.

| Bagian | x internal | Isi |
|---|---|---|
| Jalur 0 | `-L0 .. 0` (L0=468) | Minimarket, salon, barbershop. Ditulis dalam koordinat lokal 0..L0 lewat `U(x)=x-L0`. |
| Jalur kiri | `0 .. L1` (L1=312) | Kafe, gym, sasana (`dasar1`). |
| Peta lama | `L1 .. L1+OW` (OW=1496) | Lobi pool 1, sungai, pool 2 lama. Digeser lewat `X(x)=x+L1`. |
| Jalur kanan | `TX .. WB` (TX=L1+OW, L2=424) | Air terjun, danau, pondok (`dasar2`). |
| Jalur 3 | `WB .. WR` (L3=500) | Rumah pohon dan gedung Kopdes. Koordinat lokal lewat `V3(x)=WB+x`. |

Ekspor ke Dashboard digeser +L0, sehingga dari luar x mulai di 0 dan `PETA.W` = WR+L0 = 3200.

### Bagian penting

- **`lewat(x,y)`** menentukan petak jalan (8 px) per bagian:
  - jalur 0: `lewat0`;
  - jalur kiri: `NAV1`;
  - jalur kanan: `NAV2`;
  - jalur 3: `lewat3`, yang juga mencakup 100 px terakhir pool 2 untuk sambungan jalannya;
  - koridor sungai: `KORIDOR`.

  Orang hanya berjalan di petak yang `lewat`. Isi toko sengaja dibatasi ke lorong.
- **`TEMPAT`** berisi tempat kegiatan, dibuat dengan `T(kind, grup, pool, x, y, arah, berdiri, ax, ay)`. `ax,ay` adalah titik datang di jalan. Dashboard memilih jenis kegiatan di `plan()` (`dashboard.html`), dengan durasi di `DUR`, label di `DOING`, dan gambar orangnya di `man()`.
- **`BARU`** berisi benda statis jalur baru, yaitu `[jenis, x, y, ...]` yang digambar oleh `D[jenis]`. Benda diurutkan menurut y. Jenis yang ada di `TINGGI` mendapat siluet, sehingga menutupi orang di belakangnya.
- **Gambar per jalur:**
  - Setiap jalur punya `dasarN()` untuk rumput, paving, jalan, dan tajuk hutan.
  - Bangunannya juga fungsi `D`: `minimarket`, `salon`, `barber`, `kafe`, `kopdes`, `rumahPohon`.
  - Kopdes dan rumah pohon memakai proyeksi isometrik `iso(ox,oy)(a,b,z)`, seperti pondok di pool 2.
- **Cahaya:**
  - `lapisCahaya` dan `cahayaJalur` dikalikan (multiply) ke peta, ditambah titik terang `sinarB` di mode lighter.
  - Pool 1 terang keemasan, pool 2 dan jalur 3 malam.
  - Setiap jalur punya fungsi cahayanya sendiri: `cahaya0`, `cahaya3`.
  - Awan menutupi cahaya bulan lewat `AWAN`, `bulanTipis`, dan `awanDi`.
- **Pintu:**
  - `PINTU` dan `pintuGeser` (di `bawah`) membuat pintu kaca membuka saat orang mendekat.
  - `KUSEN` dan `kusen()` (di `atas`) menggambar ulang dinding di atas ambang pintu di atas badan orang, sehingga orang tampak lewat di bawah kusen.
- **Lebar kanvas:** kalau menambah jalur baru, semua tempat yang memakai lebar kanvas (`WR+L0`) ikut diubah: `gambar`, `geser`, `siap` (`kecil`), `atas` (`q`), `latar`, `bulanTipis`, dan nilai `W` yang diekspor.

## Pekerjaan tertunda

1. **Orang di Kopdes:** belum ada yang masuk ke gedung. Pengguna ingin melihat kecocokannya di peta dulu, dan atapnya sengaja tetap terlihat.

## Selesai 10 Desember 2026 (sudah di paket, menunggu `pasang.ps1`)

- **Glitch gerakan** (`dashboard.html`): orang tidak lagi melompat ke tujuan saat kelelahan di tengah jalan, tidak berjalan lurus dari tujuan yang ditinggal saat pindah pool, menuju petak jalan terdekat dulu dari tempat di luar jalan, tidak mundur sesaat di awal/akhir jalur, dan arah badan memakai histeresis.
- **Dek rumah pohon** (`peta.js`): `DUDUK3` menyebar tiga tempat ke kiri, tengah, kanan dek dengan bangku tunggul; `DEK3` berbentuk L menghindari pondok dan batang.
- **Awan pool 1** (`peta.js`): `AWANS`/`awanSiang`, bayangan kebiruan hanyut di Online World, memudar sebelum sungai, dan meredupkan `Z.siang`.
- **Alat uji:** buka `http://127.0.0.1:8762/?uji` untuk mendapat `window.__U` (`pcs()`, `live`, `at2`, `cam`, `goal`, `setB`), berguna untuk menyimulasikan gerakan tanpa bergantung pada rAF panel.

## Sprite tokoh (11 Desember 2026, sudah di paket dan dipasang pengguna)

- Dipakai sprite tokoh 16x24 dari game `bchnalz/sudah-dicoba-restart` (v1, cadangan asli di `logrok/simpan-sprite/v1-tokoh-sudah-dicoba-restart/`). Mesinnya di `orang.js` (`TK`): `person`, `pose`, `lying`, `bagV`, `faceUrl`. Digambar 1,25x.
- Koreksi pengguna: tidak ada jilbab dulu (st 0-2 memakai sanggul atau pendek; rambut panjang juga ditiadakan karena kurang rapi), kulit hanya nada terang (`KULIT`), yang tidur di pool 2 dan pondok memakai sleeping bag mumi sungguhan (`kantong`: tudung melingkari wajah, jahitan, ritsleting, ujung membulat; tegak = kantong yang sama diputar).
- Versi mungil (Bantu-bantu) ditolak; tetap disimpan di `logrok/simpan-sprite/v2-mungil-bantu-bantu/`.
- Untuk memasang: `orang.js` harus ditambahkan ke `$file` di `pasang.ps1` (pengguna yang menjalankan).

## Audit, PWA, tombol, akun petugas (11 Desember 2026)

Rincian di `AUDIT.md`. Ringkas:
- `app.py`: cache aset + ETag + gzip (`static()`, `_asset_entry`), CSP/Referrer-Policy di `_resp`, semua POST wajib same-origin, galat 500 tanpa rincian, `PWA_HEAD` di `page()`/`render_login()`.
- Akun: tabel `users`, `user_log`; `make_session(rem, user=)` (admin tetap 3 bagian, akun 5 bagian dengan versi hash password), `valid_session` mengembalikan dict pengguna, `_req.user`/`me()`, `officer_name()` di 4 tempat petugas, `lock_officer()` di `page()`, log POST lewat pembungkus `start_response` di `app()`, halaman `/pengguna` dan `/akun` (`users_page`).
- Tombol: blok CSS "tombol bergaya lencana piksel" di `app.py` dan `dashboard.html` (dashboard hanya `.btn` dan `.x`). Warna lewat `--tb`/`--tt`; kelas `go`, `red`, `grn`, `biru`.
- `dashboard.html`: kanvas 30 fps saat diam (`moving`).
- File baru di `logrok/`: `manifest.webmanifest`, `sw.js`, `ikon-192.png`, `ikon-512.png`, `ikon-maskable-512.png` (sudah ditambahkan ke `$file` di `pasang.ps1`).
- `tools/peta/uji_server.py`: `/?uji` mematikan gzip/ETag supaya bisa menyisipkan skrip.
- Uji dengan login: `LOGROK_ADMIN_PASS=... python tools/peta/uji_server.py salinan.db 8763` (pakai salinan, karena tabel akun ikut dibuat).
- Service worker tidak bisa didaftarkan di panel browser aplikasi; perlu dicek di Chrome. PWA di HP butuh HTTPS.

## Putaran 2 (11 Desember 2026)

- Menu utama (dashboard dan halaman lain) bergaya lencana; pil yang bergeser (`#pil`, view-transition `pil`) dihapus. Halaman aktif = lencana emas.
- Semua `<details>` beranimasi lewat `::details-content` + `interpolate-size`; daftar Paling capek melipat dengan transisi tinggi.
- Kabut muat (`#tirai`) sekarang `position:fixed` z-index 60 menutup seluruh layar; di tengahnya papan LOGROK tanpa tiang (`PETA.papan(FAM,true)`), muncul membesar memantul (`masuk`), pergi mengecil dengan ancang-ancang (`keluar`). `angkat()` menunggu papan terlihat minimal 0,9 detik.
- Keputusan tim: PC pelayanan ikut lelah (`tired` di `orang.js` tanpa pengecualian); "matikan" tetap hanya untuk PC biasa.
- Zoom (+, -, Semua, roda, cubit, tombol +/-/0) dan peta kecil dihapus; roda tetikus menggeser peta. Zoom tetap: `z1()` (desktop) atau 1 (HP).
- Label status: Nyala/Mati -> Online/Offline (menu, judul, lencana status, panel, tooltip).
- Awan lebih cepat: `AV` 7 -> 18 di `peta.js`.

## Putaran 3 (11 Desember 2026)

- Online / Offline: urutan bawaan `uptime` menurun; halaman PC punya tombol Kembali (`BALIK_JS`, sessionStorage `logrok-balik`); lampu `.st.on` berkedip (`@keyframes led`, mati bila Diam).
- Agent: tombol Centang semua / Kosongkan.
- Internet: pengaturan `inet` (Pengaturan → Cek internet), `inet_target()`, ikut dikirim ke agent lewat `agent_cfg` ping; `map_data` memberi `inet` dan per PC `net` [ms, loss]; kartu PC dashboard menampilkan lencana `.net` (`netBadge`).
- Dashboard: Paling capek di kanan; kartu PC masuk dari kiri dan mendorongnya (`card()`, kelas `muncul`/`pergi`); tidak ada lagi posisi `kiri`. Klik hasil cari selalu membuka kartu.
- Papan LOGROK di peta bisa diklik (`onPapan`, `kisah()`): papan cerita #kisah dengan animasi `masuk`/`keluar` dan bayangan melayang. Teksnya ditulis Claude (ada keterangan penulis); tanggal build pertama 7 Desember 2026 diambil dari tanggal folder `C:\LOG-ROK\LOG-ROK` dan `cadangan-v1.0`.

## Pratinjau

Tangkapan hasil tiap tahap ada di `C:\Users\netrsudsda\dev\logrok\contoh-sprite\`, misalnya `jalur-kopdes-koreksi.png`, `peta-penuh-jalur0.png`, dan `pintu-geser.png`.
