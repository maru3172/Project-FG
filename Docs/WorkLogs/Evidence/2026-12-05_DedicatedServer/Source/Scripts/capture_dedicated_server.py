"""Capture actual independent game-client viewports after the integration pass."""
import json,time,uuid
from pathlib import Path
root=Path(__file__).resolve().parent.parent
folder=Path(json.loads((root/'Saved/DedicatedServer/Active.json').read_text())['run_dir'])
def read(path):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
def wait(fn,timeout=20):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if result:=fn():return result
        time.sleep(.04)
    raise TimeoutError('Capture condition')
def cmd(role,kind,**args):
    identity=uuid.uuid4().hex;target=folder/(role+'.command.json');tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(id=identity,kind=kind,**args)),encoding='utf-8')
    end=time.monotonic()+2
    while True:
        try:tmp.replace(target);break
        except PermissionError:
            if time.monotonic()>end:raise
            time.sleep(.005)
    result=wait(lambda:(d if (d:=read(folder/(role+'.reply.json'))).get('id')==identity else None))
    assert result['passed'],result;return result
def owner():return next((p for p in read(folder/'client1.status.json').get('pawns',[]) if p['local']),None)
cmd('client1','screenshot',label='field');time.sleep(.3)
cmd('client1','map',region=0);time.sleep(.4);cmd('client1','screenshot',label='map');time.sleep(.3)
cmd('client1','travel',zone=0);wait(lambda:(p if (p:=owner()) and p['zone']==0 else None))
cmd('region1','prepare');cmd('client2','observe',player_id=owner()['player_id']);time.sleep(.6)
cmd('client2','screenshot',label='observer');time.sleep(.4)
paths=[folder/n for n in ['client1_field.png','client1_map.png','client2_observer.png']]
wait(lambda:all(p.exists() and p.stat().st_size>10000 for p in paths))
out={'passed':True,'images':[str(p.relative_to(root)) for p in paths],'manual_review':'Pending image inspection; capture success alone is not visual acceptance.'}
(root/'Saved/Codex/DedicatedServer/Visual.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out))
