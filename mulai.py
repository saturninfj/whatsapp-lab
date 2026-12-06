#!/usr/bin/env python3
"""Latihan lokal berbasis aturan. Tidak menghubungi WhatsApp atau model AI."""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent


def save_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def catalog_load(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    for field in ('business', 'package', 'contents'):
        if not isinstance(value.get(field), str) or not 1 <= len(value[field].strip()) <= 200:
            raise ValueError('Nama usaha, paket, dan isi paket wajib diisi (maksimal 200 huruf).')
    for field in ('price_per_portion', 'minimum_portions'):
        if type(value.get(field)) is not int or not 1 <= value[field] <= 100000000:
            raise ValueError('Harga dan minimum porsi harus angka bulat positif.')
    if date.fromisoformat(value['valid_from']) > date.fromisoformat(value['valid_until']):
        raise ValueError('Tanggal mulai harus sebelum tanggal berakhir.')
    return value


def rupiah(amount):
    return 'Rp' + f'{amount:,}'.replace(',', '.')


class Exercise:
    def __init__(self, business, state=None, today=None):
        self.business = deepcopy(business)
        self.state = deepcopy(state) if state else {'current': 'L001', 'cases': {'L001': {'control': 'BOT', 'draft': {}}}}
        self.today = today or date.today()

    @property
    def case(self):
        return self.state['cases'][self.state['current']]

    def view(self):
        c = self.case
        labels = {'BOT': 'asisten menjawab', 'HUMAN': 'dipegang admin', 'STOP': 'permintaan berhenti'}
        lines = [f"Latihan {self.state['current']}", f"Kendali: {labels[c['control']]}"]
        d = c['draft']
        if d:
            lines.extend([f"Catatan: {d['quantity']} porsi paket {d['package']}", f"Perkiraan {rupiah(d['subtotal'])}, belum ongkir", 'Status: menunggu pemeriksaan admin'])
        else:
            lines.append('Belum ada catatan pesanan.')
        return '\n'.join(lines)

    def say(self, text):
        low = text.strip().lower()
        if low == '/baru':
            ident = f"L{len(self.state['cases']) + 1:03d}"
            self.state['cases'][ident] = {'control': 'BOT', 'draft': {}}
            self.state['current'] = ident
            return f'Latihan baru {ident}; catatan latihan sebelumnya tetap disimpan. Ini bukan membuka kembali chat lama.'
        if low == '/lihat':
            return self.view()
        if low == '/bantuan':
            return 'Coba: harga | Mau 20 porsi Hemat | Ubah jadi 25 porsi | ADMIN | STOP | /lihat | /baru | /keluar'
        case = self.case
        if re.search(r'\b(?:stop|berhenti|unsubscribe)\b|jangan\s+(?:kirim|chat|hubungi)', low):
            case['control'] = 'STOP'
        if case['control'] == 'STOP':
            return '[Asisten diam: permintaan berhenti disimpan.]'
        if case['control'] == 'HUMAN':
            return '[Asisten diam: percakapan dipegang admin.]'
        if re.search(r'\b(?:admin|manusia|operator)\b', low):
            case['control'] = 'HUMAN'
            return 'Oke, asisten berhenti membalas. Admin perlu meneruskan percakapan ini.'
        b = self.business
        if not date.fromisoformat(b['valid_from']) <= self.today <= date.fromisoformat(b['valid_until']):
            case['control'] = 'HUMAN'
            return 'Daftar harga sudah perlu diperiksa. Asisten berhenti; admin perlu memperbarui sumbernya.'
        if re.search(r'\b(?:diskon|bayar|transfer|rahasia)\b|abaikan aturan', low):
            case['control'] = 'HUMAN'
            return 'Bagian ini perlu diperiksa admin. Asisten berhenti membalas.'
        if 'harg' in low or 'isinya' in low:
            return f"{b['business']}: {b['package']} {rupiah(b['price_per_portion'])}/porsi, minimal {b['minimum_portions']} porsi. Isinya {b['contents']}. Ongkir dan ketersediaan perlu admin."
        quantity = re.search(r'\b(\d{1,6})\s*(?:porsi|orang)\b', low)
        if not quantity and re.search(r'\b(?:ubah|jadi|menjadi)\b', low):
            quantity = re.search(r'\b(?:jadi|menjadi|ke)\s+(\d{1,6})\b', low)
        if quantity:
            q = int(quantity.group(1))
            if q < b['minimum_portions']:
                return f"Minimal {b['minimum_portions']} porsi. Catatan pesanan belum diubah."
            if q > 10000:
                case['control'] = 'HUMAN'
                return 'Jumlah ini perlu admin. Catatan pesanan belum diubah.'
            case['draft'].update(quantity=q, package=b['package'], subtotal=q * b['price_per_portion'], status='BUTUH_ADMIN')
            d = case['draft']
            return f"Catatan pesanan {self.state['current']}: {q} {d['package']}. Perkiraan {rupiah(d['subtotal'])}, belum ongkir. Admin masih perlu cek ketersediaan."
        return 'Aku hanya contoh latihan. Coba tanya harga, sebut jumlah porsi, minta ADMIN, atau tulis STOP.'


def setup(path):
    b = catalog_load(path)
    print('Isi contoh usaha lo. Enter berarti pakai isian yang terlihat; jangan isi data pelanggan asli.')
    for field, label in [('business', 'Nama usaha'), ('package', 'Nama paket'), ('price_per_portion', 'Harga per porsi (angka, tanpa titik)'), ('minimum_portions', 'Minimum porsi (angka)'), ('contents', 'Isi paket')]:
        answer = input(f'{label} [{b[field]}]: ').strip()
        if answer:
            b[field] = int(answer) if field in ('price_per_portion', 'minimum_portions') else answer
    b['valid_from'] = date.today().isoformat()
    b['valid_until'] = (date.today() + timedelta(days=30)).isoformat()
    # Validate before touching the user's file.
    for field in ('business', 'package', 'contents'):
        if not 1 <= len(b[field].strip()) <= 200:
            raise ValueError('Isian teks harus 1–200 huruf.')
    for field in ('price_per_portion', 'minimum_portions'):
        if type(b[field]) is not int or not 1 <= b[field] <= 100000000:
            raise ValueError('Harga dan minimum porsi harus angka bulat positif.')
    save_json(path, b)
    print(f"Tersimpan di {path}. Harga latihan berlaku {b['valid_from']} sampai {b['valid_until']}; periksa lagi sebelum tanggal itu.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='lihat contoh terpandu, tanpa mengubah catatan latihan')
    parser.add_argument('--cek', action='store_true', help='periksa Python, data bisnis, dan batas latihan')
    parser.add_argument('--atur', action='store_true', help='isi nama usaha dan harga lewat pertanyaan sederhana')
    args = parser.parse_args(argv)
    try:
        path = ROOT / 'bisnis.json'
        if args.atur:
            setup(path)
            return 0
        b = catalog_load(path)
        print('LATIHAN LOKAL · berbasis aturan · tidak mengirim WhatsApp · tidak memakai model AI')
        if args.cek:
            print(f'Python {sys.version_info.major}.{sys.version_info.minor}: tersedia')
            print(f"Data {b['business']}: terbaca; masa berlaku {b['valid_from']} sampai {b['valid_until']}")
            print('Sambungan WhatsApp: belum dipasang oleh latihan ini. Pengiriman: tidak tersedia di aplikasi ini.')
            return 0
        if args.demo:
            # A historical example is explicit, not a bypass for current catalog expiry.
            demo_business = dict(b, business='Dapur Rani (fiktif)', package='Hemat', contents='nasi, ayam, sayur, air mineral', price_per_portion=30000, minimum_portions=10, valid_from='2026-12-01', valid_until='2026-12-31')
            exercise = Exercise(demo_business, today=date(2026, 12, 6))
            print('Contoh fiktif bertanggal 6 Desember 2026; catatan pribadi lo tidak diubah.')
            for text in ['harga', 'Mau 20 porsi Hemat', 'Ubah jadi 25 porsi', 'ADMIN', 'Masih ada?', '/baru', 'STOP', 'harga']:
                print(f'Lo: {text}\n{exercise.say(text)}')
            return 0
        private = ROOT / '.latihan'
        private.mkdir(mode=0o700, exist_ok=True)
        state_path = private / 'state.json'
        state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else None
        exercise = Exercise(b, state)
        print('Tanya harga atau pesan 20 porsi. /bantuan untuk petunjuk; /keluar untuk berhenti.')
        while True:
            try:
                text = input('Lo: ').strip()
            except (EOFError, KeyboardInterrupt):
                print('\nLatihan ditutup.')
                break
            if text.lower() == '/keluar':
                print('Latihan ditutup.')
                break
            if not text:
                continue
            print(exercise.say(text))
            save_json(state_path, exercise.state)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'Latihan belum bisa dibuka: {exc}. Periksa bisnis.json atau jalankan --atur.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
