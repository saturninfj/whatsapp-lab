# Admin AI WhatsApp — AI yang ngomong kayak admin lo

Materi INFJ Labs · disusun dengan bantuan AI · contoh bisnis **Kantin Rafi (fiktif)**.

Bayangin lo punya admin baru yang pinter tapi belum kenal toko lo. Supaya dia bisa kerja,
lo kasih tiga hal:

1. **Buku onboarding** (folder `otak/`) — cara admin lo ngomong, menu & harga, FAQ, alur jualan,
   cara nanganin komplain, dan batas apa yang boleh dia putuskan sendiri.
2. **Papan stok di dapur** (`stok-hari-ini.json`) — berubah tiap hari, diisi pemilik lewat chat `#stok ayam goreng habis`.
3. **SOP yang gak bisa dilanggar** — dijaga kode, bukan diserahin ke AI: `STOP` = bot diam selamanya,
   `ADMIN` = bot diam dan admin manusia pegang, harga cuma boleh dari data, stok yang belum diisi = tanya admin, pesan dobel diabaikan.

Yang mikir dan nulis balasan = **LLM** (model AI). Yang ngecek fakta = **alat**: `cek_stok`, `hitung_total`,
`simpan_pesanan`, `panggil_admin`. AI gak nebak stok atau ngarang harga — dia nanya alat, alat jawab dari data lo.

```
Pelanggan WA ─► WAHA ─► admin_ai.py ─► WAHA ─► Pelanggan
                         │
         otak/ (buku onboarding) · stok-hari-ini.json (data hidup) · pengaman (kode)
```

## 1. Pasang (satu baris)

Butuh Python 3.10+ (cek: `python3 --version`). Tanpa library tambahan.

```sh
git clone https://github.com/saturninfj/whatsapp-lab.git && cd whatsapp-lab/admin-ai && python3 -B -m unittest test_admin_ai
```

Gak punya git? Unduh ZIP dari halaman GitHub, ekstrak, lalu buka folder `admin-ai` di Terminal.
Tes di atas jalan tanpa internet dan tanpa AI — cuma ngecek pengamannya.

## 2. Pilih otak AI-nya (LLM)

Admin AI bisa pakai LLM apa pun yang punya endpoint "OpenAI-compatible". Lo pilih sendiri:

