"""Cross-process real client inputs; no listen world or editor Python RPC shortcut."""
import json,math,sys,time,traceback,uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
active=json.loads((root/'Saved/DedicatedServer/Active.json').read_text(encoding='utf-8'))
folder=Path(active['run_dir']);out=root/'Saved/Codex/DedicatedServer'/sys.argv[1]
out.parent.mkdir(parents=True,exist_ok=True)
report={'passed':None,'checks':[],'cases':[],'run_dir':str(folder),'fixture':'Three separate Unreal -server processes plus two independent -game clients; rendering mode is recorded in run metadata. NoSound; native timers for client RPC inputs. Development hooks explicitly enabled. Private owner inventory is not required on observers.'}
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def read(path):
    for attempt in range(6):
        try:return json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):
            if attempt==5:return {}
            time.sleep(.005)
def status(role):
    s=read(folder/(role+'.status.json'))
    return s if s.get('passed') and time.time()-s.get('at',0)<3 else {}
def owner(role='client1'):return next((p for p in status(role).get('pawns',[]) if p['local']),None)
def peer(role,pid):return next((p for p in status(role).get('pawns',[]) if p['player_id']==pid),None)
def wait(fn,timeout=16):
    limit=time.monotonic()+timeout
    while time.monotonic()<limit:
        try:value=fn()
        except TypeError as error:
            if str(error)!="'NoneType' object is not subscriptable":raise
            report['snapshot_read_retries']=report.get('snapshot_read_retries',0)+1
            value=None
        if value:return value
        time.sleep(.035)
    raise TimeoutError('Condition timeout')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def cmd(role,kind,**args):
    identity=uuid.uuid4().hex;path=folder/(role+'.command.json');tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(id=identity,kind=kind,**args)),encoding='utf-8')
    limit=time.monotonic()+2
    while True:
        try:tmp.replace(path);break
        except PermissionError:
            if time.monotonic()>=limit:raise
            time.sleep(.005)
    reply=wait(lambda:(r if (r:=read(folder/(role+'.reply.json'))).get('id')==identity else None))
    assert reply['passed'],reply.get('error');return reply.get('result',{})
def press(name):cmd('client1','input',name=name)
def views():return [peer(role,pid) for role in ['region1','client1','client2']]
def all_views(fn):
    pp=views();return all(pp) and all(fn(p) for p in pp)
