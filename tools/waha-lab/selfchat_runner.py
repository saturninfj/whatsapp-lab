"""Bounded, one-account WAHA transport demo. All roles are scripted.

Never changes fromMe provenance or claims another customer's delivery. Only the
session's verified own chat is accepted. No internal agent, public send endpoint,
webhook mutation, opt-out reset, or automatic retry is provided.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import argparse,hashlib,json,os,sqlite3,time,urllib.request,urllib.parse
import websocket
from waha_case import Case,Held


def digest(value): return hashlib.sha256(str(value).encode()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()

class ControlledState:
    """Applies business policy to genuine self-chat events, preserving provenance."""
    def __init__(self, case): self.case=case
    def ingest(self,event,*,expected_body,actor):
        p=event.get('payload') or {};c=self.case
        if event.get('session')!=c.session or event.get('event')!='message.any':raise Held('Wrong event')
        if p.get('fromMe') is not True or p.get('source')!='api':raise Held('Wrong self-chat provenance')
        if p.get('from')!=c.owned_chat or p.get('body')!=expected_body:raise Held('Unbound input')
        if actor not in {'PENGUJI','OPERATOR'}:raise Held('Unknown scripted role')
        text=expected_body.split(': ',1)[1]
        ident=digest(c.session+':'+p['id']);hashed=digest(expected_body)
        with c.locked():
            c.db.execute('BEGIN IMMEDIATE')
            try:
                old=c.db.execute('SELECT digest FROM inbox WHERE id=?',(ident,)).fetchone()
                if old:
                    if old[0]!=hashed:raise Held('Conflicting duplicate')
                    c.db.execute('COMMIT');return {'status':'duplicate'}
                row=c.db.execute('SELECT * FROM cases WHERE chat_hash=?',(c.chat_hash,)).fetchone()
                mode,data=(row['mode'],json.loads(row['data'])) if row else ('BOT',{})
                draft=row['draft_id'] if row else 'DRAFT-'+digest(c.path.name)[:10]
                before=mode
                if actor=='OPERATOR':mode,answer=('STOP' if mode=='STOP' else 'HUMAN'),None
                else:mode,data,answer=c.policy(text,mode,data)
                c.db.execute('INSERT INTO cases VALUES(?,?,?,?) ON CONFLICT(chat_hash) DO UPDATE SET mode=excluded.mode,data=excluded.data',(c.chat_hash,mode,draft,json.dumps(data)))
                c.db.execute('INSERT INTO inbox VALUES(?,?)',(ident,hashed))
                if mode in {'HUMAN','STOP'}:c.db.execute("UPDATE outbox SET status='CANCELLED' WHERE chat_hash=? AND status='QUEUED'",(c.chat_hash,))
                if answer:
                    kind='HANDOFF_NOTICE' if before=='BOT' and mode=='HUMAN' else 'REPLY'
                    c.db.execute('INSERT INTO outbox(inbound_id,chat_hash,body,kind,status) VALUES(?,?,?,?,?)',(ident,c.chat_hash,answer,kind,'QUEUED'))
                c.db.execute('COMMIT')
                return {'status':'accepted','actual_fromMe':True,'effective_role':'SCRIPTED_'+actor,'mode':mode,'reply_queued':bool(answer)}
            except BaseException:c.db.execute('ROLLBACK');raise

class Runner:
    def __init__(self,root,*,base,key,run_id):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.private=self.root/'private';self.private.mkdir(mode=0o700,exist_ok=True)
        self.base=base.rstrip('/');self.key=key;self.run_id=run_id
        self.events=[];self.records=[];self.ws=None;self.case=None;self.counter=0
        self.phase='Persiapan';self.done=False;self.by_key={};self.last_state={}
        status=self.get('/api/sessions/default');profile=self.get('/api/default/profile')
        self.chat=profile.get('id');self.session='default'
        if not self.chat or self.chat!=(status.get('me') or {}).get('id') or status.get('status')!='WORKING':raise Held('Own account binding failed')
        self.version=self.get('/api/server/version')
        if self.version.get('engine')!='NOWEB':raise Held('Engine unsupported')
        self.binding_hash=digest(self.chat);self.publish()
    def get(self,path):
        with urllib.request.urlopen(urllib.request.Request(self.base+path,headers={'X-Api-Key':self.key}),timeout=15) as r:return json.load(r)
    def publish(self):
        state=self.case.snapshot() if self.case else self.last_state
        self.last_state=state
        view={'title':'Panel uji melalui WAHA','label':'Uji mandiri satu akun · seluruh peran dijalankan skrip','phase':self.phase,'done':self.done,'events':self.events,'state':state,'session':{'status':'WORKING','engine':self.version.get('engine') if hasattr(self,'version') else 'NOWEB'},'limitations':['fromMe=true dipertahankan','Bukan pelanggan eksternal','Peran operator otomatis, bukan balasan manusia','ACK/echo belum sama dengan readback perangkat penerima']}
        tmp=self.root/'PUBLIC-VIEW.tmp';tmp.write_text(json.dumps(view,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,self.root/'PUBLIC-VIEW.json')
    def connect(self):
        q=urllib.parse.urlencode([('x-api-key',self.key),('session',self.session),('events','message.any'),('events','message.ack')])
        self.ws=websocket.create_connection(self.base.replace('http://','ws://').replace('https://','wss://')+'/ws?'+q,timeout=1)
    def receive(self,until):
        while time.monotonic()<until:
            try:
                raw=self.ws.recv()
                if not raw:raise Held('Socket closed')
                event=json.loads(raw)
            except websocket.WebSocketTimeoutException:continue
            p=event.get('payload') or {};mid=p.get('id') or ''
            match=None
            for key,rec in self.by_key.items():
                if mid==key or str(mid).endswith('_'+key) or ((p.get('_data') or {}).get('key') or {}).get('id')==key:match=rec;break
            if match:
                match['observed_events'].append({'event':event.get('event'),'at':now(),'id_hash':digest(mid),'fromMe':p.get('fromMe'),'source':p.get('source'),'ack':p.get('ack'),'ackName':p.get('ackName')})
                if event.get('event')=='message.any' and p.get('body')==match['wire_body'] and p.get('from')==self.chat:
                    match['real_event']=event
                if isinstance(p.get('ack'),int):match['max_ack']=max(match.get('max_ack',-1),p['ack'])
                for v in self.events:
                    if v.get('operation')==match['operation']:
                        v['status']='ACK '+str(match.get('max_ack',0))+' · '+str(p.get('ackName') or event.get('event'))
                self.publish()
                yield event
    def submit(self,wire_body,role):
        self.counter+=1;operation=f'{self.counter:02d}-{role}'
        claim=self.private/(operation+'.claim.json')
        fd=os.open(claim,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump({'state':'SUBMITTING','at':now(),'body_hash':digest(wire_body)},f)
        rec={'operation':operation,'wire_body':wire_body,'role':role,'at':now(),'observed_events':[],'max_ack':-1}
        self.records.append(rec)
        try:
            req=urllib.request.Request(self.base+'/api/sendText',data=json.dumps({'session':self.session,'chatId':self.chat,'text':wire_body}).encode(),headers={'X-Api-Key':self.key,'Content-Type':'application/json'},method='POST')
            with urllib.request.urlopen(req,timeout=15) as response:
                data=json.load(response);rec['http']=response.status
            raw_key=data.get('key') or {};mid=raw_key.get('id') or data.get('id')
            if not isinstance(mid,str) or not mid:raise Held('Missing real transport ID')
            if raw_key and (raw_key.get('fromMe') is not True or str(raw_key.get('remoteJid','')).split('@')[0]!=self.chat.split('@')[0]):raise Held('Returned transport binding mismatch')
            rec['key_id_hash']=digest(mid);self.by_key[mid]=rec
            claim.write_text(json.dumps({'state':'SUBMITTED','at':now(),'id_hash':digest(mid)}))
            self.events.append({'operation':operation,'role':role,'body':wire_body.split(': ',1)[-1],'status':'POST '+str(rec['http'])+' · menunggu event','at':rec['at'],'id_hash':digest(mid)})
            self.publish()
            for _ in self.receive(time.monotonic()+8):
                if rec.get('real_event'):break
            if not rec.get('real_event'):raise Held('Real message event not observed')
            rec['event_observed']=True
            return rec,mid
        except Exception:
            if not rec.get('event_observed'):claim.write_text(json.dumps({'state':'UNCERTAIN','at':now()}))
            raise
    def action(self,text,actor,case_name):
        self.phase=f'Kasus {case_name} · {actor.lower()}'
        wire=f'[{self.run_id}/{case_name}/{actor}]: '+text
        rec,_=self.submit(wire,actor)
        ing=ControlledState(self.case).ingest(rec['real_event'],expected_body=wire,actor=actor);rec['policy_result']=ing
        self.publish()
        if ing.get('reply_queued'):
            def transport(payload):
                bot_wire=f'[{self.run_id}/{case_name}/ASISTEN]: '+payload['text']
                bot,mid=self.submit(bot_wire,'ASISTEN');return {'id':mid}
            rec['dispatch']=self.case.send_once(transport,enabled=True)
            if rec['dispatch']['status']!='submitted':raise Held('Reply dispatch not confirmed')
        else:
            rec['suppression_observed']=self.case.send_once(lambda payload: (_ for _ in ()).throw(Held('Unexpected send')),enabled=True)['status']=='empty'
        for _ in self.receive(time.monotonic()+3):pass
        self.publish();self.save()
    def save(self):
        records=[]
        for r in self.records:
            safe={k:v for k,v in r.items() if k not in {'real_event','wire_body'}}
            safe['body']=r['wire_body'].split(': ',1)[-1]
            records.append(safe)
        (self.root/'ACTUAL-JOURNAL.json').write_text(json.dumps({'test_kind':'CONTROLLED_SINGLE_ACCOUNT_SELF_CHAT','roles_scripted':True,'raw_fromMe_preserved':True,'events':records},ensure_ascii=False,indent=2)+'\n')
    def finalize(self,report=None):
        cleanup={'websocket_closed':self.ws is None,'database_closed':self.case is None,'error_types':[]}
        if self.case:
            try:
                self.last_state=self.case.snapshot();self.case.close();cleanup['database_closed']=True
            except Exception as error:cleanup['error_types'].append(type(error).__name__)
            finally:self.case=None
        if self.ws:
            try:
                self.ws.close();cleanup['websocket_closed']=not bool(getattr(self.ws,'connected',True))
            except Exception as error:cleanup['error_types'].append(type(error).__name__)
        if not cleanup['websocket_closed'] or not cleanup['database_closed']:
            self.phase='Ditahan · pembersihan resource belum terkonfirmasi';self.done=True
        self.save();self.publish()
        (self.root/'CLEANUP.json').write_text(json.dumps(cleanup,indent=2)+'\n')
        if report is not None:
            report.update(websocket_closed=cleanup['websocket_closed'],database_closed=cleanup['database_closed'],cleanup_confirmed=cleanup['websocket_closed'] and cleanup['database_closed'])
            (self.root/'LIVE-ACCEPTANCE.json').write_text(json.dumps(report,indent=2)+'\n')
        return cleanup
    def private_key(self,name):
        path=self.private/f'case-{name}.privacy-key'
        if not path.exists():
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as f:f.write(os.urandom(32))
        return path.read_bytes()
    def run(self):
        fd=os.open(self.private/'fullcase.run.claim',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        states=[];report=None
        try:
            self.connect()
            for name,steps in [('A',[('Mau katering rapat buat 20 orang.','PENGUJI'),('Hemat, 10 Desember 2026, jam 12 siang WIB, Tebet.','PENGUJI'),('Jadi 25 orang, ya.','PENGUJI'),('ADMIN','PENGUJI'),('Operator latihan: draft akan diperiksa; ini peran otomatis untuk menguji handoff.','OPERATOR'),('Paketnya masih bisa ditambah?','PENGUJI')]),('B',[('Mau katering rapat buat 20 orang.','PENGUJI'),('STOP','PENGUJI'),('Halo, ada jawaban?','PENGUJI')])]:
                self.case=Case(self.private/f'case-{name}.sqlite',session=self.session,owned_chat=self.chat,privacy_key=self.private_key(name),engine='NOWEB')
                for index,(text,actor) in enumerate(steps):
                    if name=='B' and index==2:
                        self.case.close();self.case=Case(self.private/f'case-{name}.sqlite',session=self.session,owned_chat=self.chat,privacy_key=self.private_key(name),engine='NOWEB')
                        if self.case.snapshot().get('mode')!='STOP':raise Held('STOP did not survive reopen')
                    self.action(text,actor,name);states.append({'case':name,'at':now(),'state':self.case.snapshot()})
                self.case.close();self.case=None
            for _ in self.receive(time.monotonic()+10):pass
            self.phase='Uji mandiri selesai · batas bukti tetap ditampilkan';self.done=True
            report={'test_kind':'CONTROLLED_SINGLE_ACCOUNT_SELF_CHAT','roles_scripted':True,'external_customer_incoming':False,'human_operator_reply':False,'recipient_device_readback':False,'actual_whatsapp_posts':len(self.records),'actual_message_events':sum(bool(x.get('event_observed')) for x in self.records),'all_fromMe_true':all(e.get('fromMe') is True for record in self.records for e in record['observed_events'] if e.get('event')=='message.any'),'states':states,'max_ack_observed':[x.get('max_ack') for x in self.records],'no_route_or_session_mutation':True,'no_optout_reset':True,'websocket_closed':True}
        except Exception as error:
            self.phase='Ditahan · '+type(error).__name__;self.done=True
            (self.root/'RUN-FAILURE.json').write_text(json.dumps({'error_type':type(error).__name__,'reason':'Runtime held; sensitive transport details withheld.','at':now(),'no_retry':True},indent=2)+'\n');raise
        finally:
            cleanup=self.finalize(report)
            if not cleanup['websocket_closed'] or not cleanup['database_closed']:
                raise Held('Owned resource cleanup unconfirmed; do not retry')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--run-id',default='LATIHAN-WAHA');ap.add_argument('--run',action='store_true');a=ap.parse_args()
    key=os.environ.get('WAHA_API_KEY');base=os.environ.get('WAHA_BASE_URL','http://127.0.0.1:3001')
    if not key:raise Held('Provide WAHA_API_KEY privately through environment')
    r=Runner(a.root,base=base,key=key,run_id=a.run_id)
    if a.run:r.run()
    else:print('PREPARED_OWNED_SELFCHAT_NO_SEND')
if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps({'status':'held','error_type':type(error).__name__}))
        raise SystemExit(1)
