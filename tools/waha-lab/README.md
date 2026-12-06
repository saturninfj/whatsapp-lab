# Latihan WAHA: pesan nyata, satu akun sendiri

Contoh ini berbasis aturan, bukan LLM. Ia menjalankan kasus katering fiktif dengan
pesan WhatsApp melalui WAHA existing, menerima event WebSocket, membaca K01,
memperbarui satu draft, lalu menguji kendali HUMAN dan STOP.

**Batas bukti:** ini uji mandiri satu akun. Semua input penguji dan peran operator
juga dikirim skrip ke chat akun itu sendiri. Event aslinya tetap `fromMe=true` dan
`source=api`; kode tidak mengubahnya menjadi pesan pelanggan eksternal.
Pemberitahuan operator menguji kontrol secara otomatis, bukan membuktikan manusia
sudah membalas. HTTP201 dan event echo belum membuktikan pesan dibaca pada
perangkat penerima. Lihat `message.ack` dan bukti perangkat terpisah jika ingin
menilai pengiriman. Jangan menyebut demo ini produksi siap melayani pelanggan.

## Persiapan

Gunakan Python3.11+ dan WAHA NOWEB existing milik sendiri yang sudah WORKING.
Sesi contoh bernama `default`. Runner memeriksa `profile.id == session.me.id`
sebelum mengirim, sehingga hanya chat diri sendiri yang dipakai. Tidak perlu
mengubah subscriber, mengaktifkan NOWEB store, memasang webhook baru, scan ulang,
atau memakai chat operasional/customer.

```sh
python3 -m pip install -r requirements.txt
python3 -B -m unittest -v test_selfchat_runner
```

Sediakan `WAHA_API_KEY` melalui secret manager atau environment privat. Jangan
menulis nilainya di rekaman, file tugas, Git atau history terminal. Opsional:
`WAHA_BASE_URL` dengan default `http://127.0.0.1:3001`; pertahankan koneksi pada
jaringan privat. Tidak ada endpoint kirim publik yang dibuat oleh paket ini.

Jalankan persiapan tanpa kirim terlebih dahulu:

```sh
python3 selfchat_runner.py --root ./hasil-latihan --run-id LATIHAN-MILIK-SENDIRI
```

Periksa status sesi dan batas uji, lalu lakukan satu run:

```sh
python3 selfchat_runner.py --root ./hasil-latihan --run-id LATIHAN-MILIK-SENDIRI --run
```

Run mengirim input kasusA20porsi → detailHemat10Desember2026jam12WIBTebet → revisi25
→ ADMIN → peranoperatorotomatis → probeHUMAN. KasusB baru dipakai untuk STOP;
stateB dibuka ulang sebelum probe terakhir agar persistensi STOP diperiksa.
Setiap kiriman dilakukan sekali; event yang tidak terikat akun/ID/body tidak
menjadi input kebijakan. Keluaran ASISTEN tidak dimasukkan kembali sebagai
penguji, sehingga loop tidak terbentuk.

K01 berlaku1–31Desember2026; hargaHematRp30.000 minimum10porsi. Rp600.000 dan
Rp750.000 hanya subtotal indikatif, belum ongkir/kapasitas dan bukan konfirmasi
pesanan. Sesuaikan kasus serta sumber bertanggal ketika praktik di waktu lain,
lalu periksa ulang logikanya. Parser latihan sengaja sempit untuk contoh ini.

## Hasil dan kegagalan

`PUBLIC-VIEW.json` dan `ACTUAL-JOURNAL.json` berisi data fiktif, waktu aktual,
hashID pesan dan state aktual. Keduanya cocok untuk viewer aplikasi latihan,
bukan menggambar layar WhatsApp palsu. `LIVE-ACCEPTANCE.json` mencatat apa yang
terbukti dan belum terbukti. File tersebut bukan laporan20skenario bisnis.

Folder `private/` berisi claim, DB serta kunci privasi lokal. Jangan dibagikan.
`fullcase.run.claim` mencegah menjalankan ulang run yang sama secara buta. Klaim
SUBMITTING ditulis sebelum request; error/timeout menjadi UNCERTAIN. Bila itu
terjadi, periksa pesan/event aktual memakai ID dan penerima yang berwenang;
jangan menghapus claim, mengulang kiriman atau menamai ulang run untuk menghindari
rekonsiliasi. Tidak ada retry otomatis atau operasi reset opt-out.

BOT/HUMAN/STOP adalah kendali chat. BUTUH_ADMIN adalah status draft yang berbeda:
revisi20ke25 masih diproses saatBOT, sedangkan HUMAN/STOP membungkam balasan
berikutnya. STOP tidak menarik request yang sudah disubmit. Kode memakai lockDB
untuk menserialkan STOP dengan dispatch yang sedang berlangsung.

## Rujukan

- [WAHA: kirim pesan](https://waha.devlike.pro/docs/how-to/send-messages/)
- [WAHA: event dan WebSocket](https://waha.devlike.pro/docs/how-to/events/)
- [WAHA: batas jalur unofficial](https://waha.devlike.pro/docs/overview/introduction/)

Materi disusun dengan bantuan AI; periksa terhadap versiWAHA sendiri sebelum
menambah jalur pelanggan atau kontrol operator sebenarnya.
