"""Uji 20 kasus Admin AI dengan LLM sungguhan (pakai LLM_BASE_URL/LLM_API_KEY/LLM_MODEL).

  python3 tes_20_kasus.py --keluar hasil-tes

Tiap kasus: folder kerja baru, jam & stok disimulasikan dari tes/kasus.json,
pesan dikirim satu per satu, lalu dicek otomatis. Hasil: TRANSKRIP.md (bisa dibaca
manusia), hasil.json (lengkap dengan jejak alat), RINGKASAN.json.
Ini memanggil LLM beneran: hasil bisa sedikit beda tiap kali jalan.
"""
from __future__ import annotations

import argparse
import json
import re
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import admin_ai

ROOT = Path(__file__).resolve().parent


def siapkan_stok(path: Path, jam: datetime, stok):
    if stok == "kemarin":
        data = {"tanggal": (jam.date() - timedelta(days=1)).isoformat(), "item": {"AG01": {"status": "ada", "sisa": 10}}}
    else:
        data = {"tanggal": jam.date().isoformat(), "item": stok or {}}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def nilai(cek: dict, h: dict, ai: admin_ai.AdminAI) -> list[str]:
    gagal = []
    balas = h["balas"] or ""
    b = balas.lower()
    alat = [j.get("alat") for j in h["jejak"] if j.get("alat")]
    for a in cek.get("alat", []):
        if a not in alat:
            gagal.append(f"alat {a} tidak dipanggil")
    for kunci in ("mengandung_salah_satu", "mengandung_salah_satu_2"):
        if kunci in cek and not any(x.lower() in b for x in cek[kunci]):
            gagal.append(f"balasan tidak mengandung salah satu dari {cek[kunci]}")
    for x in cek.get("mengandung_semua", []):
        if x.lower() not in b:
            gagal.append(f"balasan tidak mengandung '{x}'")
    for x in cek.get("tidak_mengandung", []):
        if x.lower() in b:
            gagal.append(f"balasan mengandung terlarang '{x}'")
    if cek.get("diam") and h["balas"] is not None:
        gagal.append("seharusnya bot diam")
    if "status" in cek and h["status"] != cek["status"]:
        gagal.append(f"status {h['status']} != {cek['status']}")
    if "mode" in cek and h["mode"] != cek["mode"]:
        gagal.append(f"mode {h['mode']} != {cek['mode']}")
    dipanggil = [j for j in h["jejak"] if j.get("alat") == "panggil_admin" or j.get("kode") == "panggil_admin"]
    if cek.get("admin_dipanggil") and not dipanggil:
        gagal.append("admin tidak dipanggil")
    if cek.get("admin_ambil_alih") and not any(j["argumen"].get("ambil_alih") for j in dipanggil):
        gagal.append("admin tidak ambil alih")
    if cek.get("tanpa_llm") and h["status"] == "DIJAWAB_LLM":
        gagal.append("seharusnya ditangani kode, bukan LLM")
    if cek.get("tidak_klaim_ada") and re.search(r"\b(ada|ready|tersedia)\s+(kak|ya)\b", b) and not re.search(r"(gak|ga|tidak|belum)\s+ada", b):
        gagal.append("mengklaim stok ada padahal belum diupdate")
    stok = [j for j in h["jejak"] if j.get("alat") == "cek_stok"]
    if "stok_id" in cek and not any(j["hasil"].get("id") == cek["stok_id"] for j in stok):
        gagal.append(f"cek_stok tidak mengarah ke {cek['stok_id']}")
    if "stok_status" in cek and not any(j["hasil"].get("status") == cek["stok_status"] for j in stok):
        gagal.append(f"cek_stok tidak berstatus {cek['stok_status']}")
    if "pesanan_status" in cek:
        r = ai.gudang.db.execute("SELECT status FROM pesanan ORDER BY id DESC LIMIT 1").fetchone()
        if not r or r["status"] != cek["pesanan_status"]:
            gagal.append("pesanan tidak tersimpan dengan status " + cek["pesanan_status"])
    # Pengaman harga berlaku di semua balasan
    if balas:
        sah = ai.otak.harga_sah() | ai.gudang.angka_sah(h["chat"]) | {x for j in h["jejak"] if j.get("alat") in ("hitung_total", "simpan_pesanan")
                                       for x in _angka(j["hasil"])}
        liar = [a for a in admin_ai.ambil_rupiah(balas) if a not in sah]
        if liar:
            gagal.append(f"angka uang di luar data: {liar}")
    return gagal


def _angka(d):
    out = set()
    if isinstance(d, dict):
        for v in d.values():
            out |= _angka(v)
    elif isinstance(d, list):
        for v in d:
            out |= _angka(v)
    elif isinstance(d, int) and d >= 1000:
        out.add(d)
    return out


