"""Tes offline (tanpa internet, tanpa LLM asli) untuk pengaman yang dijaga kode.

  python3 -B -m unittest -v test_admin_ai
"""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import admin_ai
import samarkan

JAM = datetime(2026, 12, 8, 14, 5, tzinfo=admin_ai.WIB)


class LLMPalsu:
    """Mengembalikan balasan berurutan. Bisa juga meminta alat."""
    model = "palsu"
    base_url = "lokal"

    def __init__(self, *balasan):
        self.balasan = list(balasan)
        self.dipanggil = 0

    def chat(self, messages, tools=None):
        self.dipanggil += 1
        b = self.balasan.pop(0)
        if isinstance(b, Exception):
            raise b
        if isinstance(b, dict):
            return {"content": "", "tool_calls": [{"id": "t1", "function": {"name": b["alat"], "arguments": json.dumps(b["arg"])}}]}
        return {"content": b}


def mesin(llm, stok=None, tanggal="2026-12-08"):
    d = Path(tempfile.mkdtemp())
    (d / "stok.json").write_text(json.dumps({"tanggal": tanggal, "item": stok or {"AG01": {"status": "ada", "sisa": 3}}}))
    otak = admin_ai.Otak(admin_ai.ROOT / "otak", d / "stok.json")
    return admin_ai.AdminAI(otak, llm, admin_ai.Gudang(d / "db.sqlite"), pemilik={"pemilik"}, jam=lambda: JAM), d


