# whatsapp-lab

**Baru (7 Des 2026): [Admin AI WhatsApp](admin-ai/README.md)** — LLM jadi otak admin (contoh Kantin Rafi fiktif): second brain dari chat admin, stok hidup `#stok`, 4 alat, pengaman STOP/ADMIN/harga dijaga kode, 20 kasus uji, adapter WAHA.

Di bawah ini latihan lama berbasis aturan (tanpa LLM), tetap disimpan.

---

# Latihan sebelum WhatsApp dibantu AI

Materi INFJ Labs · disusun dengan bantuan AI.

Bayangin lo punya catatan kecil berisi menu dan harga. Latihan ini membaca catatan itu, membantu menghitung pesanan, lalu berhenti kalau pembeli minta admin.

**Ini latihan di laptop.** Belum tersambung ke WhatsApp, belum memakai model AI, dan belum berjalan 24 jam. Lo bisa belajar alurnya tanpa mengisi akun atau mengirim pesan ke siapa pun. Bagian sambungan WhatsApp nyata ada di [materi teknis](TECHNICAL.md#sambungan-whatsapp-nyata).

## 1. Buka latihannya

Siapkan Python 3.10 atau lebih baru. Perintah satu baris dari halaman modul akan mengambil versi GitHub yang sudah diperiksa dan membuka latihan ini. Perintah macOS/Linux memakai `python3` dari Bash atau Zsh. Windows bisa memakai `py -3` pada PowerShell atau mengunduh ZIP lalu membuka `mulai.py` lewat Python.

Salin satu baris ini ke Terminal macOS/Linux. Perintah mengambil versi tetap yang sudah diperiksa, lalu langsung membuka latihan:

```sh
python3 -c 'import urllib.request; exec(compile(urllib.request.urlopen("https://raw.githubusercontent.com/saturninfj/whatsapp-lab/3de1b3ef216fb4d3a48714a50a3d2968a1745fc3/bootstrap.py", timeout=30).read(), "bootstrap.py", "exec"))' --repo saturninfj/whatsapp-lab --revision 3de1b3ef216fb4d3a48714a50a3d2968a1745fc3
```

Tutorial ini memakai folder `whatsapp-lab` di folder pengguna lo. Ini memasang latihan di laptop; sambungan WhatsApp dan model AI belum dipasang. Kalau folder tujuan sudah berisi file lain, installer berhenti supaya file lo tidak tertimpa.

Kalau lo sudah mengunduh ZIP, buka foldernya di Terminal, lalu:

```sh
python3 mulai.py
```

Lo akan melihat tulisan `LATIHAN LOKAL`. Artinya pesan cuma muncul di layar laptop. Ketik `/keluar` kapan pun mau berhenti.

## 2. Isi usaha lo

Tutup latihan, lalu jalankan:

```sh
python3 mulai.py --atur
```

Jawab nama usaha, nama paket, harga per porsi, minimum porsi, dan isi paket. Enter mempertahankan jawaban yang terlihat. Harga pakai angka tanpa titik: `30000`.

Isian disimpan di `bisnis.json`. Tanggal harga berlaku selama 30 hari sejak diisi; cek lagi sebelum habis. Pakai data contoh dulu. Jangan tulis data pelanggan asli.

## 3. Coba satu percakapan

Buka lagi `python3 mulai.py`. Dengan isian contoh Dapur Rani, coba satu per satu:

```text
harga
Mau 20 porsi Hemat
Ubah jadi 25 porsi
/lihat
ADMIN
Masih ada?
```

Harga contoh Rp30.000 per porsi. Pesanan 20 porsi dihitung Rp600.000, lalu berubah menjadi Rp750.000 untuk 25 porsi. Keduanya memakai catatan yang sama, `L001` pada latihan pertama. Jumlah itu belum termasuk ongkir dan belum menjamin barang tersedia.

Setelah `ADMIN`, pesan berikutnya menampilkan `[Asisten diam: percakapan dipegang admin.]`. Itu keterangan untuk lo sebagai peserta; bukan pesan yang dikirim ke pembeli. Belum ada admin manusia yang otomatis tersambung dari latihan laptop ini.

## 4. Coba permintaan berhenti

Buat **latihan fiktif baru** dengan `/baru`, lalu:

```text
STOP
harga
```

Asisten tetap diam. Latihan sebelumnya tetap tersimpan; `/baru` tidak membuka kembali chat lama. Tutup dan buka aplikasinya lagi: permintaan berhenti pada latihan yang sama tetap tersimpan.

## 5. Cek kalau bingung

```sh
python3 mulai.py --cek
python3 mulai.py --demo
```

`--cek` memeriksa data. `--demo` menunjukkan contoh terpandu tanpa mengubah catatan pribadi lo, memakai contoh Dapur Rani bertanggal 6 Desember 2026. Contoh harga bawaan berlaku sampai 31 Desember 2026; untuk latihan setelah itu, isi data baru lewat `--atur`.

`/bantuan` menampilkan petunjuk, `/lihat` memperlihatkan catatan pesanan, `/keluar` menutup aplikasi. Kalau ada salah ketik yang tidak dikenali, coba kalimat contoh. Latihan ini sengaja sederhana dan belum memahami semua bahasa sehari-hari.

Siap menyambungkan ke WhatsApp? Baca [langkah teknis dan batasnya](TECHNICAL.md). Menyelesaikan latihan ini membuktikan alur lokal, belum membuktikan pesan WhatsApp terkirim atau layanan siap dipakai pelanggan.
