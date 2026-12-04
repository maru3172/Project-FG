"""Authority, transfer and party contract tests; no live game claim."""
import json,secrets,sys,threading,unittest,urllib.request,urllib.error,uuid
from pathlib import Path
from local_session_service import Sessions,make_server

class Contract(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.service=Sessions(secrets.token_urlsafe(32),lambda:self.now)
        self.a=str(uuid.uuid4());self.b=str(uuid.uuid4());self.c=str(uuid.uuid4())
        self.presence('one',0,[self.a,self.b,self.c]);self.presence('two',1,[])
    def presence(self,server,region,players):return self.service.request('/presence',{'server_id':server,'region':region,'players':[{'player_id':p,'name':'test'} for p in players]})
    def call(self,path,who=None,server='one',**kw):return self.service.request(path,dict(server_id=server,player_id=who or self.a,**kw))
    def issue(self):return self.call('/travel/issue',destination_region=1,zone=6,state={'health':271,'slot':1,'ammo':[17,4,2],'profiles':[0,1,2],'recovery_delay':4})['ticket']
    def claim(self,ticket,**kw):return self.service.claim(dict(ticket=ticket,region=1,zone=6,server_id='two',**kw))
    def party(self):
        self.call('/party/invite',target_id=self.b,capacity=2);self.call('/party/respond',who=self.b,accept=True,capacity=2)
    def test_state_and_party_survive_claim(self):
        self.party();key=self.service.view(self.a)['party_id'];data=self.claim(self.issue())
        self.assertEqual(data['state']['health'],271);self.assertEqual(data['state']['ammo'],[17,4,2]);self.assertEqual(data['state']['slot'],1);self.assertEqual(data['party_id'],key)
        self.assertEqual(data['leader_id'],self.a);self.assertEqual(len(data['roster']),2)
    def test_wrong_destination_and_replay(self):
        t=self.issue()
        with self.assertRaises(ValueError):self.service.claim(dict(ticket=t,region=2,zone=6,server_id='two'))
        with self.assertRaises(ValueError):self.service.claim(dict(ticket=t,region=1,zone=7,server_id='two'))
        with self.assertRaises(ValueError):self.service.claim(dict(ticket=t,region=1,zone=6,server_id='one'))
        self.claim(t)
        with self.assertRaises(ValueError):self.claim(t)
    def test_expiry_and_forgery(self):
        t=self.issue();self.now+=21
        with self.assertRaises(ValueError):self.claim(t)
        with self.assertRaises(ValueError):self.claim('not-issued')
    def test_source_cannot_reclaim_presence_after_transfer(self):
        self.claim(self.issue());self.presence('one',0,[self.a,self.b])
        self.assertEqual(self.service.player(self.a)['server'],'two')
        with self.assertRaises(ValueError):self.call('/party/leave')
    def test_party_accept_without_invite_and_capacity(self):
        with self.assertRaises(ValueError):self.call('/party/respond',accept=True,capacity=2)
        self.party()
        with self.assertRaises(ValueError):self.call('/party/invite',target_id=self.c,capacity=2)
        with self.assertRaises(ValueError):self.call('/party/invite',who=self.b,target_id=self.c,capacity=3)
    def test_party_decline_and_global_leave(self):
        self.call('/party/invite',target_id=self.b,capacity=2);self.call('/party/respond',who=self.b,accept=False,capacity=2)
        self.assertFalse(self.service.view(self.b)['party_id']);self.party();self.claim(self.issue())
        self.call('/party/leave',who=self.a,server='two');self.assertFalse(self.service.view(self.b)['party_id'])
    def test_destination_heartbeat_required(self):
        self.now+=6
        with self.assertRaises(ValueError):self.issue()
    def test_duplicate_ticket_replaces_old(self):
        first=self.issue();second=self.issue()
        with self.assertRaises(ValueError):self.claim(first)
        self.claim(second)
    def test_state_validation_and_fractional_health(self):
        state={'health':.5,'slot':1,'ammo':[17,4,2],'profiles':[0,1,2],'recovery_delay':4}
        t=self.call('/travel/issue',destination_region=1,zone=6,state=state)['ticket'];self.assertEqual(self.claim(t)['state']['health'],.5)
        for field,value in [('health',0),('health',-1),('slot',3),('ammo',[-1,4,2]),('profiles',[0,1])]:
            bad=dict(state);bad[field]=value
            with self.assertRaises(ValueError):self.call('/travel/issue',who=self.b,destination_region=1,zone=6,state=bad)
    def test_http_requires_server_credential(self):
        key=secrets.token_urlsafe(32);http=make_server(key,0);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            url='http://127.0.0.1:'+str(http.server_port)+'/presence';body=json.dumps({'server_id':'test','region':0,'players':[]}).encode()
            with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(urllib.request.Request(url,body,headers={'Content-Type':'application/json'}))
            self.assertEqual(err.exception.code,403)
            with urllib.request.urlopen(urllib.request.Request(url,body,headers={'Content-Type':'application/json','X-FG-Server-Key':key})) as response:self.assertEqual(response.status,200)
        finally:http.shutdown();http.server_close();thread.join()

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contract))
    report={'passed':result.wasSuccessful(),'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'kind':'Local service contract, not Unreal runtime'}
    folder=Path(__file__).resolve().parent.parent/'Saved/Codex/RegionSession';folder.mkdir(parents=True,exist_ok=True)
    (folder/'ServiceContract.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
