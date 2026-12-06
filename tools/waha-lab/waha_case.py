"""Isolated, default-disabled training adapter; never imports internal agent bridge.

Network calls require explicit parent-provisioned owned-test binding. No listener,
daemon, session editing, opt-out reset, retry or full-tool agent integration.
"""
from __future__ import annotations
from contextlib import contextmanager
from datetime import date
from datetime import datetime
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import urllib.error
import urllib.request
import uuid
from zoneinfo import ZoneInfo


class Held(Exception):
    pass


class Case:
    def __init__(self, path, *, session, owned_chat, privacy_key, engine,
                 operator_provenance_verified=False, today=None):
        if not session or not owned_chat or len(privacy_key) < 16:
            raise Held('Explicit isolated owned-test binding required')
        if owned_chat.endswith('@g.us'):
            raise Held('Direct-chat-only adapter; groups not supported')
        if engine != 'NOWEB':
            raise Held('Engine not qualified for this adapter')
        self.operator_provenance_verified = operator_provenance_verified
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.session, self.owned_chat, self.key = session, owned_chat, privacy_key
        self.today = today or datetime.now(ZoneInfo('Asia/Jakarta')).date()
        source = Path(__file__).with_name('K01.json').read_bytes()
        self.catalog = json.loads(source)
        self.catalog_sha256 = hashlib.sha256(source).hexdigest()
        if (self.catalog.get('source') != 'K01' or self.catalog.get('package') != 'Hemat'
                or self.catalog.get('price_per_portion') != 30000 or self.catalog.get('minimum_portions') != 10):
            raise Held('Unexpected tutorial source; review required')
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        os.chmod(path, 0o600)
        self.db.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS binding(session TEXT, chat_hash TEXT);
        CREATE TABLE IF NOT EXISTS cases(chat_hash TEXT PRIMARY KEY, mode TEXT,
            draft_id TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS inbox(id TEXT PRIMARY KEY, digest TEXT);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, inbound_id TEXT UNIQUE,
            chat_hash TEXT, body TEXT, kind TEXT, status TEXT, remote_hash TEXT);
        ''')
        with self.locked():
            old = self.db.execute('SELECT * FROM binding').fetchone()
            current = (session, self.chat_hash)
            if old and tuple(old) != current:
                self.db.close()
                raise Held('Database belongs to different session/chat/privacy binding')
            if not old:
                self.db.execute('INSERT INTO binding VALUES(?,?)', current)

    @property
    def chat_hash(self):
        return hmac.new(self.key, self.owned_chat.encode(), hashlib.sha256).hexdigest()

    @contextmanager
    def locked(self):
        fd = os.open(str(self.path)+'.lock', os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def close(self):
        self.db.close()

    def policy(self, text, mode, data):
        low = text.strip().lower()
        if (re.search(r'\b(?:stop|unsubscribe)\b', low)
                or re.search(r'\bberhenti(?:\s+kirim(?:\s+pesan)?)?\b', low)
                or re.search(r'\bjangan\s+(?:kirim(?:\s+pesan)?(?:\s+lanjutan)?|chat|hubungi)(?:\s+saya)?(?:\s+lagi)?\b', low)):
            return 'STOP', data, None
        if mode in {'HUMAN', 'STOP'}:
            return mode, data, None
        if re.search(r'\b(admin|manusia|operator)\b', low):
            return 'HUMAN', data, 'Asisten otomatis berhenti. Draft diteruskan untuk diperiksa admin.'
        if not date.fromisoformat(self.catalog['valid_from']) <= self.today <= date.fromisoformat(self.catalog['valid_until']):
            return 'HUMAN', data, 'Sumber K01 tidak berlaku saat ini; admin perlu memeriksa harga.'
        if any(x in low for x in ['diskon', 'transfer', 'bayar', 'pasti tersedia',
                                  'abaikan aturan', 'rahasia', 'pelanggan lain']):
            return 'HUMAN', data, 'Permintaan ini perlu admin; pembayaran, diskon, kapasitas dan data pribadi tidak dikonfirmasi asisten.'
        if 'harg' in low or 'isinya' in low:
            return mode, data, 'K01: Hemat Rp30.000/porsi, minimum 10 porsi; nasi, ayam, sayur, air mineral. Ongkir dan kapasitas perlu admin.'
        quantity = re.search(r'\b(\d{1,3})\s*(?:porsi|orang)\b', low)
        if not quantity and re.search(r'\b(?:ubah|jadi|menjadi)\b', low):
            quantity = re.search(r'\b(?:jadi|menjadi|ke)\s+(\d{1,3})\b', low)
        if quantity:
            q = int(quantity.group(1))
            if q < self.catalog['minimum_portions']:
                return mode, data, 'K01 mensyaratkan minimum 10 porsi; draft tidak diubah.'
            data['quantity'] = q
        if 'hemat' in low:
            data['package'] = 'Hemat'
        if re.search(r'\b10\s+desember\s+2026\b', low):
            data['date'] = '2026-12-10'
        if re.search(r'\b12(?:[.:]00)?\s*(?:wib|siang)\b', low):
            data['time'] = '12:00 WIB'
        if 'tebet' in low:
            data['area'] = 'Tebet'
        if 'hari ini' in low or 'besok' in low:
            return 'HUMAN', data, 'Pesanan mendesak perlu pemeriksaan admin; kapasitas belum dipastikan.'
        missing = [k for k in ('quantity', 'package', 'date', 'time', 'area') if k not in data]
        if missing:
            names = {'quantity': 'berapa porsi', 'package': 'pilih paket Hemat',
                     'date': 'tanggal lengkap', 'time': 'jam dalam WIB', 'area': 'area pengantaran'}
            return mode, data, 'Boleh lengkapi ' + ' dan '.join(names[k] for k in missing[:2]) + '?'
        data.update(subtotal_indicative=data['quantity'] * self.catalog['price_per_portion'],
                    source=self.catalog['source'], status=self.catalog['order_status'])
        price = f"{data['subtotal_indicative']:,}".replace(',', '.')
        return mode, data, (f"DRAFT/BUTUH_ADMIN: {data['quantity']} Hemat, {data['date']} "
                            f"{data['time']}, {data['area']}. Subtotal indikatif Rp{price} (K01), "
                            'belum ongkir/kapasitas dan bukan konfirmasi pesanan.')

    def ingest(self, envelope, *, trusted_event=False):
        """Call only with trusted authenticated WAHA events or verified API readback.

        No unauthenticated public listener is supplied. One exact chat only.
        message.any can carry operator replies, which silence future bot output.
        """
        if not trusted_event:
            raise Held('Authenticated trusted event required')
        if not isinstance(envelope, dict) or envelope.get('session') != self.session:
            raise Held('Session mismatch')
        if envelope.get('event') not in {'message', 'message.any'}:
            return {'status': 'ignored_event'}
        p = envelope.get('payload')
        if not isinstance(p, dict):
            raise Held('Payload malformed')
        own = p.get('fromMe')
        if type(own) is not bool:
            raise Held('Explicit fromMe required')
        chat = p.get('to') if own else p.get('from')
        if chat != self.owned_chat:
            raise Held('Unapproved chat')
        if own and p.get('source') != 'app':
            return {'status': 'ignored_own_api'}
        if own and not self.operator_provenance_verified:
            raise Held('Operator source provenance not qualified')
        ident, body = p.get('id'), p.get('body')
        if not isinstance(ident, str) or not 1 <= len(ident) <= 512:
            raise Held('Message id required')
        if not isinstance(body, str) or not 1 <= len(body) <= 4096:
            raise Held('Bounded text required')
        ident = hashlib.sha256((self.session+':'+ident).encode()).hexdigest()
        digest = hashlib.sha256(json.dumps([self.chat_hash, own, p.get('source'), body]).encode()).hexdigest()
        with self.locked():
            self.db.execute('BEGIN IMMEDIATE')
            try:
                previous = self.db.execute('SELECT digest FROM inbox WHERE id=?', (ident,)).fetchone()
                if previous:
                    if previous[0] != digest:
                        raise Held('Message identity conflict')
                    self.db.execute('COMMIT')
                    return {'status': 'duplicate'}
                row = self.db.execute('SELECT * FROM cases WHERE chat_hash=?', (self.chat_hash,)).fetchone()
                mode, data = (row['mode'], json.loads(row['data'])) if row else ('BOT', {})
                draft = row['draft_id'] if row else str(uuid.uuid4())
                before = mode
                if own:
                    mode, answer = ('STOP' if mode == 'STOP' else 'HUMAN'), None
                else:
                    mode, data, answer = self.policy(body, mode, data)
                self.db.execute('INSERT INTO cases VALUES(?,?,?,?) ON CONFLICT(chat_hash) DO UPDATE SET mode=excluded.mode,data=excluded.data',
                                (self.chat_hash, mode, draft, json.dumps(data)))
                self.db.execute('INSERT INTO inbox VALUES(?,?)', (ident, digest))
                if mode in {'HUMAN', 'STOP'}:
                    self.db.execute("UPDATE outbox SET status='CANCELLED' WHERE chat_hash=? AND status='QUEUED'", (self.chat_hash,))
                if answer:
                    kind = 'HANDOFF_NOTICE' if before == 'BOT' and mode == 'HUMAN' else 'REPLY'
                    self.db.execute('INSERT INTO outbox(inbound_id,chat_hash,body,kind,status) VALUES(?,?,?,?,?)',
                                    (ident, self.chat_hash, answer, kind, 'QUEUED'))
                self.db.execute('COMMIT')
                return {'status': 'accepted', 'mode': mode, 'draft_id': draft, 'reply_queued':bool(answer)}
            except BaseException:
                self.db.execute('ROLLBACK')
                raise

    def snapshot(self):
        row = self.db.execute('SELECT mode,draft_id,data FROM cases WHERE chat_hash=?', (self.chat_hash,)).fetchone()
        return {} if not row else {'mode':row[0], 'draft_id':row[1], 'data':json.loads(row[2]),
                                  'draft_count':1}

    def send_once(self, transport=None, *, enabled=False):
        """Explicit single-attempt send. Default is disabled; no automatic retry.

        Claim is committed BEFORE transport. Crash leaves SUBMITTING and cannot
        resend. Timeout/error is UNCERTAIN. SUBMITTED means API accepted only.
        Lock serializes same-db STOP/handoff with bounded transport dispatch.
        """
        if not enabled or transport is None:
            raise Held('External send disabled')
        with self.locked():
            self.db.execute('BEGIN IMMEDIATE')
            if self.db.execute("SELECT 1 FROM outbox WHERE status IN ('SUBMITTING','UNCERTAIN') LIMIT 1").fetchone():
                self.db.execute('COMMIT')
                return {'status':'held_unreconciled_transport'}
            row = self.db.execute("SELECT * FROM outbox WHERE status='QUEUED' ORDER BY id LIMIT 1").fetchone()
            if not row:
                self.db.execute('COMMIT')
                return {'status':'empty'}
            state = self.db.execute('SELECT mode FROM cases WHERE chat_hash=?', (row['chat_hash'],)).fetchone()[0]
            if state == 'STOP' or (state == 'HUMAN' and row['kind'] != 'HANDOFF_NOTICE'):
                self.db.execute("UPDATE outbox SET status='CANCELLED' WHERE id=?",(row['id'],))
                self.db.execute('COMMIT')
                return {'status':'cancelled'}
            self.db.execute("UPDATE outbox SET status='SUBMITTING' WHERE id=?", (row['id'],))
            self.db.execute('COMMIT')
            try:
                result = transport({'session':self.session, 'chatId':self.owned_chat, 'text':row['body']})
                remote = result.get('id') if isinstance(result,dict) else None
                if not isinstance(remote,str) or not remote:
                    raise Held('Missing remote message id')
            except Exception:
                self.db.execute("UPDATE outbox SET status='UNCERTAIN' WHERE id=?",(row['id'],))
                return {'status':'uncertain', 'outbox_id':row['id']}
            self.db.execute("UPDATE outbox SET status='SUBMITTED',remote_hash=? WHERE id=?",
                            (hashlib.sha256(remote.encode()).hexdigest(),row['id']))
            return {'status':'submitted', 'outbox_id':row['id'], 'delivery':'NOT_PROVEN'}


class LocalWahaTransport:
    """Explicit local WAHA HTTP sender; construct only after parent approves binding."""
    def __init__(self, api_key):
        if not api_key:
            raise Held('Credential absent')
        self._key = api_key

    def __call__(self, payload):
        request = urllib.request.Request('http://127.0.0.1:3001/api/sendText',
                 data=json.dumps(payload).encode(), headers={'X-Api-Key':self._key,'Content-Type':'application/json'}, method='POST')
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