class TesPengaman(unittest.TestCase):
    def test_stop_permanen_tanpa_llm(self):
        llm = LLMPalsu()
        ai, d = mesin(llm)
        self.assertEqual(ai.terima("c", "STOP", "1")["status"], "STOP_DIKUNCI")
        self.assertIsNone(ai.terima("c", "halo", "2")["balas"])
        ai2 = admin_ai.AdminAI(ai.otak, llm, admin_ai.Gudang(d / "db.sqlite"), pemilik={"pemilik"}, jam=lambda: JAM)
        self.assertEqual(ai2.terima("c", "halo lagi", "3")["status"], "DIAM_STOP")
        self.assertIn("STOP", ai2.terima("pemilik", "#bot c", "4")["balas"])
        self.assertEqual(ai2.gudang.mode("c"), "STOP")
        self.assertEqual(llm.dipanggil, 0)

    def test_admin_kunci_human(self):
        llm = LLMPalsu()
        ai, _ = mesin(llm)
        h = ai.terima("c", "mau ngomong sama orang aja", "1")
        self.assertEqual((h["status"], h["mode"]), ("HANDOFF_KODE", "HUMAN"))
        self.assertEqual(ai.terima("c", "ayam ada?", "2")["status"], "DIAM_HUMAN")
        self.assertEqual(ai.terima("pemilik", "#bot c", "3")["balas"], "Bot aktif lagi di chat itu.")
        self.assertEqual(ai.gudang.mode("c"), "BOT")
        self.assertEqual(llm.dipanggil, 0)

    def test_dobel_diabaikan(self):
        ai, _ = mesin(LLMPalsu("Bisa QRIS kak 🙏"))
        self.assertEqual(ai.terima("c", "qris?", "X")["status"], "DIJAWAB_LLM")
        self.assertEqual(ai.terima("c", "qris?", "X")["status"], "DOBEL_DIABAIKAN")

    def test_harga_karangan_ditolak(self):
        # Model nyebut 10rb (tidak ada di data) 5x -> tidak dikirim, oper admin
        ai, _ = mesin(LLMPalsu(*["Ayam goreng 10rb kak"] * 5))
        h = ai.terima("c", "ayam goreng berapa", "1")
        self.assertEqual(h["balas"], admin_ai.PESAN_GAGAL)
        self.assertTrue(any(j.get("pengaman") for j in h["jejak"]))

    def test_harga_diperbaiki_setelah_ditolak(self):
        ai, _ = mesin(LLMPalsu("Ayam goreng 10rb kak", "Ayam goreng 18rb kak 🙏"))
        self.assertEqual(ai.terima("c", "ayam goreng berapa", "1")["balas"], "Ayam goreng 18rb kak 🙏")

    def test_total_dari_alat_boleh(self):
        ai, _ = mesin(LLMPalsu({"alat": "hitung_total", "arg": {"item": [{"nama_menu": "ayam goreng", "jumlah": 30}]}},
                               "Bisa kak, 30 x 18rb = 540rb, DP 50% ya"))
        h = ai.terima("c", "30 ayam goreng", "1")
        self.assertIn("540rb", h["balas"])
        total = [j for j in h["jejak"] if j.get("alat") == "hitung_total"][0]["hasil"]
        self.assertEqual((total["total"], total["dp"], total["promo_jumlah"]), (540000, 270000, 1))

    def test_stok_belum_update_dipaksa_admin(self):
        ai, _ = mesin(LLMPalsu({"alat": "cek_stok", "arg": {"nama_menu": "ayam goreng"}}, "Bentar ya kak, aku cekin dulu 🙏"),
                      tanggal="2026-12-07")
        h = ai.terima("c", "ayam goreng ada?", "1")
        self.assertEqual([j for j in h["jejak"] if j.get("alat")][0]["hasil"]["status"], "belum_diupdate")
        self.assertTrue(any(j.get("kode") == "panggil_admin" or "dipaksa" in str(j.get("pengaman")) for j in h["jejak"]))

    def test_klaim_ada_saat_habis_ditolak(self):
        ai, _ = mesin(LLMPalsu({"alat": "cek_stok", "arg": {"nama_menu": "ayam goreng"}}, "Ayam goreng masih ada kak",
                               "Yah kak, ayam gorengnya udah habis 😭"), stok={"AG01": {"status": "habis", "sisa": 0}})
        self.assertIn("habis", ai.terima("c", "ayam goreng ada?", "1")["balas"])

    def test_komplain_selalu_ambil_alih(self):
        ai, _ = mesin(LLMPalsu({"alat": "panggil_admin", "arg": {"alasan": "x", "kategori": "komplain", "ambil_alih": False}},
                               "Duh maaf banget kak, aku sampein ke owner."))
        self.assertEqual(ai.terima("c", "ayamnya keras", "1")["mode"], "HUMAN")

    def test_llm_mati_terlihat(self):
        ai, _ = mesin(LLMPalsu(admin_ai.LLMError("HTTP 500")))
        h = ai.terima("c", "halo", "1")
        self.assertEqual((h["status"], h["balas"]), ("LLM_GAGAL_KE_ADMIN", admin_ai.PESAN_GAGAL))

    def test_perintah_stok_pemilik(self):
        ai, _ = mesin(LLMPalsu("Maaf kak, itu perintah khusus pemilik 🙏"))
        ai.terima("pemilik", "#stok ayam krispi habis", "1")
        self.assertEqual(ai.otak.cek_stok("ayam goreng", JAM)["status"], "habis")
        ai.terima("pemilik", "#stok ayam bakar 7", "2")
        self.assertEqual(ai.otak.cek_stok("ayam bakar", JAM), {"id": "AB01", "nama": "Ayam Bakar + Nasi", "harga": 20000, "status": "ada", "sisa": 7})
        # pelanggan tidak boleh pakai perintah pemilik
        self.assertNotEqual(ai.terima("c", "#stok ayam bakar habis", "3")["status"], "PERINTAH_PEMILIK")

    def test_ambil_rupiah(self):
        self.assertEqual(admin_ai.ambil_rupiah("30 x 18rb = 540rb, DP Rp270.000, ongkir 5 ribu"), [5000, 18000, 270000, 540000])
        self.assertEqual(admin_ai.ambil_rupiah("jam 10, 12 porsi, DP 50%"), [])


class TesSamarkan(unittest.TestCase):
    def test_nama_nomor_hilang(self):
        baris = ["01/12/26 10.12 - Dewi Anggraini: kak nasgor ready? wa 0812-3456-7890\n",
                 "01/12/26 10.13 - Rafi: Halo kak Dewi 🙏\n",
                 "[02/12/26 11.40.05] +62 813-1111-2222: email aku a@b.com\n"]
        out, peta = samarkan.samarkan(baris, ["Rafi"])
        teks = "\n".join(out)
        for rahasia in ("Dewi", "0812", "813-1111", "a@b.com", "Rafi"):
            self.assertNotIn(rahasia, teks)
        self.assertIn("Pelanggan-01", teks)
        self.assertIn("ADMIN", teks)


if __name__ == "__main__":
    unittest.main()
