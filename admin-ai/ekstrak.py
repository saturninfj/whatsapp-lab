"""Ekstrak second brain: export chat (sudah disamarkan) -> draft file otak/ lewat LLM.

  python3 samarkan.py chat-export.txt --admin "Rafi" --keluar samaran.txt
  python3 ekstrak.py --chat samaran.txt --menu menu.txt --catatan catatan-pemilik.txt --keluar otak-draft

Menjalankan prompt A–F dari modul (voice admin, voice brand, produk, FAQ, alur jualan,
keluhan). G (batas.md) WAJIB diisi pemilik sendiri — skrip cuma bikin template.
Hasilnya DRAFT: pemilik baca & koreksi tiap file (15–30 menit) sebelum dipindah ke otak/.
Pakai LLM yang sama dengan admin_ai.py (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from admin_ai import KlienLLM, LLMError

MAKS_KARAKTER = 60000  # potong chat panjang biar muat di model kecil/lokal

PROMPT = {
    "A": ("voice-admin.md", "chat",
          "Ini export chat WhatsApp toko (sudah disamarkan). Pelajari cara ADMIN membalas (bukan pelanggan). "
          "Ambil: sapaan, panjang balasan, emoji, frasa khas, cara bilang 'habis', cara menolak, cara closing, "
          "kata yang TIDAK pernah dipakai. Tulis sebagai aturan singkat berbentuk daftar, lalu kasih 10 contoh balasan "
          "ASLI admin (kutip persis dari chat). Jangan mengarang contoh. Format: Markdown."),
    "B": ("voice-brand.md", "brand",
          "Dari bahan brand berikut (bio, caption, menu, chat), rangkum kepribadian brand dalam 5 sifat, "
          "lalu daftar kata yang dipakai dan kata yang dihindari. Format: Markdown, singkat."),
    "C": ("produk.json", "menu+chat",
          "Bikin katalog produk dari menu dan chat berikut. Keluarkan JSON SAJA (tanpa penjelasan) dengan bentuk "
          '{"produk":[{"id":"AG01","nama":"...","harga":18000,"sinonim":["..."],"porsi":"...","pedas":"...",'
          '"alergen":["..."],"tersedia_jam":"10:00-20:00","stok_sumber":"stok-hari-ini"}]}. '
          "Harga = angka rupiah tanpa titik, HANYA dari menu/chat; kalau tidak ada tulis null. "
          "Sinonim = cara pelanggan menyebut menu itu di chat (mis. 'ayam krispi'). Minuman yang selalu ada: stok_sumber 'selalu_ada'."),
    "D": ("faq.md", "chat",
          "Kelompokkan pertanyaan yang sering muncul di chat berikut, lalu untuk tiap kelompok tulis jawaban ADMIN yang "
          "paling bagus (kutip/rapikan dari chat, jangan mengarang kebijakan baru). Format Markdown: 'T: ...' lalu 'J: ...'."),
    "E": ("alur-jualan.md", "chat",
          "Dari chat yang berakhir jadi order, susun tahap jualan: sapa -> tanya kebutuhan -> rekomendasi -> upsell -> "
          "konfirmasi data -> total -> cara bayar. Catat pertanyaan wajib tiap tahap dan aturan pesanan besar "
          "(minimal order, DP, H-1) HANYA kalau memang muncul di chat. Format: Markdown bernomor."),
    "F": ("keluhan.md", "chat+review",
          "Dari chat dan review berikut: daftar jenis keluhan, cara admin meredam (kutip contoh asli), kapan harus diserahkan "
          "ke owner, dan kompensasi yang PERNAH diberikan (sebutkan hanya yang ada di bahan; jangan mengarang kompensasi baru). "
          "Format: Markdown."),
}

TEMPLATE_BATAS = """# Batas — diisi PEMILIK sendiri (langkah G)

