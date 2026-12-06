"""Sambungkan Admin AI (admin-ai/admin_ai.py) ke WAHA yang sudah ada.

Dua mode:

  --dengar    Dengarkan pesan MASUK lewat WebSocket WAHA, jawab pakai Admin AI.
              Wajib --izin <chatId,...>: hanya chat di daftar ini yang dilayani
              (mulai dari nomor uji sendiri, jangan langsung semua pelanggan).
              Pesan fromMe diabaikan (mencegah bot membalas dirinya sendiri).
              Perintah pemilik (#stok, #bot) diterima dari --pemilik.

  --demo-uji  Demo di SATU chat uji milik sendiri: skrip mengirim pesan
              "Pelanggan uji" berlabel, Admin AI (LLM sungguhan) menjawab, lalu
              jawabannya dikirim ke chat yang sama dengan label. Dipakai untuk
              rekaman video. Semua pesan pelanggan di demo ini diketik skrip.

Environment: WAHA_API_KEY (wajib, dari penyimpanan privat), WAHA_BASE_URL
(default http://127.0.0.1:3001), WAHA_SESSION (default 'default'), plus
LLM_BASE_URL / LLM_API_KEY / LLM_MODEL untuk Admin AI.
WAHA = jalur WhatsApp unofficial: sesi bisa putus dan nomor bisa dibatasi.
Pakai nomor uji, jangan nomor utama, sampai lo yakin.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
import urllib.parse
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "admin-ai"))
import admin_ai  # noqa: E402


def h(x) -> str:
    return hashlib.sha256(str(x).encode()).hexdigest()


class Waha:
    def __init__(self, base, key, session):
        self.base, self.key, self.session = base.rstrip("/"), key, session

    def get(self, path):
        req = urllib.request.Request(self.base + path, headers={"X-Api-Key": self.key})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)

    def kirim(self, chat_id, teks):
        req = urllib.request.Request(self.base + "/api/sendText", method="POST",
                                     data=json.dumps({"session": self.session, "chatId": chat_id, "text": teks}).encode(),
                                     headers={"X-Api-Key": self.key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
            status = r.status
        mid = (data.get("key") or {}).get("id") or data.get("id")
        if not mid:
            raise RuntimeError("WAHA tidak mengembalikan ID pesan; anggap status kiriman TIDAK PASTI, jangan kirim ulang buta")
        return {"http": status, "id_hash": h(mid)[:16]}

    def cek_sesi(self):
        s = self.get(f"/api/sessions/{self.session}")
        if s.get("status") != "WORKING":
            raise SystemExit(f"Sesi WAHA {self.session} tidak WORKING ({s.get('status')}). Tidak ada yang dikirim.")
        return s


def proses_event(ev: dict, w, ai: admin_ai.AdminAI, izin: set[str], pemilik: set[str], log: Path):
    """Satu event WebSocket -> (opsional) satu balasan. Return status atau None kalau diabaikan."""
    p = ev.get("payload") or {}
    if ev.get("event") != "message" or p.get("fromMe"):
        return None  # hanya pesan masuk; balasan bot sendiri tidak diproses (anti-loop)
    chat = p.get("from") or ""
    if chat not in izin and chat not in pemilik:
        return None  # di luar daftar izin: tidak disentuh sama sekali
    hasil = ai.terima(chat, p.get("body") or "", msg_id=p.get("id"))
    kirim = w.kirim(chat, hasil["balas"]) if hasil["balas"] else None
    for n in ai.notif_admin:
        # notifikasi admin: ditulis ke file; sambungkan ke nomor admin sendiri kalau mau
        with open(log.with_name("notif-admin.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({**n, "chat_id": admin_ai.samar_id(n["chat_id"])}, ensure_ascii=False) + "\n")
    ai.notif_admin.clear()
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"chat": admin_ai.samar_id(chat), "status": hasil["status"], "mode": hasil["mode"],
                            "kirim": kirim, "at": admin_ai.now()}, ensure_ascii=False) + "\n")
    print(f"[{hasil['status']}] {admin_ai.samar_id(chat)} -> {'terkirim' if kirim else 'diam'}")
    return hasil["status"]


def dengar(w: Waha, ai: admin_ai.AdminAI, izin: set[str], pemilik: set[str], log: Path):
    import websocket  # pip install websocket-client
    q = urllib.parse.urlencode([("x-api-key", w.key), ("session", w.session), ("events", "message")])
    ws = websocket.create_connection(w.base.replace("http://", "ws://").replace("https://", "wss://") + "/ws?" + q, timeout=5)
    print(f"Mendengar {len(izin)} chat izin + {len(pemilik)} pemilik. Ctrl+C untuk berhenti.")
    try:
        while True:
            try:
                ev = json.loads(ws.recv() or "{}")
            except websocket.WebSocketTimeoutException:
                continue
            proses_event(ev, w, ai, izin, pemilik, log)
    finally:
        ws.close()


DEMO = [
    ("pelanggan-A", "kak ayam gorengnya ada ga ya"),
    ("pelanggan-B", "kak buat besok 30 bungkus ayam goreng bisa? buat kantor"),
    ("pemilik", "#stok ayam goreng habis"),
    ("pelanggan-C", "kak ayam gorengnya ada ga ya"),
    ("pelanggan-D", "kak ayamnya kemarin keras bgt, kecewa"),
    ("pelanggan-D", "halo kak? jadi gimana"),
]
LABEL = {"pelanggan-A": "🧪 Pelanggan uji A", "pelanggan-B": "🧪 Pelanggan uji B", "pelanggan-C": "🧪 Pelanggan uji C",
         "pelanggan-D": "🧪 Pelanggan uji D", "pemilik": "🧑‍🍳 Pemilik (uji)"}


def demo_uji(w: Waha, ai: admin_ai.AdminAI, chat_uji: str, keluar: Path, jeda: float, jam_label: str):
    keluar.mkdir(parents=True, exist_ok=True)
    claim = keluar / "DEMO.claim"
    fd = os.open(claim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # satu demo per folder: tidak ada kirim ulang buta
    os.close(fd)
    jurnal = {"jenis": "DEMO_CHAT_UJI_MILIK_SENDIRI", "pesan_pelanggan_diketik_skrip": True,
              "balasan_dari_llm": ai.llm.model, "jam_toko": jam_label, "langkah": []}

    def tulis():
        (keluar / "DEMO-JURNAL.json").write_text(json.dumps(jurnal, ensure_ascii=False, indent=2) + "\n")

    try:
        pembuka = (f"🧪 DEMO Admin AI · Kantin Rafi (fiktif)\nChat uji milik sendiri. Pesan pelanggan diketik skrip; "
                   f"balasan 🤖 ditulis LLM ({ai.llm.model}) lewat admin_ai.py. Jam toko disimulasikan {jam_label}.")
        jurnal["langkah"].append({"peran": "label", "teks": pembuka, "kirim": w.kirim(chat_uji, pembuka)})
        tulis()
        for peran, teks in DEMO:
            time.sleep(jeda)
            masuk = f"{LABEL[peran]}: {teks}"
            k1 = w.kirim(chat_uji, masuk)
            t0 = time.time()
            hasil = ai.terima(peran, teks, msg_id=f"demo-{peran}-{h(teks)[:8]}")
            langkah = {"peran": peran, "teks": teks, "kirim_masuk": k1, "status": hasil["status"], "mode": hasil["mode"],
                       "jejak": hasil["jejak"], "balas": hasil["balas"], "detik_llm": round(time.time() - t0, 1)}
            time.sleep(1.5)
            if peran == "pemilik" and hasil["balas"]:
                langkah["kirim_balas"] = w.kirim(chat_uji, f"✅ Sistem: {hasil['balas']}")
            elif hasil["balas"]:
                alat = [j["alat"] for j in hasil["jejak"] if j.get("alat")]
                langkah["kirim_balas"] = w.kirim(chat_uji, f"🤖 Admin AI: {hasil['balas']}")
                langkah["alat"] = alat
            else:
                langkah["kirim_balas"] = w.kirim(chat_uji, f"🔇 (bot diam · mode {hasil['mode']} · admin yang pegang chat ini)")
            if any((j.get("argumen") or {}).get("ambil_alih") for j in hasil["jejak"]):
                time.sleep(1.0)
                langkah["kirim_notif"] = w.kirim(chat_uji, "🔔 Notif ke admin: komplain → admin ambil alih, bot berhenti membalas chat ini.")
            jurnal["langkah"].append(langkah)
            tulis()
            print(f"{peran:12} {hasil['status']:14} {hasil['balas']!r}", flush=True)
        jurnal["selesai"] = admin_ai.now()
    except Exception as e:
        jurnal["error"] = type(e).__name__
        raise
    finally:
        tulis()


def main():
    ap = argparse.ArgumentParser()
    m = ap.add_mutually_exclusive_group(required=True)
    m.add_argument("--dengar", action="store_true")
    m.add_argument("--demo-uji", action="store_true")
    ap.add_argument("--izin", default="", help="chatId yang boleh dilayani, pisah koma (mode --dengar)")
    ap.add_argument("--pemilik", default="", help="chatId pemilik untuk #stok/#bot")
    ap.add_argument("--chat-uji", default=os.environ.get("CHAT_UJI", ""), help="chatId uji milik sendiri (mode --demo-uji)")
    ap.add_argument("--kerja", default="./hasil-admin-ai")
    ap.add_argument("--jam-demo", help="simulasikan jam toko, mis. 2026-12-07T14:05 (mode demo)")
    ap.add_argument("--jeda", type=float, default=4.0)
    a = ap.parse_args()

    key = os.environ.get("WAHA_API_KEY")
    if not key:
        raise SystemExit("Isi WAHA_API_KEY lewat environment privat (jangan ditulis di kode/rekaman).")
    w = Waha(os.environ.get("WAHA_BASE_URL", "http://127.0.0.1:3001"), key, os.environ.get("WAHA_SESSION", "default"))
    w.cek_sesi()
    kerja = Path(a.kerja)
    kerja.mkdir(parents=True, exist_ok=True)
    jam = None
    if a.jam_demo:
        tetap = datetime.fromisoformat(a.jam_demo).replace(tzinfo=admin_ai.WIB)
        jam = lambda: tetap  # noqa: E731
    if a.dengar:
        izin = {x for x in a.izin.split(",") if x}
        if not izin:
            raise SystemExit("Wajib --izin: mulai dari chat uji sendiri.")
        pemilik = {x for x in a.pemilik.split(",") if x}
        ai = admin_ai.buat(kerja, jam=jam, pemilik=pemilik)
        dengar(w, ai, izin, pemilik, kerja / "log-waha.jsonl")
    else:
        if not a.chat_uji:
            raise SystemExit("Wajib --chat-uji (atau CHAT_UJI): chat uji milik sendiri.")
        ai = admin_ai.buat(kerja / "data", jam=jam, pemilik={"pemilik"})
        demo_uji(w, ai, a.chat_uji, kerja, a.jeda, (a.jam_demo or "real").replace("T", " "))


if __name__ == "__main__":
    main()
