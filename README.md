# 🪨 LOG-ROK — LOG Rekam Operasional Komputer

LOG-ROK merekam setiap PC di kantor (MAC + nama komputer) dan mencatat kapan setiap PC **nyala dan mati**.
PC yang nyala **24 jam atau lebih** diberi tanda, supaya tim bisa memastikan mana yang memang **PC pelayanan**
dan mematikan sisanya. Hasilnya, **listrik lebih hemat**.

Selain itu, LOG-ROK membantu tim **end user support** dengan inventaris dan pemeriksaan kesehatan otomatis:
serial number, RAM/disk, sisa disk C:, antivirus, Windows Update, aktivasi Windows/Office, blue screen, printer,
monitor, dan perubahan IP/MAC.

```
 PC klien (Windows)                         PC server (selalu nyala, LAN)
 ┌────────────────────────┐   HTTP POST     ┌──────────────────────────────┐
 │ LOG-ROK Agent          │ ──────────────► │ LOG-ROK Server (Python)      │
 │ Task Scheduler/SYSTEM  │  ~1 KB / 5 mnt  │  + database SQLite (1 file)  │
 │ startup·heartbeat·shut │                 │  + dashboard web :8080       │
 └────────────────────────┘                 └──────────────┬───────────────┘
                                                           │ browser
                                                    Tim support / admin
```

---

## Isi repo

| Folder / file | Fungsi |
|---|---|
| `logrok/app.py` | Seluruh logika server + halaman web (Python murni, tanpa library tambahan) |
| `logrok/dashboard.html` | Halaman Dashboard: peta lobi dan kemah. Orang dan gerakannya dibuat oleh kode di file ini dan `orang.js` |
| `logrok/orang.js` | Gambar orang dan wajah tiap PC, dipakai Dashboard dan halaman lain |
| `logrok/peta.js` | Peta Dashboard, seluruhnya digambar kode: benda (daftar `BENDA`), cahaya siang dan malam, kunang-kunang, kupu-kupu, burung. Area jalan dan tempat duduk ada di `dashboard.html`, jadi sesuaikan juga kalau memindah benda yang menghalangi jalan |
| `logrok/peta.jpg` | Gambar diam dari peta itu, untuk latar halaman selain Dashboard |
| `logrok/sofia-sans.woff2` | Font Dashboard (Sofia Sans Semi Condensed, lisensi SIL OFL), disimpan lokal supaya tidak perlu internet |
| `run_local.py` | Menjalankan server |
| `backup.py` | Backup database harian + hapus log lama |
| `config.env.example` | Contoh pengaturan (token, password, port, tarif listrik, dll) |
| `deploy/install-server.ps1` | Pasang server di Windows sebagai "service" (Task Scheduler) + firewall + backup |
| `deploy/install-server.sh` | Pasang server di CentOS 9 (systemd + firewalld + backup) |
| `deploy/export-server.ps1` | Bungkus data server Windows untuk dipindah ke Linux, lihat `deploy/MIGRASI-CENTOS9.md` |
| `agent/logrok-agent.ps1` | Agent yang jalan di setiap PC klien |
| `agent/install-agent.bat` / `.ps1` | Pemasang agent (1 PC, atau massal lewat GPO) |
| `tools/simulate.py` | Isi database demo dengan PC palsu untuk mencoba dashboard |
| `tests/` | Uji otomatis (`python -m unittest discover tests`) |

---

## 1. Pasang server (sekali saja)

**Kebutuhan:** 1 PC Windows 10/11 atau Windows Server yang selalu nyala. Spesifikasi kecil sudah cukup
(2 core, RAM 4 GB, disk kosong 5 GB). Untuk 1000 PC, server hanya menerima sekitar 3–4 laporan per detik.

1. **Beri IP tetap** ke PC server, misalnya `192.168.1.10`. Bisa lewat DHCP reservation di router/server DHCP (disarankan),
   atau IP statis di Windows. Agent di semua PC akan mengirim laporan ke IP ini.
2. **Pastikan semua VLAN bisa menjangkau server di port 8080/TCP.** Minta tim jaringan menambahkan aturan di
   router/firewall antar-VLAN: *semua subnet klien → 192.168.1.10 port TCP 8080 diizinkan*.
   Server tidak perlu menjangkau balik ke PC klien.
3. **Pasang Python 3.9 atau lebih baru** dari <https://www.python.org/downloads/windows/>.
   Saat instalasi pilih *Customize installation* lalu centang **Install Python for all users** dan **Add python.exe to PATH**.
   Jangan pakai Python dari Microsoft Store, karena versi itu tidak bisa dijalankan oleh akun SYSTEM.