**Gratis di laptop (Ollama):** pasang [Ollama](https://ollama.com), lalu `ollama pull qwen2.5:7b`. Default skrip ini sudah mengarah ke Ollama.

```sh
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b
```

**Pakai API key milik lo sendiri** (provider apa pun yang OpenAI-compatible). Simpan key di environment, jangan di file yang ikut ke Git:

```sh
export LLM_BASE_URL=https://alamat-provider-lo/v1 LLM_MODEL=nama-model LLM_API_KEY=isi-sendiri
```

Rilis ini kami uji dengan glm-5.3 (endpoint OpenAI-compatible); jalur Ollama belum kami uji sendiri. Model kecil di laptop bisa lebih sering salah pakai alat. Makanya pengaman dipegang kode, dan ada 20 kasus uji (langkah 5).
Cek sambungannya:

```sh
python3 admin_ai.py cek
```

## 3. Ngobrol sebagai pelanggan (di terminal)

```sh
python3 admin_ai.py chat
```

Coba: `kak ayam gorengnya ada ga ya`, `buat besok 30 bungkus bisa?`, `ga ada diskon kak?`, `ayamnya kemarin keras`, `ADMIN`, `STOP`.
Lo bakal lihat alat apa yang dipanggil AI dan apa jawaban datanya. Jadi pemilik: `python3 admin_ai.py chat --sebagai pemilik`, lalu `#stok ayam goreng habis`.

## 4. Ganti jadi toko lo (second brain)

1. Export chat WA admin lo (chat → ⋮ → Export chat → **tanpa media**), 50–200 percakapan terakhir.
2. **Samarkan dulu** — nama & nomor pelanggan diganti sebelum dikirim ke LLM mana pun:
   ```sh
   python3 samarkan.py chat-export.txt --admin "Nama Admin Lo" --keluar samaran.txt
   ```
   Peta nama asli disimpan di `peta-nama-RAHASIA.json` — jangan dibagikan. Baca `samaran.txt` sebelum lanjut.
3. Suruh LLM bikin draft buku onboarding (prompt A–F dari modul):
   ```sh
   python3 ekstrak.py --chat samaran.txt --menu menu.txt --keluar otak-draft
   ```
4. **Baca & koreksi tiap file** (15–30 menit). Isi `batas.md` sendiri (langkah G) — ini keputusan pemilik, bukan AI.
   Tambah 5–10 balasan admin terbaik ke `contoh-balasan.jsonl`. Salin hasilnya ke `otak/`.

Contoh hasil ekstraksi asli dari chat fiktif ada di `contoh/hasil-ekstrak-glm-5.3/` — lihat sendiri bagian yang masih perlu dikoreksi.

## 5. Uji 20 kasus sebelum dinyalakan

```sh
python3 tes_20_kasus.py --keluar hasil-tes
```

Ini memanggil LLM sungguhan: 8 kasus wajib (ayam ada / habis / stok belum diupdate, borongan 30 bungkus, minta diskon,
komplain, di luar jam, ADMIN/STOP) + 12 kasus tambahan. Hasil: `hasil-tes/TRANSKRIP.md`.
Contoh hasil kami (model glm-5.3, 7 Des 2026): `tes/hasil-glm-5.3-20261207/` — 20/20 lolos pada run itu.
Hasil bisa beda tiap kali dan beda per model: jalankan ulang tiap kali otak/ atau model berubah.

## 6. Sambungkan ke WhatsApp (WAHA)

Pakai adapter `tools/waha-lab/admin_ai_waha.py` dengan WAHA yang sudah jalan. Mulai dari **nomor uji sendiri**:

```sh
cd ../tools/waha-lab && python3 -m pip install -r requirements.txt
export WAHA_API_KEY=...   # dari penyimpanan privat, jangan ditulis di rekaman/Git
python3 admin_ai_waha.py --dengar --izin 628xxxxxxxxxx@c.us --pemilik 628yyyyyyyyyy@c.us
```

`--izin` = chat yang boleh dilayani (mulai dari satu nomor uji). Chat lain gak disentuh. Pesan dari akun bot sendiri diabaikan biar gak balas-balasan sendiri.
Notifikasi admin ditulis ke `notif-admin.jsonl` — sambungkan ke cara lo biasa dikabari.

## 7. Biar makin mirip admin tiap minggu

Tiap balasan tercatat di `.data/log-balasan.jsonl` (ID chat disamarkan). Admin tandai yang kurang pas + tulis versi benernya,
masukkan ke `contoh-balasan.jsonl` atau benerin `faq.md`/`produk.json`, lalu jalankan lagi 20 kasus. Kasus D1–D8 wajib lolos sebelum dinyalakan lagi.

## Batas yang jujur

- **WAHA itu jalur unofficial.** Sesi bisa putus, nomor bisa dibatasi WhatsApp. Pakai nomor uji dulu. Untuk skala serius, pertimbangkan WhatsApp Business API resmi.
- Demo di video INFJ Labs memakai **chat uji milik sendiri**: pesan "pelanggan" diketik skrip, balasan ditulis LLM sungguhan. Bukan pelanggan nyata.
- Belum ada inbox admin, hosting 24 jam, atau dashboard. `--dengar` jalan selama terminal lo nyala.
- LLM bisa salah. Pengaman kode menahan harga karangan, klaim stok tanpa data, dan STOP/ADMIN — tapi kalimat lain tetap perlu lo pantau lewat log.
- Semua data di repo ini fiktif. Jangan commit chat asli, peta nama, atau API key.
