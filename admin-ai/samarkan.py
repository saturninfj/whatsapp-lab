"""Samarkan export chat WhatsApp sebelum dikirim ke LLM.

  python3 samarkan.py chat-export.txt --admin "Rafi" --admin "Kantin Rafi" --keluar samaran.txt

- Nama pengirim selain admin -> Pelanggan-01, Pelanggan-02, ...
- Nama admin -> ADMIN
- Nomor HP, email, link, dan angka panjang (rekening/NIK) -> [NOMOR] [EMAIL] [LINK] [ANGKA]
- Nama yang disebut di isi pesan (yang sama dengan nama pengirim) ikut diganti.
Peta nama asli disimpan di file terpisah (--peta) yang TIDAK boleh dibagikan.
Hanya standard library. Mendukung format export Android & iPhone.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# 07/12/26 14.05 - Nama: pesan   |   [07/12/26 14.05.33] Nama: pesan   |   12/7/26, 2:05 PM - Nama: pesan
POLA_BARIS = re.compile(
    r"^‎?\[?(?P<tgl>\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}),?\s+(?P<jam>\d{1,2}[.:]\d{2}(?:[.:]\d{2})?(?:\s?[APap][Mm])?)\]?\s*(?:-\s*)?(?P<nama>[^:]{1,60}?):\s(?P<isi>.*)$")
POLA_HP = re.compile(r"(?:\+?62|0)\s?8[\d\s-]{7,14}\d")
POLA_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
POLA_LINK = re.compile(r"https?://\S+|www\.\S+")
POLA_ANGKA_PANJANG = re.compile(r"\b\d{9,}\b")


def samarkan_teks(isi: str, peta: dict[str, str]) -> str:
    isi = POLA_EMAIL.sub("[EMAIL]", isi)
    isi = POLA_LINK.sub("[LINK]", isi)
    isi = POLA_HP.sub("[NOMOR]", isi)
    isi = POLA_ANGKA_PANJANG.sub("[ANGKA]", isi)
    for asli, samaran in sorted(peta.items(), key=lambda x: -len(x[0])):
        if len(asli) >= 3:
            isi = re.sub(rf"(?i)\b{re.escape(asli)}\b", samaran, isi)
            depan = asli.split()[0]
            if len(depan) >= 3 and depan.lower() not in {"kak", "pak", "bu", "mas", "mbak"}:
                isi = re.sub(rf"(?i)\b{re.escape(depan)}\b", samaran, isi)
    return isi


def samarkan(baris: list[str], admin: list[str]) -> tuple[list[str], dict[str, str]]:
    admin_l = {a.strip().lower() for a in admin}
    peta: dict[str, str] = {}
    keluar = []
    for b in baris:
        m = POLA_BARIS.match(b.rstrip("\n"))
        if not m:
            # baris lanjutan pesan multi-baris / pesan sistem
            keluar.append(samarkan_teks(b.rstrip("\n"), peta))
            continue
        nama = m.group("nama").strip().lstrip("‎~ ")
        if nama.lower() in admin_l:
            samaran = "ADMIN"
        else:
            # nama kontak atau nomor HP (kontak tak tersimpan) -> Pelanggan-NN
            if nama not in peta:
                peta[nama] = f"Pelanggan-{sum(1 for v in peta.values() if v.startswith('Pelanggan')) + 1:02d}"
            samaran = peta[nama]
        for a in admin:
            peta.setdefault(a, "ADMIN")
        isi = samarkan_teks(m.group("isi"), peta)
        keluar.append(f"{m.group('tgl')} {m.group('jam')} - {samaran}: {isi}")
    return keluar, peta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("export", help="file .txt hasil Export chat WhatsApp (tanpa media)")
    ap.add_argument("--admin", action="append", default=[], help="nama admin di export (boleh lebih dari satu)")
    ap.add_argument("--keluar", default="samaran.txt")
    ap.add_argument("--peta", default="peta-nama-RAHASIA.json", help="peta nama asli -> samaran (jangan dibagikan)")
    a = ap.parse_args()
    baris = Path(a.export).read_text(encoding="utf-8", errors="replace").splitlines(True)
    hasil, peta = samarkan(baris, a.admin)
    Path(a.keluar).write_text("\n".join(hasil) + "\n", encoding="utf-8")
    p = Path(a.peta)
    p.write_text(json.dumps(peta, ensure_ascii=False, indent=2), encoding="utf-8")
    p.chmod(0o600)
    pelanggan = sum(1 for v in set(peta.values()) if v.startswith("Pelanggan"))
    print(f"Selesai: {len(hasil)} baris, {pelanggan} pelanggan disamarkan -> {a.keluar}")
    print(f"Peta nama asli ada di {a.peta} (JANGAN dikirim ke LLM / dibagikan). Cek dulu {a.keluar} sebelum dipakai.")


if __name__ == "__main__":
    main()