4. **Salin repo ini** ke misalnya `C:\LOG-ROK` (Download ZIP dari GitHub lalu extract, atau `git clone`).
5. Buka **PowerShell sebagai Administrator** lalu jalankan:
   ```powershell
   cd C:\LOG-ROK
   powershell -ExecutionPolicy Bypass -File deploy\install-server.ps1
   ```
   Skrip ini akan:
   - meminta password dashboard (login `admin`),
   - membuat `config.env` dengan **token acak**. *Catat token ini, karena dipakai saat memasang agent*,
   - membuka port 8080 di Windows Firewall untuk semua jaringan,
   - mendaftarkan tugas **LOG-ROK Server**, yang otomatis jalan saat PC menyala dan restart sendiri bila berhenti,
   - mendaftarkan tugas **LOG-ROK Backup** (jam 01:00 setiap hari),
   - menyalakan server lalu mengujinya.
6. Buka dashboard: `http://192.168.1.10:8080/` lalu login dengan `admin` dan password yang tadi dibuat.

> Mau mencoba dulu tanpa instal apa pun? Jalankan `python tools\simulate.py --pcs 60`, lalu
> `set LOGROK_DB=demo.db` dan `python run_local.py`, kemudian buka `http://localhost:8080`.

---

## 2. Pasang agent di PC klien

### Satu per satu (manual)
1. Salin folder `agent\` ke flashdisk atau shared folder.
2. Edit `install-agent.bat` **sekali** dengan mengisi `SERVER=http://192.168.1.10:8080` dan `TOKEN=<token dari langkah server>`.
3. Di setiap PC: **klik kanan `install-agent.bat` lalu pilih Run as administrator**.
   Di akhir, skrip menguji kiriman dan menampilkan **BERHASIL** bila PC sudah muncul di dashboard.

### Massal (ratusan PC)
- **GPO (domain):** *Computer Configuration → Policies → Windows Settings → Scripts → Startup → PowerShell Scripts*,
  isi `\\server\share\agent\install-agent.ps1` dengan parameter
  `-Server http://192.168.1.10:8080 -Token <token> -Quiet`. Agent terpasang saat PC restart berikutnya.
  Skrip ini aman dijalankan berulang kali dan juga dipakai untuk **update agent**.
- **Tanpa domain:** pakai PsExec, PDQ Deploy, atau tool remote lain untuk menjalankan perintah yang sama sebagai admin.

### Apa yang dipasang di PC klien
- Folder `C:\ProgramData\LOG-ROK` yang hanya bisa dibuka SYSTEM dan Administrator, jadi token tidak terbaca user biasa.
- Empat tugas terjadwal yang berjalan sebagai SYSTEM dan tersembunyi:
  | Tugas | Kapan | Yang dikirim |
  |---|---|---|
  | `LOG-ROK Startup` | PC menyala | "nyala" + inventaris lengkap |
  | `LOG-ROK Heartbeat` | tiap 5 menit | "masih nyala" + CPU/RAM/disk C:/jaringan, inventaris tiap 24 jam |
  | `LOG-ROK Shutdown` | shutdown/restart | "mati" |
  | `LOG-ROK Perintah` | hanya saat petugas mengirim pesan atau restart | hasil perintah |
- Tidak ada jendela atau ikon, dan pengguna tidak perlu melakukan apa pun. Setiap laporan butuh 1–3 detik lalu agent berhenti.
  Agent menunggu acak 0–60 detik sebelum mengirim, supaya 1000 PC tidak melapor bersamaan.

Hapus agent: jalankan `agent\uninstall-agent.ps1` sebagai Administrator.

---

## 3. Cara pakai sehari-hari

1. **Pasang agent di semua PC**, lalu tunggu 1–2 hari kerja.
   **Dashboard** menampilkan setiap PC sebagai satu orang, diperbarui tiap 30 detik. PC menyala ada di lobi, PC mati ada di kemah.
   Makin lama PC biasa menyala, wajahnya makin merah dan geraknya makin pelan: 24 jam sering duduk, 3 hari terduduk lemas, 7 hari tergeletak.
   PC pelayanan tidak pernah lelah. PC yang baru dipasangi agent masuk sendiri lewat gerbang taman, dan peta bertambah satu petak setiap sekitar 70 PC.
   Klik orangnya untuk melihat rincian atau mengubah jenis PC.
2. Buka **Nyala / Mati** dan klik filter **Perlu tindakan**:
   - 🟡 *≥24 jam: pelayanan?* artinya PC belum ditentukan jenisnya. Pilih **Pelayanan** bila memang harus nyala terus
     (loket, IGD, server kecil), atau **PC biasa** bila tidak. Isi catatan, misalnya "Loket 1", lalu klik **Simpan**.
   - 🔴 *≥24 jam: matikan* artinya PC biasa yang lupa dimatikan. Hubungi unitnya.
   - 🟢 *Pelayanan* boleh nyala terus.
