# Pindah server LOG-ROK dari Windows ke CentOS 9

Server Windows tetap jalan sampai langkah 4. Contoh di bawah memakai `IP-CENTOS` dan akun `root`; ganti sesuai server Anda.

## Sebelum mulai

- CentOS Stream 9 dengan akses sudo dan **IP statis**.
- Semua VLAN klien boleh menjangkau `IP-CENTOS` port TCP 8080.
- Jam server benar: `timedatectl set-timezone Asia/Jakarta`, lalu `timedatectl` harus menampilkan `System clock synchronized: yes`.
- Tentukan alamat untuk agent (langkah 5). Pilih ini **sebelum** memasang agent di banyak PC.

## 1. Bungkus data dari Windows (latihan)

PowerShell Administrator di PC server Windows:

```powershell
cd C:\LOG-ROK\LOG-ROK; powershell -ExecutionPolicy Bypass -File deploy\export-server.ps1
```

```powershell
scp C:\LOG-ROK\LOG-ROK\logrok-migrasi.tar.gz root@IP-CENTOS:/root/
```

## 2. Pasang di CentOS

```bash
cd /root && tar xzf logrok-migrasi.tar.gz && bash LOG-ROK/deploy/install-server.sh
```

Installer menguji program, memasang service, membuka firewalld, lalu menguji server dan backup. Hasil yang diharapkan: `LOG-ROK BERJALAN`.

## 3. Periksa

Buka `http://IP-CENTOS:8080` dari PC klien dan login dengan `admin` serta password lama. Daftar PC harus sama dengan server Windows.
PC akan tampak "Mati" setelah 12 menit karena agent masih melapor ke Windows. Itu wajar.

Restart CentOS sekali, lalu pastikan dashboard hidup lagi sendiri.

## 4. Pindah sungguhan

Di Windows. Perintah ini menghentikan server Windows supaya tidak ada data yang tertinggal:

```powershell
cd C:\LOG-ROK\LOG-ROK; powershell -ExecutionPolicy Bypass -File deploy\export-server.ps1 -Final
```

```powershell
scp C:\LOG-ROK\LOG-ROK\logrok-migrasi.tar.gz root@IP-CENTOS:/root/
```

Di CentOS. Data latihan diganti data terakhir, dan salinan lamanya disimpan di `/var/backups/logrok`:

```bash
cd /root && rm -rf LOG-ROK && tar xzf logrok-migrasi.tar.gz && bash LOG-ROK/deploy/install-server.sh --replace-data
```

## 5. Arahkan agent ke server baru

Token tidak berubah, hanya alamatnya. Pilih salah satu:

| Cara | Cocok bila | Yang dilakukan |
|---|---|---|
| A. Pasang ulang agent | Agent masih sedikit | Ubah `SERVER=http://IP-CENTOS:8080` di `install-agent.bat`, lalu jalankan lagi sebagai administrator di tiap PC |
| B. Pindahkan IP | Agent sudah banyak | Beri PC Windows IP lain, lalu pasang IP lamanya di CentOS. Jangan sampai dua mesin memakai IP yang sama |

Bila ada DNS internal, pakai nama, misalnya `SERVER=http://logrok.rs.local:8080`. Pindah server berikutnya cukup mengubah DNS.

## 6. Beres-beres

Setelah semua PC muncul di server baru, hapus arsip karena berisi token dan password:

```bash
rm -rf /root/LOG-ROK /root/logrok-migrasi.tar.gz
```

Hapus juga `logrok-migrasi.tar.gz` di Windows. Tugas "LOG-ROK Backup" di Windows bisa dilepas dengan `deploy\uninstall-server.ps1`.

## Batal dan kembali ke Windows

```powershell
Enable-ScheduledTask -TaskName 'LOG-ROK Server'; Start-ScheduledTask -TaskName 'LOG-ROK Server'
```

Data yang masuk ke CentOS setelah langkah 4 tidak ikut kembali.

## Perintah harian di CentOS

| Keperluan | Perintah |
|---|---|
| Status | `systemctl status logrok` |
| Log | `journalctl -u logrok -n 50` |
| Restart setelah mengubah `/opt/logrok/config.env` | `systemctl restart logrok` |
| Backup sekarang | `systemctl start logrok-backup` |
| Jadwal backup | `systemctl list-timers logrok-backup.timer` |
| Perbarui program | Extract versi baru, lalu `bash LOG-ROK/deploy/install-server.sh` |
| Terbitkan agent baru | Di Windows jalankan `terbitkan-agent.bat`, lalu salin `rilis\agent.json` ke `/opt/logrok/rilis/agent.json` (tidak perlu restart) |

Kunci penerbit (`kunci\penerbit.pfx`) tidak ikut dipindah. Simpan di PC Windows tempat menerbitkan agent dan di flashdisk, bukan di server.

Bila `LOGROK_PORT` diubah, jalankan ulang installer supaya service dan firewall ikut berubah.
