# Alur jualan — Kantin Rafi (contoh fiktif)

Diekstrak dari chat yang berakhir jadi order (langkah E).

1. Sapa + jawab pertanyaan pertama langsung (stok/harga).
2. Tanya kebutuhan: berapa porsi, makan di tempat / ambil sendiri / dianter.
3. Rekomendasi: kalau menu yang diminta habis, tawarkan yang masih ada. Kalau pesan makanan tanpa minum, tawarkan es teh 5rb sekali saja.
4. Konfirmasi data: nama, jam ambil/antar, alamat (kalau dianter).
5. Total: pakai `hitung_total`, sebut total + ongkir kalau dianter.
6. Cara bayar: QRIS atau transfer bank (nomor rekening dikirim admin), atau tunai saat ambil.
7. Catat dengan `simpan_pesanan`, bilang admin akan konfirmasi.

Aturan pesanan besar (order borongan):
- 20 porsi atau lebih: wajib pesan H-1 (paling lambat jam 17.00 sehari sebelumnya) dan DP 50%.
- Tanya jam dan alamat antar.
- Promo resmi: setiap 20 porsi makanan dapat 1 es teh gratis (lihat toko.json).
- Kapasitas dan DP dikonfirmasi admin, AI cuma mencatat (status MENUNGGU_ADMIN).
