import json,time
from pathlib import Path
root=Path.cwd();active=root/'Saved/DedicatedServer/Active.json';end=time.monotonic()+140
while time.monotonic()<end:
    d=json.loads(active.read_text(encoding='utf-8'));folder=Path(d['run_dir'])
    if d['state']=='failed':raise RuntimeError(d.get('error'))
    if d['state']=='ready':break
    time.sleep(.5)
else:raise TimeoutError('Default readiness')
states=[json.loads((folder/('region'+str(i)+'.status.json')).read_text()) for i in range(1,4)]
passed=not d['verify_hooks'] and len(d['nodes'])==3 and all(s['dedicated'] and s['local_controllers']==0 for s in states) and not list(folder.glob('*.command.json'))
report={'passed':passed,'verify_hooks':d['verify_hooks'],'server_processes':len(d['nodes']),'ready_dedicated_regions':[s['region'] for s in states],'admin_command_files':len(list(folder.glob('*.command.json'))),'run_dir':str(folder)}
(root/'Saved/Codex/DedicatedServer/NormalLaunch.json').write_text(json.dumps(report,indent=2)+'\n')
assert passed;print(json.dumps(report))