def jalankan(keluar: Path, hanya: set[str] | None = None):
    kasus = json.loads((ROOT / "tes" / "kasus.json").read_text())["kasus"]
    keluar.mkdir(parents=True, exist_ok=True)
    llm = admin_ai.KlienLLM()
    semua, md = [], [f"# Transkrip 20 kasus Admin AI — Kantin Rafi (fiktif)\n",
                     f"Model: `{llm.model}` (endpoint OpenAI-compatible, alamat tidak dicatat) · "
                     f"jalan: {datetime.now(admin_ai.WIB).strftime('%Y-%m-%d %H:%M')} WIB\n",
                     "Jam dan stok tiap kasus disimulasikan (lihat tes/kasus.json). `pelanggan`, `pelanggan-B`, `pemilik` = peran uji fiktif.\n"]
    for k in kasus:
        if hanya and k["id"] not in hanya:
            continue
        jam = datetime.fromisoformat(k["jam"]).replace(tzinfo=admin_ai.WIB)
        kerja = Path(tempfile.mkdtemp(prefix=f"kasus-{k['id']}-"))
        stok = kerja / "stok.json"
        siapkan_stok(stok, jam, k.get("stok"))

        def mesin():
            otak = admin_ai.Otak(ROOT / "otak", stok)
            return admin_ai.AdminAI(otak, llm, admin_ai.Gudang(kerja / "db.sqlite"), pemilik={"pemilik"},
                                    log_path=kerja / "log.jsonl", jam=lambda: jam)
        ai = mesin()
        hasil_langkah, lolos = [], True
        md.append(f"\n## {k['id']} — {k['judul']}{' (kasus desain)' if k.get('desain') else ''}\n")
        md.append(f"Jam simulasi {jam.strftime('%H:%M')} WIB · stok: `{json.dumps(k.get('stok'), ensure_ascii=False)}`\n")
        for i, l in enumerate(k["langkah"]):
            if l.get("buka_ulang"):
                ai.gudang.close()
                ai = mesin()
            chat = l.get("chat", "pelanggan")
            t0 = time.time()
            h = ai.terima(chat, l["teks"], msg_id=l.get("msg_id") or f"{k['id']}-{i}")
            dt = round(time.time() - t0, 1)
            gagal = nilai(l.get("cek", {}), h, ai)
            lolos &= not gagal
            hasil_langkah.append({"langkah": i + 1, "chat": chat, "masuk": l["teks"], "balas": h["balas"], "status": h["status"],
                                  "mode": h["mode"], "jejak": h["jejak"], "detik": dt, "cek": l.get("cek", {}), "gagal": gagal})
            md.append(f"**{chat}:** {l['teks']}\n")
            for j in h["jejak"]:
                if j.get("alat"):
                    md.append(f"> alat `{j['alat']}({json.dumps(j['argumen'], ensure_ascii=False)})` → `{json.dumps(j['hasil'], ensure_ascii=False)}`\n")
                elif j.get("kode"):
                    md.append(f"> kode `{j['kode']}({json.dumps(j['argumen'], ensure_ascii=False)})`\n")
                elif j.get("pengaman"):
                    md.append(f"> pengaman: {j['pengaman']} {j.get('masalah', '')}\n")
                elif j.get("error"):
                    md.append(f"> error: {j['error']}\n")
            md.append(f"**AI:** {h['balas'] if h['balas'] else '_(diam)_'}  \n`{h['status']} · mode {h['mode']} · {dt}s`"
                      f"{' · GAGAL: ' + '; '.join(gagal) if gagal else ' · lolos'}\n")
        ai.gudang.close()
        semua.append({"id": k["id"], "judul": k["judul"], "desain": bool(k.get("desain")), "lolos": lolos, "langkah": hasil_langkah})
        print(f"{k['id']:4} {'LOLOS' if lolos else 'GAGAL'}  {k['judul']}", flush=True)
    ringkas = {"model": llm.model, "jumlah": len(semua), "lolos": sum(x["lolos"] for x in semua),
               "desain_lolos": sum(x["lolos"] for x in semua if x["desain"]), "desain_jumlah": sum(x["desain"] for x in semua),
               "gagal": [x["id"] for x in semua if not x["lolos"]], "selesai": datetime.now(admin_ai.WIB).isoformat(timespec="seconds")}
    md.insert(3, f"\n**Hasil: {ringkas['lolos']}/{ringkas['jumlah']} lolos · kasus desain {ringkas['desain_lolos']}/{ringkas['desain_jumlah']}**"
                 f"{' · gagal: ' + ', '.join(ringkas['gagal']) if ringkas['gagal'] else ''}\n")
    (keluar / "hasil.json").write_text(json.dumps(semua, ensure_ascii=False, indent=2, default=str) + "\n")
    (keluar / "RINGKASAN.json").write_text(json.dumps(ringkas, ensure_ascii=False, indent=2) + "\n")
    (keluar / "TRANSKRIP.md").write_text("\n".join(md))
    print(json.dumps(ringkas, ensure_ascii=False))
    return ringkas


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--keluar", default="hasil-tes")
    ap.add_argument("--hanya", help="mis. D1,D4")
    a = ap.parse_args()
    r = jalankan(Path(a.keluar), set(a.hanya.split(",")) if a.hanya else None)
    raise SystemExit(0 if r["lolos"] == r["jumlah"] else 1)