AI BOLEH:
- Menjawab menu, harga, jam buka, area antar, cara bayar — hanya dari data.
- Mengecek stok lewat alat cek_stok; tanpa data stok hari ini, AI tidak boleh bilang "ada".
- Menghitung total lewat hitung_total; mencatat pesanan (admin yang konfirmasi).
- Menawarkan promo yang tertulis di toko.json.

AI TIDAK BOLEH (panggil admin):
- Memberi diskon/harga khusus di luar promo resmi.
- Menjanjikan kompensasi/refund.
- Menerima pesanan di atas ___ porsi / pesanan acara / menu custom.
- (tambahkan sendiri)
"""


def potong(teks: str) -> str:
    if len(teks) <= MAKS_KARAKTER:
        return teks
    # ambil bagian terbaru (paling relevan dengan menu & harga sekarang)
    return "[...dipotong, ini bagian terbaru...]\n" + teks[-MAKS_KARAKTER:]


def ambil_json(teks: str) -> dict:
    m = re.search(r"\{.*\}", teks, re.S)
    if not m:
        raise ValueError("LLM tidak mengeluarkan JSON")
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", required=True, help="export chat yang SUDAH disamarkan (samarkan.py)")
    ap.add_argument("--menu", help="menu/daftar harga dalam teks (ketik atau salin dari PDF/Sheet)")
    ap.add_argument("--brand", help="bio IG / caption / deskripsi toko")
    ap.add_argument("--review", help="review Google Maps/GoFood (teks)")
    ap.add_argument("--keluar", default="otak-draft")
    ap.add_argument("--hanya", help="mis. A,C")
    a = ap.parse_args()

    baca = lambda p: Path(p).read_text(encoding="utf-8", errors="replace") if p else ""
    chat = potong(baca(a.chat))
    if "Pelanggan-" not in chat and "ADMIN" not in chat:
        raise SystemExit("Chat belum disamarkan. Jalankan samarkan.py dulu.")
    bahan = {"chat": chat, "brand": baca(a.brand) or chat[:8000], "menu+chat": baca(a.menu) + "\n\n--- CHAT ---\n" + chat,
             "chat+review": chat + "\n\n--- REVIEW ---\n" + baca(a.review)}
    keluar = Path(a.keluar)
    keluar.mkdir(parents=True, exist_ok=True)
    llm = KlienLLM()
    hanya = set(a.hanya.split(",")) if a.hanya else set(PROMPT)
    for kode, (nama_file, sumber, prompt) in PROMPT.items():
        if kode not in hanya:
            continue
        print(f"[{kode}] {nama_file} ...", flush=True)
        try:
            msg = llm.chat([{"role": "system", "content": "Kamu membantu pemilik UMKM menyusun buku onboarding admin. Jawab dalam bahasa Indonesia."},
                            {"role": "user", "content": prompt + "\n\n=== BAHAN ===\n" + bahan[sumber]}])
        except LLMError as e:
            print(f"    GAGAL: {e}")
            continue
        isi = (msg.get("content") or "").strip()
        if nama_file.endswith(".json"):
            try:
                isi = json.dumps(ambil_json(isi), ensure_ascii=False, indent=2)
            except (ValueError, json.JSONDecodeError) as e:
                (keluar / (nama_file + ".mentah.txt")).write_text(isi, encoding="utf-8")
                print(f"    JSON rusak ({e}); jawaban mentah disimpan untuk dibetulkan manual")
                continue
        (keluar / nama_file).write_text("<!-- DRAFT dari LLM: baca & koreksi sebelum dipakai -->\n" + isi + "\n"
                                        if nama_file.endswith(".md") else isi + "\n", encoding="utf-8")
        print(f"    ok -> {keluar / nama_file}")
    batas = keluar / "batas.md"
    if not batas.exists():
        batas.write_text(TEMPLATE_BATAS, encoding="utf-8")
    print(f"\nDraft ada di {keluar}/. Langkah berikut: pemilik koreksi tiap file, isi batas.md (G),"
          " tambah contoh-balasan.jsonl, lalu salin ke otak/.")


if __name__ == "__main__":
    main()
