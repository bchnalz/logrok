# Audit LOG-ROK (11 Desember 2026)

Cakupan: `logrok/app.py` (server WSGI), `logrok/dashboard.html` (peta kanvas), aset statis. Diukur pada `demo.db` (60 PC).

## Keamanan

| Temuan | Status |
|---|---|
| Query SQL memakai parameter `?`; f-string hanya untuk nama tabel/skema dari konstanta internal | Aman, tidak diubah |
| Keluaran HTML di-escape (`e()`, `esc()`) | Aman |
| Login dibatasi: 5 kali salah dikunci 30 detik, berlipat sampai 15 menit | Aman |
| `POST /role` tidak memakai kunci formulir (CSRF) | **Diperbaiki**: semua POST setelah login wajib dari halaman LOG-ROK sendiri (cek header `Origin`) |
| Galat 500 menampilkan isi exception ke browser | **Diperbaiki**: browser hanya melihat kode rujukan; rinciannya ke log server (stderr) |
| Tidak ada Content-Security-Policy dan Referrer-Policy | **Diperbaiki**: CSP `default-src 'self'` (+ inline yang memang dipakai), `frame-ancestors 'self'`, `Referrer-Policy: same-origin` |
| Satu password admin dipakai bersama, nama petugas diketik bebas | **Diperbaiki**: akun per petugas (lihat di bawah) |
| Basic auth masih diterima | Dibiarkan untuk skrip; sekarang juga menerima `nama:password` akun petugas |
| Dashboard tanpa `LOGROK_ADMIN_PASS` tidak punya login sama sekali | Rekomendasi: selalu isi password di `config.env` |
| HTTP biasa (tanpa TLS): password dan cookie lewat jaringan tanpa enkripsi | Rekomendasi: pasang HTTPS (reverse proxy atau sertifikat internal). PWA di HP juga butuh HTTPS |
| `TOKEN` bawaan | Sudah ada peringatan di `run_local.py`; pastikan diganti |

## Akun petugas dan log aktivitas

- Tabel baru `users` dan `user_log` (dibuat otomatis saat server mulai).
- Password akun disimpan sebagai PBKDF2-SHA256 200.000 putaran dengan salt acak; minimal 8 karakter.
- Halaman **Lainnya → Akun petugas** (`/pengguna`, khusus admin): buat akun, ubah nama/peran, reset password, aktif/nonaktif, dan log aktivitas per pengguna.
- **Akun saya** (`/akun`): petugas mengganti password sendiri.
- Login: isi *Nama pengguna* + password. Kosong atau `admin` = password dashboard lama (tetap berfungsi).
- Petugas yang login dengan akunnya: kolom "Nama petugas" di perintah, tindakan, tiket, dan pengumuman otomatis terisi namanya dan terkunci; server juga memaksa nama dari akun, bukan dari isian formulir.
- Tercatat di log: masuk, keluar, gagal masuk, dan setiap formulir yang berhasil disimpan (isi formulir tanpa password/kunci).
- Ganti password atau nonaktifkan akun = semua sesi akun itu langsung tidak berlaku.

## Performa

| Temuan | Perbaikan |
|---|---|
| JS/gambar statis dikirim `no-store` dan diunduh ulang tiap buka halaman (peta.js 140 KB) | Cache di memori + ETag (304 bila tidak berubah) + gzip (peta.js jadi ~57 KB) |
| Halaman HTML dan JSON tidak dikompres | gzip untuk teks > 1,4 KB bila browser mendukung |
| Kanvas peta menggambar 60 fps terus-menerus walau diam | 30 fps saat hanya animasi latar; tetap 60 fps saat digeser/ada yang bergerak |
| Waktu render halaman 9-18 ms, `/api/peta` 28 KB tiap 30 detik | Wajar, tidak diubah |

## PWA dan tampilan HP

- `manifest.webmanifest`, `sw.js`, ikon 192/512/maskable. Service worker hanya menyimpan aset statis; halaman dan data tidak disimpan di HP (privasi), saat server tak terjangkau muncul halaman "Server LOG-ROK tidak terjangkau".
- Pasang ke layar utama HP hanya bisa lewat **HTTPS** (atau localhost). Lewat `http://IP:8080` halaman tetap bisa dibuka di HP, tetapi tidak bisa di-install.
- Lebar 375 px diperiksa: dashboard dan halaman daftar tanpa geser ke samping.

## Tombol

Semua tombol memakai gaya lencana piksel (garis luar gelap mengikuti sudut, separuh atas terang, kilap dan titik di atas, pita gelap bawah). Diarahkan: lebih terang. Ditekan: pita bawah hilang, tepi atas gelap, tulisan turun 2 px. Warna: emas (utama/aktif), merah (bahaya), hijau, biru, abu (biasa).

## Pengujian

`python -B -m unittest discover -s tests`: 60 tes (3 baru: akun petugas, POST dari situs lain ditolak, ETag/gzip/PWA).
