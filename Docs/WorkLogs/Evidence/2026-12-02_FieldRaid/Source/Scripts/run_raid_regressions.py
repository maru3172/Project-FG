"""External engine Python: serialize stateful PIE checks, preserve old reports."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
root=Path(__file__).resolve().parent.parent
reports=root/'Saved/Codex';history=reports/'RaidRegressionHistory';history.mkdir(exist_ok=True)
remote=root/'Docs/WorkLogs/Evidence/2026-11-27/editor_command.py'
tests=[
    ('verify_recoil_response.py','RecoilAfter.json',{}),
    ('verify_rifle_reload.py','RaidRifleReload.json',{}),
    ('verify_aim_reload.py','AimReloadVerification.json',{}),
    ('verify_rifle_ready_pose.py','RaidRifleReady.json',{'repeats':3}),
    ('verify_rifle_ready_pose.py','RaidRifleStress.json',{'repeats':3,'stow_duration':.1}),
    ('verify_sprint_jump.py','GravitySprintJump.json',{'repeats':3}),
    ('verify_launcher_loading.py','RaidLauncherLoading.json',{})]
result={'passed':None,'tests':[]};output=reports/'RaidWeaponRegressions.json'
output.write_text(json.dumps(result),encoding='utf-8')
limit=time.monotonic()+45
while time.monotonic()<limit:
    health=json.loads((reports/'HealthRecovery.json').read_text(encoding='utf-8'))
    if health.get('passed') is not None:break
    time.sleep(.5)
assert health.get('passed') is True,'Complete recovery check and its cleanup before weapon checks'
for script,name,options in tests:
    path=reports/name
    if path.exists():shutil.copy2(path,history/(str(time.time_ns())+'_'+name))
    started=time.time_ns();options['output_name']=name
    code=f"exec(open({str(root/'Scripts'/script)!r},encoding='utf-8').read(),{options!r})"
    launch=subprocess.run([sys.executable,'-X','utf8',str(remote),code],capture_output=True,text=True,encoding='utf-8',timeout=45)
    entry={'script':script,'report':name,'launch_returncode':launch.returncode}
    if launch.returncode:entry.update(passed=False,launch_error=launch.stdout+launch.stderr)
    else:
        limit=time.monotonic()+180
        while time.monotonic()<limit:
            if path.exists() and path.stat().st_mtime_ns>=started:
                try:
                    data=json.loads(path.read_text(encoding='utf-8'))
                    if data.get('passed') is not None:
                        entry.update(passed=data['passed'],error=data.get('error'),cleanup_error=data.get('cleanup_error'));break
                except json.JSONDecodeError:pass
            time.sleep(.5)
        else:entry.update(passed=False,error='Timed out waiting for fresh completed report')
    result['tests'].append(entry);output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(entry),flush=True)
    if entry.get('cleanup_error'):break
result['passed']=len(result['tests'])==len(tests) and all(t['passed'] for t in result['tests'])
output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