save()
try:
    wait(lambda:all(status('region'+str(i)).get('dedicated') for i in range(1,4)),180)
    wait(lambda:owner() and owner('client2') and len(status('region1').get('pawns',[]))==2,150)
    nodes={r:status(r) for r in ['region1','region2','region3','client1','client2']}
    check(len({s['pid'] for s in nodes.values()})==5,'All three dedicated servers and both clients have independent process IDs')
    for i in range(1,4):
        s=nodes['region'+str(i)];check(s['dedicated'] and s['server'] and s['local_controllers']==0 and s['region']==i-1,'Region'+str(i)+' is a real dedicated server with zero local player controllers')
    check(all(not nodes[r]['server'] and not nodes[r]['dedicated'] and nodes[r]['local_controllers']==1 for r in ['client1','client2']),'Both game clients are remote autonomous clients, not listen hosts')
    pid=owner()['player_id'];other_pid=owner('client2')['player_id']
    cmd('region1','prepare');wait(lambda:all_views(lambda p:p['motion']['bInitialized']) and owner()['inventory']==3 and peer('region1',pid)['inventory']==3)
    for slot in range(3):
        cmd('client1','move',value=[0,0]);press('DoStopSprinting');press('DoStopAiming');press('DoStopFiring')
        cmd('region1','prepare');cmd('client1','look',pitch=0,yaw=0)
        press(['SelectFirstWeapon','SelectSecondWeapon','SelectThirdWeapon'][slot]);wait(lambda:all_views(lambda p:p['motion']['WeaponProfile']==slot and not p['motion']['bSwitching']))
        check(all_views(lambda p:p['motion']['bInitialized'] and p['presentation_visible']),'Weapon '+str(slot)+' initializes its real network presentation in every process')
        press('DoStartAiming');wait(lambda:all_views(lambda p:p['motion']['bAiming'] and abs(p['speed_limit']-384)<2))
        check(True,'ADS state and 384 cm/s limit agree across the actual processes')
        press('DoStopAiming');wait(lambda:all_views(lambda p:not p['motion']['bAiming']))
        shot=owner()['motion']['LastShotTime'];ammo=owner()['clip']
        press('DoStartFiring');time.sleep(.35);press('DoStopFiring')
        def shot_converged():
            pp=views()
            return all(pp) and all(p['motion']['LastShotTime']>shot for p in pp) and max(p['motion']['LastShotTime'] for p in pp)-min(p['motion']['LastShotTime'] for p in pp)<.001 and pp[0]['clip']==pp[1]['clip']<ammo
        wait(shot_converged)
        check(True,'Accepted shot timing reaches both clients; private ammunition converges between authority and owner')
        cmd('client1','move',value=[0,1]);press('DoStartSprinting');wait(lambda:all_views(lambda p:p['sprinting'] and p['speed']>850 and p['speed_limit']==900))
        gait=owner()['motion']['GaitStartTime'];check(True,'All processes observe actual 900 cm/s sprint setting and movement')
        press('DoJumpStart');wait(lambda:all_views(lambda p:p['falling'] and p['motion']['bAirborne'] and p['sprinting'] and p['speed']>850))
        report['cases'].append({'slot':slot,'sprint_jump':views()});save();check(True,'Real native jump preserves moving sprint and airborne flags across the separate server and clients')
        press('DoJumpEnd');wait(lambda:all_views(lambda p:not p['falling'] and not p['motion']['bAirborne']))
        press(['SelectSecondWeapon','SelectThirdWeapon','SelectFirstWeapon'][slot])
        def switching_views():
            pp=views()
            return pp if all(pp) and all(p['motion']['bSwitching'] for p in pp) and len({p['motion']['bDrawing'] for p in pp})==1 else None
        pp=wait(switching_views)
        check(max(p['motion']['SwitchStartTime'] for p in pp)-min(p['motion']['SwitchStartTime'] for p in pp)<.001,'Running switch uses the same phase timestamp in every process')
        wait(lambda:all_views(lambda p:p['motion']['WeaponProfile']==(slot+1)%3 and not p['motion']['bSwitching']))
        check(all_views(lambda p:p['sprinting'] and abs(p['motion']['GaitStartTime']-gait)<.001),'Jump, landing and running weapon change retain the existing sprint gait')
    cmd('client1','move',value=[0,0]);press('DoStopSprinting');cmd('region1','prepare')
    press('SelectFirstWeapon');wait(lambda:owner()['slot']==0 and not owner()['motion']['bSwitching'])
    target=cmd('region1','shot_fixture',player_id=pid);cmd('client1','aim_at',point=target['point'])
    press('DoStartFiring');time.sleep(.55);press('DoStopFiring')
    wait(lambda:any(a['path']==target['target'] and a['hp']<2000 for a in status('region1').get('npcs',[])))
    check(True,'Actual remote projectiles damage a phase-local authoritative field NPC')
    # Same-region request uses the same public controller path as a map spawn selection.
    cmd('client1','travel',zone=1);wait(lambda:owner() and owner()['zone']==1)
    check(status('client1')['region']==0 and len(status('region1')['pawns'])==2,'Same-region spawn travel works on the dedicated server without moving the other client')
    press('SelectSecondWeapon');wait(lambda:owner()['slot']==1 and not owner()['motion']['bSwitching'])
    cmd('region1','damage',player_id=pid,amount=137);wait(lambda:owner()['hp']<400)
    before=owner();other=owner('client2');report['before_travel']=before;save()
    for region,zone in [(1,6),(2,11),(0,3)]:
        cmd('client1','travel',zone=zone)
        arrival=wait(lambda:(p if status('client1').get('region')==region and (p:=owner()) and p['zone']==zone and p['inventory']==3 else None),50)
        check(arrival['session_id']==before['session_id'] and arrival['ammo']==before['ammo'] and arrival['slot']==before['slot'],'Region'+str(region+1)+' preserves server session identity, all three magazines and selected weapon')
        if region==1:check(abs(arrival['hp']-before['hp'])<.01,'First destination restores actual damaged health rather than resetting it')
        report['cases'].append({'region':region,'zone':zone,'arrival':arrival});save()
        check(status('client2')['region']==0 and owner('client2')['player_id']==other_pid,'Second client remains on its original dedicated region while the first travels')
    check(owner()['zone']==3,'Client returns to the requested non-default plain spawn')
    report['passed']=True
except Exception:report.update(passed=False,error=traceback.format_exc())
finally:
    try:
        if owner():cmd('client1','move',value=[0,0]);press('DoStopFiring');press('DoStopAiming');press('DoStopSprinting');press('DoJumpEnd')
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    save();print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'cases':len(report['cases']),'error':report.get('error'),'cleanup_error':report.get('cleanup_error')}))