3. Kartu **kWh / Rp** menunjukkan pemakaian listrik PC non-pelayanan yang pernah nyala ≥24 jam dalam 7 hari terakhir,
   sebagai gambaran potensi penghematan. Daya dan tarif bisa diatur di `config.env`.
4. **PC Bermasalah** berisi daftar tugas support, diurutkan dari masalah paling penting:
   disk C: hampir penuh, disk rusak (SMART), antivirus mati atau belum update, Windows Update >30 hari,
   Windows/Office belum aktif, blue screen, IP tidak sesuai kunci, RAM penuh, perlu restart.
5. **Inventaris**: data aset lengkap, filter *kandidat upgrade* (RAM <8 GB atau masih HDD), dan **export Excel**.
6. **Detail PC** (klik nama PC): riwayat nyala/mati, riwayat IP, kejadian, inventaris, kondisi terakhir,
   serta tombol **Kunci IP**. Bila PC melapor dengan IP lain, PC itu langsung masuk daftar masalah.
7. **Log Kejadian**: PC baru, nyala, mati, ganti IP, ganti nama, ganti MAC (kartu jaringan diganti), nama ganda.

Kotak **Cari** di kanan atas bisa mencari berdasarkan nama PC, IP, MAC, serial number, user, atau catatan.

### Pesan restart dan restart dari jauh
Buka halaman detail PC, lalu lihat panel **Restart**. Perlu agent versi 1.1 atau lebih baru dan password dashboard.

- **Kirim pesan restart**: kotak pesan muncul di layar PC. PC tidak di-restart otomatis. Boleh untuk semua jenis PC.
  Di Dashboard, klik PC-nya lalu **Ingatkan restart**.
- **Restart dari jauh**: hanya untuk PC berjenis **PC biasa**. Petugas harus mengingatkan pengguna untuk menyimpan dokumen
  dan mencentang konfirmasinya. PC menampilkan peringatan dan hitung mundur 5, 10, atau 15 menit, lalu restart paksa.
- Perintah diambil agent saat heartbeat, jadi mulai dalam sekitar 6 menit. Perintah yang tidak diambil dalam 15 menit kedaluwarsa.
- Petugas bisa membatalkan selama hitung mundur. Bila server tidak bisa dihubungi di akhir hitung mundur, PC tidak di-restart.
- Nama petugas, waktu, dan hasil tercatat di **Log Kejadian** (jenis `perintah`). Nama diisi sendiri karena dashboard memakai satu password bersama.
- Server hanya bisa meminta dua hal ini, bukan menjalankan perintah bebas. Koneksi masih HTTP, jadi pakai hanya di jaringan internal tepercaya.

### Bagaimana "nyala" dan "mati" ditentukan
- **Nyala** dihitung sejak jam boot Windows.
- **Mati** tercatat saat ada laporan shutdown. Bila tidak ada laporan, misalnya karena listrik padam, tombol power ditekan lama,
  sleep, atau kabel LAN dicabut, PC dianggap mati setelah **12 menit tanpa kabar** (`LOGROK_OFFLINE_MIN`).
- **Restart** dikenali dari jam boot yang berubah.
- **Fast Startup** Windows (shutdown yang sebenarnya hibernasi) tetap tercatat benar, karena jam nyala diambil dari laporan pertama.
- PC dikenali dari **MAC**, bukan IP. MAC yang dipakai disimpan sekali di `id.txt`, jadi PC tidak tercatat dua kali
  saat pindah LAN ↔ WiFi. Bila kartu jaringan diganti, riwayatnya dipindahkan otomatis ke MAC baru.

---

## 4. Data yang dikirim agent

| Kapan | Data |
|---|---|
| Setiap laporan | MAC, nama komputer, IP, versi Windows, user yang login, jam boot, versi agent |
| Tiap 5 menit | CPU %, RAM %, sisa disk C:, adapter, LAN/WiFi, subnet, gateway, DNS, DHCP |
| Saat nyala & tiap 24 jam | merek/model, **serial number**, BIOS, CPU, RAM, disk (SSD/HDD, kesehatan), Windows (versi, build, aktivasi), Office (+aktivasi), antivirus (aktif/update), Windows Update terakhir, perlu restart, printer, monitor (merek/serial), jumlah blue screen & mati mendadak 7 hari |

