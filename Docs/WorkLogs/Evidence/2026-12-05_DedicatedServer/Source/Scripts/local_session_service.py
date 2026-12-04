"""Ephemeral loopback authority for trusted local Unreal region servers.

No accounts or disk persistence. The launcher supplies an in-memory server key.
Request bodies, names, keys and handoff tickets are never logged.
"""
import json,os,secrets,threading,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

class Sessions:
    def __init__(self,key,clock=time.monotonic):
        self.key=key;self.clock=clock;self.lock=threading.RLock()
        self.players={};self.parties={};self.invites={};self.tickets={};self.servers={}
    def player(self,pid):
        if pid not in self.players:raise ValueError('unknown_player')
        return self.players[pid]
    def actor(self,body):
        p=self.player(body['player_id'])
        if p.get('server')!=body['server_id']:raise ValueError('wrong_owner')
        return p
    def view(self,pid):
        p=self.player(pid);party=self.parties.get(p.get('party'),{})
        invitation=self.invites.get(pid)
        if invitation and invitation['expires']<self.clock():self.invites.pop(pid);invitation=None
        return dict(player_id=pid,party_id=p.get('party',''),leader_id=party.get('leader',''),
            roster=[dict(player_id=i,name=self.players[i]['name'],region=self.players[i]['region']) for i in party.get('members',[])],
            inviter_name=self.players[invitation['from']]['name'] if invitation else '')
    def request(self,path,b):
        with self.lock:
            now=self.clock()
            self.tickets={k:v for k,v in self.tickets.items() if v['expires']>=now}
            if path=='/presence':
                server=b['server_id'];region=int(b['region']);self.servers[server]={'region':region,'seen':now}
                active=set()
                for entry in b['players']:
                    pid=str(uuid.UUID(entry['player_id']));active.add(pid)
                    p=self.players.setdefault(pid,{'name':entry['name'][:40],'region':region,'server':server,'party':''})
                    if p.get('server')==server:p.update(region=region,name=entry['name'][:40],seen=now)
                for pid,p in self.players.items():
                    if p.get('server')==server and pid not in active:p['seen']=0
                return {'players':[self.view(i) for i in active if self.players[i].get('server')==server]}
            p=self.actor(b);pid=b['player_id']
            if path=='/party/invite':
                target=b['target_id'];q=self.player(target);party=self.parties.get(p.get('party'))
                if target==pid or q.get('party') or (party and party['leader']!=pid):raise ValueError('invite_unavailable')
                if now-q.get('seen',0)>5:raise ValueError('player_unavailable')
                cap=max(1,min(20,int(b['capacity'])))
                if (len(party['members']) if party else 1)>=cap:raise ValueError('party_full')
                self.invites[target]={'from':pid,'expires':now+30,'capacity':cap};return {}
            if path=='/party/respond':
                inv=self.invites.pop(pid,None)
                if not inv or inv['expires']<now:raise ValueError('invite_expired')
                if not b['accept']:return {}
                sender=self.player(inv['from']);party=self.parties.get(sender.get('party'))
                cap=min(inv['capacity'],max(1,min(20,int(b['capacity']))))
                if p.get('party') or (party and party['leader']!=inv['from']):raise ValueError('invite_unavailable')
                if (len(party['members']) if party else 1)>=cap:raise ValueError('party_full')
                if not party:
                    key=str(uuid.uuid4());party={'leader':inv['from'],'members':[inv['from']]};self.parties[key]=party;sender['party']=key
                p['party']=sender['party'];party['members'].append(pid);return {}
            if path=='/party/leave':
                key=p.get('party');party=self.parties.get(key)
                if not party:return {}
                party['members'].remove(pid);p['party']=''
                if len(party['members'])<2:
                    for i in party['members']:self.players[i]['party']=''
                    del self.parties[key]
                elif party['leader']==pid:party['leader']=party['members'][0]
                return {}
            if path=='/travel/issue':
                region=int(b['destination_region'])
                if not any(s['region']==region and now-s['seen']<5 for s in self.servers.values()):raise ValueError('destination_unavailable')
                state=b['state']
                if not (0<float(state['health'])<=100000) or not 0<=int(state['slot'])<3 or len(state['ammo'])!=3 or len(state['profiles'])!=3:raise ValueError('invalid_state')
                if any(not isinstance(v,int) or v<0 or v>1000 for v in state['ammo']):raise ValueError('invalid_state')
                self.tickets={k:v for k,v in self.tickets.items() if v['player_id']!=pid}
                ticket=secrets.token_urlsafe(32);self.tickets[ticket]={'player_id':pid,'state':state,'region':region,'zone':int(b['zone']),'expires':now+20}
                return {'ticket':ticket}
            raise ValueError('unknown_operation')
    def claim(self,b):
        with self.lock:
            t=self.tickets.get(b['ticket'])
            if not t or t['expires']<self.clock() or t['region']!=int(b['region']) or t['zone']!=int(b['zone']):raise ValueError('invalid_handoff')
            endpoint=self.servers.get(b['server_id'])
            if not endpoint or endpoint['region']!=t['region'] or self.clock()-endpoint['seen']>5:raise ValueError('wrong_destination_server')
            self.tickets.pop(b['ticket']);p=self.player(t['player_id']);p.update(server=b['server_id'],region=t['region'],seen=self.clock())
            return dict(state=t['state'],**self.view(t['player_id']))

def make_server(key,port=17890):
    state=Sessions(key)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            code=200
            try:
                if not secrets.compare_digest(self.headers.get('X-FG-Server-Key',''),key):raise PermissionError()
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<65536:raise ValueError('invalid_request')
                body=json.loads(self.rfile.read(length));result=state.claim(body) if self.path=='/travel/claim' else state.request(self.path,body)
            except PermissionError:code=403;result={'error':'unauthorized'}
            except (ValueError,KeyError,TypeError,OverflowError):code=400;result={'error':'request_rejected'}
            data=json.dumps(result,separators=(',',':')).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.session_state=state;return server

if __name__=='__main__':
    key=os.environ.get('FG_LOCAL_SESSION_KEY','')
    if not key:raise SystemExit('Local server credential is required in process environment')
    make_server(key,int(os.environ.get('FG_LOCAL_SESSION_PORT','17890'))).serve_forever()
