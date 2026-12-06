"""Tes offline adapter WAHA (tanpa jaringan): anti-loop, daftar izin, pemilik."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import admin_ai_waha as aw  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "admin-ai"))
from test_admin_ai import LLMPalsu, mesin  # noqa: E402


class WahaPalsu:
    def __init__(self):
        self.terkirim = []

    def kirim(self, chat, teks):
        self.terkirim.append((chat, teks))
        return {"http": 201, "id_hash": "x"}


def ev(chat, body, mid, from_me=False):
    return {"event": "message", "payload": {"from": chat, "body": body, "id": mid, "fromMe": from_me}}


class TesAdapter(unittest.TestCase):
    def setUp(self):
        self.ai, d = mesin(LLMPalsu("Bisa QRIS kak 🙏"))
        self.w, self.log = WahaPalsu(), Path(tempfile.mkdtemp()) / "log.jsonl"

    def p(self, e):
        return aw.proses_event(e, self.w, self.ai, {"uji@c.us"}, {"pemilik@c.us"}, self.log)

    def test_fromme_diabaikan(self):
        self.assertIsNone(self.p(ev("uji@c.us", "qris?", "1", from_me=True)))
        self.assertEqual(self.w.terkirim, [])

    def test_di_luar_izin_tidak_disentuh(self):
        self.assertIsNone(self.p(ev("orang-lain@c.us", "qris?", "1")))
        self.assertEqual(self.w.terkirim, [])

    def test_izin_dijawab_sekali(self):
        self.assertEqual(self.p(ev("uji@c.us", "qris?", "1")), "DIJAWAB_LLM")
        self.assertEqual(self.p(ev("uji@c.us", "qris?", "1")), "DOBEL_DIABAIKAN")
        self.assertEqual(self.w.terkirim, [("uji@c.us", "Bisa QRIS kak 🙏")])

    def test_stop_tidak_dibalas(self):
        self.assertEqual(self.p(ev("uji@c.us", "STOP", "1")), "STOP_DIKUNCI")
        self.assertEqual(self.w.terkirim, [])
        self.assertTrue(any(json.loads(x)["kategori"] for x in self.log.with_name("notif-admin.jsonl").read_text().splitlines()))

    def test_pemilik_stok(self):
        self.ai.pemilik = {"pemilik@c.us"}
        self.assertEqual(self.p(ev("pemilik@c.us", "#stok ayam goreng habis", "1")), "PERINTAH_PEMILIK")
        self.assertIn("habis", self.w.terkirim[0][1])


if __name__ == "__main__":
    unittest.main()