**Tidak pernah dikirim:** isi file, screenshot, riwayat browsing, ketikan, password.
Pengiriman nama user bisa dimatikan dengan memasang agent memakai parameter `-NoUser`.
Semua data hanya mengalir di jaringan internal ke server LOG-ROK, tidak ada yang keluar ke internet.

---

## 5. Pengaturan (`config.env`)

| Kunci | Default | Arti |
|---|---|---|
| `LOGROK_TOKEN` | – | Kunci rahasia agent ↔ server (wajib diganti) |
| `LOGROK_ADMIN_PASS` | kosong | Password dashboard, user `admin` |
| `LOGROK_PORT` | 8080 | Port web |
| `LOGROK_OFFLINE_MIN` | 12 | Menit tanpa kabar sebelum PC dianggap mati (minimal 2× interval heartbeat + 2) |
| `LOGROK_TZ_OFFSET` | 7 | Zona waktu: WIB 7, WITA 8, WIT 9 |
| `LOGROK_WATT` / `LOGROK_TARIF` | 150 / 1444.70 | Untuk perkiraan kWh dan Rupiah |
| `LOGROK_DB` | `logrok.db` | Lokasi file database |
| `LOGROK_BACKUP_DIR` / `LOGROK_BACKUP_KEEP` | `backup\` / 30 | Folder backup dan jumlah backup yang disimpan |
| `LOGROK_KEEP_EVENT_DAYS` / `LOGROK_KEEP_SESSION_DAYS` | 365 / 730 | Umur log sebelum dihapus otomatis |
| `DATABASE_URL` | kosong | Opsional: pakai PostgreSQL. Perlu `pip install "psycopg[binary]"` |

Setelah mengubah `config.env`, restart server: buka *Task Scheduler*, klik kanan **LOG-ROK Server**, pilih **End**, lalu **Run**.

---

## 6. Kapasitas & database

**Database: SQLite (mode WAL), satu file `logrok.db`.**
Alasan memilih SQLite: 1000 PC dengan heartbeat tiap 5 menit hanya menghasilkan sekitar 3–4 tulisan kecil per detik.
Jumlah itu kurang dari 1% kemampuan SQLite. Tidak perlu memasang atau merawat server database terpisah, dan backup cukup menyalin satu file.

Hasil uji beban di repo ini (1000 PC palsu, 50 koneksi bersamaan, satu proses Python):

| Skenario | Kecepatan | Latency p99 | Gagal |
|---|---|---|---|
| 1000 PC nyala bersamaan (laporan + inventaris) | ±370 laporan/detik | ±170 ms | 0 |
| 1000 heartbeat | ±700 laporan/detik | ±140 ms | 0 |

Kebutuhan nyata hanya sekitar 3–4 laporan/detik, jadi kapasitasnya sekitar 100× lebih dari cukup.
Dashboard tetap cepat dengan 1000 PC karena tabelnya ditampilkan per halaman (100 PC per halaman).
Ukuran database kira-kira 50–150 MB per tahun untuk 1000 PC, dan log lama dihapus otomatis oleh `backup.py`.

Kalau suatu saat ingin pindah ke PostgreSQL (misalnya untuk >5000 PC), cukup isi `DATABASE_URL`. Kodenya sudah mendukung.

---

## 7. Backup & pemulihan

- Backup otomatis setiap jam 01:00 ke folder `backup\` (30 file terakhir disimpan), aman walau server sedang jalan.
  Sebaiknya arahkan `LOGROK_BACKUP_DIR` ke disk lain atau ke shared folder.
- **Pulihkan:** hentikan tugas *LOG-ROK Server*, salin file backup menjadi `logrok.db`, lalu jalankan tugas itu lagi.

---

## 8. Masalah umum

| Gejala | Cek |
|---|---|
| Agent "GAGAL kirim" | Dari PC klien, buka `http://IP-server:8080/api/ping` di browser. Kalau tidak terbuka, berarti firewall atau routing antar-VLAN belum dibuka. Cek juga token di `install-agent.bat`. Log agent ada di `C:\ProgramData\LOG-ROK\agent.log` |
| PC tidak pernah tercatat "mati" | Wajar bila PC dimatikan paksa: PC tetap tercatat mati setelah 12 menit tanpa kabar |
| Semua PC tiba-tiba "mati" | Server LOG-ROK mati atau jaringan ke server putus. Cek tugas *LOG-ROK Server* |
| Lisensi Office "?" | Office 365 berlangganan tidak memakai lisensi KMS/MAK, jadi statusnya tidak bisa dibaca |
| Printer jaringan per-user tidak muncul | Agent berjalan sebagai SYSTEM, jadi hanya printer yang terpasang untuk seluruh PC yang terbaca |

Hapus server: `deploy\uninstall-server.ps1` (database dan backup tidak ikut terhapus).
