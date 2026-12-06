from datetime import date
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from waha_case import Case, Held

class CaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'case.sqlite'
        self.cfg = dict(session='fixture-session', owned_chat='fixture-owned-chat',
                        privacy_key=b'fixture-privacy-key-2026', engine='NOWEB', operator_provenance_verified=True, today=date(2026,12,6))
        self.case = Case(self.path, **self.cfg)
        self.counter = 0

    def tearDown(self):
        self.case.close()
        self.tmp.cleanup()

    def event(self, body, **fields):
        self.counter += 1
        return {'event':'message','session':'fixture-session', 'payload':
                {'id':str(self.counter),'from':'fixture-owned-chat','fromMe':False,'body':body,**fields}}

    def ingest(self, body):
        return self.case.ingest(self.event(body),trusted_event=True)

    def test_same_draft_20_to_25_preserves_details_bot_and_admin_status(self):
        self.ingest('mau katering rapat buat 20 orang')
        first = self.case.snapshot()
        self.ingest('Hemat, 10 Desember 2026, jam 12 siang WIB, di Tebet')
        middle = self.case.snapshot()
        self.assertEqual(middle['data']['subtotal_indicative'],600000)
        self.ingest('jadi 25 orang ya')
        last = self.case.snapshot()
        self.assertEqual([first['draft_id'],middle['draft_id']], [last['draft_id']]*2)
        self.assertEqual(last['data'],dict(quantity=25,package='Hemat',date='2026-12-10',
                        time='12:00 WIB',area='Tebet',subtotal_indicative=750000,source='K01',status='BUTUH_ADMIN'))
        self.assertEqual(last['mode'],'BOT')
        self.assertEqual(last['draft_count'],1)

    def test_restart_dedup_and_conflict_are_durable(self):
        e=self.event('20 orang')
        self.case.ingest(e,trusted_event=True)
        self.case.close()
        self.case=Case(self.path, **self.cfg)
        self.assertEqual(self.case.ingest(e,trusted_event=True)['status'],'duplicate')
        e['payload']['body']='25 orang'
        with self.assertRaises(Held): self.case.ingest(e,trusted_event=True)
        self.assertEqual(self.case.snapshot()['data']['quantity'],20)

    def test_wrong_binding_and_missing_identity_do_not_mutate(self):
        for field,value in [('from','fixture-other-chat'),('fromMe',None),('id','')]:
            e=self.event('20 orang',**{field:value})
            with self.assertRaises(Held): self.case.ingest(e,trusted_event=True)
        e=self.event('20 orang'); e['session']='wrong'
        with self.assertRaises(Held): self.case.ingest(e,trusted_event=True)
        self.assertEqual(self.case.snapshot(),{})

    def test_handoff_cancels_old_queue_and_only_notice_then_silence(self):
        self.ingest('20 orang')
        self.ingest('ADMIN')
        calls=[]
        def send(p): calls.append(p); return {'id':'fixture-remote'}
        self.assertEqual(self.case.send_once(send,enabled=True)['status'],'submitted')
        self.assertIn('berhenti',calls[0]['text'])
        self.ingest('halo?')
        self.assertEqual(self.case.send_once(send,enabled=True)['status'],'empty')
        self.assertEqual(len(calls),1)

    def test_stop_sticky_after_restart_and_no_outbound(self):
        self.ingest('20 orang'); self.ingest('STOP')
        self.case.close(); self.case=Case(self.path,**self.cfg)
        self.ingest('ADMIN'); self.ingest('25 orang')
        self.assertEqual(self.case.snapshot()['mode'],'STOP')
        self.assertEqual(self.case.send_once(lambda p:self.fail('sent'),enabled=True)['status'],'empty')

    def test_operator_app_reply_causes_handoff_without_bot_echo(self):
        self.ingest('20 orang')
        e=self.event('Saya admin',fromMe=True,to='fixture-owned-chat',source='app')
        e['event']='message.any'
        self.case.ingest(e,trusted_event=True)
        self.assertEqual(self.case.snapshot()['mode'],'HUMAN')
        self.ingest('halo lagi')
        self.assertEqual(self.case.send_once(lambda p:self.fail('sent'),enabled=True)['status'],'empty')

    def test_own_api_messages_ignored_no_mode_change(self):
        self.ingest('20 orang')
        e=self.event('Balasan',fromMe=True,to='fixture-owned-chat',source='api')
        self.assertEqual(self.case.ingest(e,trusted_event=True)['status'],'ignored_own_api')
        self.assertEqual(self.case.snapshot()['mode'],'BOT')

    def test_send_disabled_default(self):
        self.ingest('20 orang')
        with self.assertRaises(Held): self.case.send_once(lambda p:self.fail('sent'))
        self.assertEqual(self.case.db.execute('SELECT status FROM outbox').fetchone()[0],'QUEUED')

    def test_uncertain_blocks_all_future_sends_and_survives_restart(self):
        self.ingest('20 orang'); calls=[]
        def fail(p): calls.append(p); raise TimeoutError('fixture')
        self.assertEqual(self.case.send_once(fail,enabled=True)['status'],'uncertain')
        self.case.close(); self.case=Case(self.path,**self.cfg)
        self.ingest('25 orang')
        self.assertEqual(self.case.send_once(fail,enabled=True)['status'],'held_unreconciled_transport')
        self.assertEqual(len(calls),1)

    def test_crash_during_transport_leaves_submitting_without_replay(self):
        self.ingest('20 orang')
        def crash(p): raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt): self.case.send_once(crash,enabled=True)
        self.case.close(); self.case=Case(self.path,**self.cfg)
        self.assertEqual(self.case.send_once(lambda p:self.fail('replay'),enabled=True)['status'],'held_unreconciled_transport')

    def test_api_acceptance_not_delivery(self):
        self.ingest('20 orang')
        receipt=self.case.send_once(lambda p:{'id':'fixture-remote'},enabled=True)
        self.assertEqual(receipt['delivery'],'NOT_PROVEN')
        self.assertEqual(self.case.send_once(lambda p:self.fail('replay'),enabled=True)['status'],'empty')

    def test_database_binding_cannot_change(self):
        cfg={**self.cfg,'owned_chat':'fixture-other'}
        with self.assertRaises(Held): Case(self.path,**cfg)

    def test_expired_and_not_yet_valid_catalog_handoff(self):
        for day in [date(2027,1,1),date(2026,11,30)]:
            self.case.today=day
            self.assertEqual(self.case.policy('20 orang','BOT',{})[0],'HUMAN')

    def test_below_minimum_does_not_mutate_existing_draft(self):
        self.ingest('20 orang'); before=self.case.snapshot()
        self.ingest('jadi 5 orang')
        self.assertEqual(self.case.snapshot()['data'],before['data'])

    def test_natural_optout_from_bot_and_human_is_sticky(self):
        for phrase in ['jangan kirim pesan lanjutan lagi','jangan chat lagi','berhenti kirim']:
            self.assertEqual(self.case.policy(phrase,'BOT',{})[0],'STOP')
            self.assertEqual(self.case.policy(phrase,'HUMAN',{})[0],'STOP')

    def test_group_and_unsupported_engine_held(self):
        for cfg in [{**self.cfg,'owned_chat':'fixture@g.us'},{**self.cfg,'engine':'WEBJS'}]:
            with self.assertRaises(Held): Case(Path(self.tmp.name)/'other.sqlite',**cfg)

    def test_untrusted_event_and_unqualified_operator_held(self):
        with self.assertRaises(Held): self.case.ingest(self.event('20 orang'))
        self.case.operator_provenance_verified=False
        e=self.event('Saya admin',fromMe=True,to='fixture-owned-chat',source='app')
        with self.assertRaises(Held): self.case.ingest(e,trusted_event=True)
        self.assertEqual(self.case.snapshot(),{})

    def test_no_raw_chat_identity_persisted(self):
        self.ingest('20 orang')
        self.assertNotIn(b'fixture-owned-chat',self.path.read_bytes())

if __name__=='__main__': unittest.main(verbosity=2)
