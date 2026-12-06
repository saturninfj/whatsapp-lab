from datetime import date
from pathlib import Path
import tempfile,unittest
from selfchat_runner import ControlledState
from waha_case import Case,Held

class ControlledTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.c=Case(Path(self.tmp.name)/'case.db',session='default',owned_chat='fixture-self',privacy_key=b'fixture-private-2026',engine='NOWEB',today=date(2026,12,6));self.state=ControlledState(self.c);self.count=0
 def tearDown(self):self.c.close();self.tmp.cleanup()
 def env(self,text,**changes):
  self.count+=1;body='[fixture/A/PENGUJI]: '+text
  p={'id':str(self.count),'from':'fixture-self','fromMe':True,'source':'api','body':body};p.update(changes)
  return {'event':'message.any','session':'default','payload':p},body
 def ingest(self,text,actor='PENGUJI'):
  e,b=self.env(text);return self.state.ingest(e,expected_body=b,actor=actor)
 def test_never_accepts_external_or_unrelated_source_as_self_input(self):
  for fields in [{'fromMe':False},{'source':'app'},{'from':'other'},{'body':'different'}]:
   e,b=self.env('20 orang',**fields)
   with self.assertRaises(Held):self.state.ingest(e,expected_body=b,actor='PENGUJI')
  self.assertEqual(self.c.snapshot(),{})
 def test_provenance_preserved_separate_scripted_role(self):
  e,b=self.env('20 orang');r=self.state.ingest(e,expected_body=b,actor='PENGUJI')
  self.assertIs(e['payload']['fromMe'],True);self.assertIs(r['actual_fromMe'],True);self.assertEqual(r['effective_role'],'SCRIPTED_PENGUJI')
 def test_actual_role_policy_preserves_one_draft_revision(self):
  self.ingest('20 orang');self.ingest('Hemat, 10 Desember 2026 jam 12 WIB, Tebet')
  old=self.c.snapshot();self.ingest('jadi 25 orang');new=self.c.snapshot()
  self.assertEqual(old['draft_id'],new['draft_id']);self.assertEqual(new['data']['subtotal_indicative'],750000);self.assertEqual(new['mode'],'BOT')
 def test_scripted_operator_suppresses_future_reply_and_cancels_queue(self):
  self.ingest('20 orang');self.ingest('Operator latihan',actor='OPERATOR');self.ingest('halo')
  self.assertEqual(self.c.snapshot()['mode'],'HUMAN');self.assertEqual(self.c.send_once(lambda x:self.fail('unexpected'),enabled=True)['status'],'empty')
 def test_stop_stays_after_operator_and_later_inputs(self):
  self.ingest('STOP');self.ingest('Operator latihan',actor='OPERATOR');self.ingest('20 orang')
  self.assertEqual(self.c.snapshot()['mode'],'STOP');self.assertEqual(self.c.send_once(lambda x:self.fail('unexpected'),enabled=True)['status'],'empty')
 def test_duplicate_event_does_not_create_second_response(self):
  e,b=self.env('20 orang');self.state.ingest(e,expected_body=b,actor='PENGUJI');self.assertEqual(self.state.ingest(e,expected_body=b,actor='PENGUJI')['status'],'duplicate')
  self.assertEqual(self.c.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],1)

class RunnerFailureTests(unittest.TestCase):
 def make_runner(self,root):
  from selfchat_runner import Runner
  runner=Runner.__new__(Runner);runner.root=Path(root);runner.private=Path(root)/'private';runner.private.mkdir();runner.case=None;runner.ws=None;runner.phase='fixture';runner.done=False;runner.records=[];runner.last_state={};runner.save=lambda:None;runner.publish=lambda:None
  return runner
 def test_failure_report_does_not_write_credential_bearing_exception(self):
  import json
  with tempfile.TemporaryDirectory() as td:
   r=self.make_runner(td)
   def fail():raise RuntimeError('ws://fixture/ws?x-api-key=fixture-sensitive-value')
   r.connect=fail
   with self.assertRaises(RuntimeError):r.run()
   report=(Path(td)/'RUN-FAILURE.json').read_text()
   self.assertNotIn('fixture-sensitive-value',report);self.assertNotIn('x-api-key',report)
   self.assertEqual(json.loads(report)['error_type'],'RuntimeError')
   self.assertTrue(json.loads((Path(td)/'CLEANUP.json').read_text())['websocket_closed'])
 def test_close_failure_never_claims_socket_closed(self):
  import json
  class FailedSocket:
   connected=True
   def close(self):raise RuntimeError('fixture close failure')
  with tempfile.TemporaryDirectory() as td:
   r=self.make_runner(td);r.ws=FailedSocket();report={}
   c=r.finalize(report)
   self.assertFalse(c['websocket_closed']);self.assertFalse(report['websocket_closed']);self.assertFalse(report['cleanup_confirmed'])
   self.assertEqual(json.loads((Path(td)/'LIVE-ACCEPTANCE.json').read_text())['websocket_closed'],False)
 def test_acceptance_records_socket_close_only_after_actual_close(self):
  class Socket:
   connected=True
   def close(self):self.connected=False
  with tempfile.TemporaryDirectory() as td:
   r=self.make_runner(td);r.ws=Socket();report={};r.finalize(report)
   self.assertFalse(r.ws.connected);self.assertTrue(report['websocket_closed']);self.assertTrue(report['cleanup_confirmed'])

if __name__=='__main__':unittest.main(verbosity=2)
