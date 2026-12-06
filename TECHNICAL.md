# Catatan teknis latihan WhatsApp

Materi INFJ Labs · bantuan AI · untuk fasilitator dan peserta yang ingin detail.

## Aplikasi lokal

Prasyarat: Python 3.10+, tanpa dependensi tambahan. Periksa lewat `python3 --version`; bila belum ada, gunakan [unduhan resmi Python](https://www.python.org/downloads/). Instalasi satu baris macOS/Linux menggunakan `python3` dan akses GitHub HTTPS; tidak membutuhkan Git atau curl. `bootstrap.py --source FOLDER --destination TUJUAN --no-start` memasang paket ZIP/lokal tanpa jaringan. Installer mengizinkan file sumber tertentu saja, menolak destination tidak dikenal, dan mempertahankan `bisnis.json` yang sudah diedit ketika versi yang sama dipasang lagi. Versi berbeda atau source program yang sudah diedit memerlukan folder baru; tidak ada overwrite otomatis.

URL GitHub pada perintah modul memakai commit lengkap 40 karakter. `bootstrap.py` menerima `--repo`, `--revision`, dan opsional `--destination`. Perintah instalasi yang sudah dipin tersedia pada [halaman GitHub paket ini](https://github.com/saturninfj/whatsapp-lab) dan modul INFJ Labs.

Perintah mengambil installer lewat urllib Python, menjalankan sumber dari commit tetap, lalu membuka aplikasi dengan Terminal tetap sebagai masukan interaktif. Jika unduhan gagal, Python berhenti dengan error; tidak membuka aplikasi kosong. Bentuk perintah modul memakai quoting Bash/Zsh. Untuk Windows PowerShell, ganti executable `python3` dengan `py -3`, atau unduh ZIP commit yang ditautkan modul, ekstrak ke folder baru, jalankan `py mulai.py`. Jalur PowerShell belum diuji di Windows pada rilis ini. Aplikasi lokal cross-platform; advanced lab di bawah memakai `fcntl` sehingga membutuhkan POSIX.

`mulai.py` tidak mengimpor konektor atau membuka soket. Isian katalog di `bisnis.json`; `--atur` menyediakan form terminal dan memperbarui tanggal berlaku secara eksplisit selama 30 hari. Katalog di luar masa berlaku mengalihkan ke HUMAN sebelum hitung harga. Parser sengaja terbatas: kuantitas, FAQ harga/isi, ADMIN dan STOP. Ini rule-based, bukan model bahasa.

Catatan lokal disimpan di `.latihan/state.json`. Gunakan satu proses interaktif per folder. `BOT`, `HUMAN`, `STOP` adalah kendali percakapan, berbeda dari status draft `BUTUH_ADMIN`. Perintah `/baru` membuat ID kasus fiktif baru tanpa menghapus state lama atau me-reset opt-out. Dalam layanan nyata, pelanggan yang sama harus tetap terikat state STOP dan tidak boleh dialihkan ke ID baru untuk menghindari opt-out.

Tidak ada daemon, scheduler, listener publik, pengiriman WhatsApp, model AI, atau jaminan uptime. Agar layanan nyata membantu 24 jam, runtime/host, koneksi, provider yang diizinkan, pengawasan, dan operator harus tersedia serta diuji.

## Sambungan WhatsApp nyata

Paket `tools/waha-lab/` adalah advanced lab existing yang dipisahkan dari aplikasi pemula. Ia mengirim pesan nyata melalui WAHA NOWEB milik sendiri dan membutuhkan Python 3.11+ pada macOS/Linux, sesi WORKING, `websocket-client`, dan credential dari penyimpanan privat. WAHA adalah jalur unofficial; sesi dapat terputus dan akun dapat dibatasi. Jangan memakai nomor utama/pelanggan atau membuat sambungan baru hanya untuk meniru video.

Sumber paket ini identik dengan portable lab sebelumnya kecuali letak folder. `K01.json` pada advanced lab sengaja terpisah dan terikat skenario Hemat Rp30.000/minimum10; `bisnis.json` aplikasi pemula tidak mengubahnya. Harga advanced lab valid 1–31 Desember2026 dan parser tanggalnya memakai 10 Desember2026/Tebet. Fasilitator perlu mereview sumber serta kasus sebelum digunakan di tanggal lain; mengubah nama/harga saja tidak menjadikan adapter siap untuk semua usaha.

Urutan fasilitator:

1. Baca `tools/waha-lab/README.md`, review versi/engine, satu akun dan chat diri sendiri. Jangan menampilkan rahasia atau QR dalam rekaman.
2. Buat environment terpisah, pasang dependensi, jalankan fixture:

```sh
cd tools/waha-lab
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest -v test_selfchat_runner test_waha_case
```

3. Sediakan `WAHA_API_KEY` secara privat melalui secret manager/environment; jangan menaruh nilainya di kode, rekaman, Git atau command history. Base URL default `http://127.0.0.1:3001`, sesi `default`. Jika konfigurasi berbeda, review README/source dulu.
4. Jalankan persiapan tanpa kirim:

```sh
.venv/bin/python selfchat_runner.py --root ./hasil-latihan --run-id LATIHAN-MILIK-SENDIRI
```

5. Setelah binding akun/chat sendiri dan izin tes diverifikasi, `--run` pada perintah yang sama mengirim skenario sekali. Langkah ini **bukan** dilakukan oleh installer pemula:

```sh
.venv/bin/python selfchat_runner.py --root ./hasil-latihan --run-id LATIHAN-MILIK-SENDIRI --run
```

Runner memeriksa profil akun terhadap identitas sesi, menerima event WebSocket, mengikat event ke ID/body yang dikirim, mencegah output ASISTEN menjadi input baru, mengubah satu draft20→25, lalu menguji HUMAN dan STOP pada kasus berbeda. Peran penguji dan operator dijalankan skrip. Itu belum membuktikan pelanggan dari akun kedua atau operator manusia.

HTTP sukses dan event echo belum membuktikan pesan sampai. Periksa status ACK serta perangkat penerima yang berwenang. `SUBMITTING`/`UNCERTAIN` memerlukan rekonsiliasi sebelum kirim ulang; jangan menghapus claim atau mengganti run-id untuk menghindarinya. Tidak ada retry otomatis, session relink, perubahan subscriber, atau reset STOP.

Folder `hasil-latihan/private/`, DB dan kunci privat tidak boleh masuk Git. File penerimaan dan jurnal memuat batas bukti; jangan mengganti label simulasi menjadi layanan live hanya karena fixture lulus. Advanced lab belum menyediakan inbox operator pelanggan, connector LLM produksi, ataupun hosting 24 jam.

## Verifikasi

```sh
python3 -B -m unittest -v test_starter
```

Tes memeriksa revisi draft yang sama, STOP bertahan setelah serialisasi, HUMAN diam, sumber kedaluwarsa, katalog edit, bootstrap path dengan spasi, instalasi ulang mempertahankan katalog, penolakan overwrite folder/program, serta entrypoint lokal tanpa akses jaringan. Tes advanced lab berada di foldernya sendiri.

Dokumentasi WAHA primer: [pengenalan](https://waha.devlike.pro/docs/overview/introduction/), [sessions](https://waha.devlike.pro/docs/how-to/sessions/), [send messages](https://waha.devlike.pro/docs/how-to/send-messages/), [events](https://waha.devlike.pro/docs/how-to/events/). Cocokkan versi instalasi sebelum praktik.
