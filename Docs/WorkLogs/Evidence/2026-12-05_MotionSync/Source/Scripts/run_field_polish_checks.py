"""Serialize editor mutations/checks; preserve fresh pass/fail/cleanup evidence."""
import json,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parent.parent;folder=root/'Saved/Codex';remote=root/'Docs/WorkLogs/Evidence/2026-11-27/editor_command.py'

def wait_report(name,started=0,timeout=900):
    path=folder/name;limit=time.monotonic()+timeout
    while time.monotonic()<limit:
        if path.exists() and path.stat().st_mtime_ns>=started:
            try:
                d=json.loads(path.read_text(encoding='utf-8'))
                if d.get('passed') is not None:return d
            except json.JSONDecodeError:pass
        time.sleep(.5)
    raise TimeoutError(name)

jobs=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
output=folder/sys.argv[2];report={'passed':None,'jobs':[]};output.write_text(json.dumps(report),encoding='utf-8')
try:
    for job in jobs:
        if 'pause' in job:time.sleep(min(5,job['pause']));continue
        if 'wait' in job:
            result=wait_report(job['wait']);assert result.get('passed') and not result.get('cleanup_error'),{'report':job['wait'],'passed':result.get('passed'),'error':result.get('error')}
            continue
        options=job.get('options',{});start=time.time_ns()
        if 'mcp' in job:
            command=[sys.executable,'-X','utf8',str(remote.with_name('mcp_command.py')),'call_tool',json.dumps(job['mcp'])]
        else:
            code=job.get('code') or f"exec(open({str(root/'Scripts'/job['script'])!r},encoding='utf-8-sig').read(),{options!r})"
            command=[sys.executable,'-X','utf8',str(remote),code]
        r=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',timeout=600)
        entry={'job':job.get('script',job.get('label','command')),'launch_returncode':r.returncode}
        assert r.returncode==0,r.stdout+r.stderr
        if 'report' in job:
            d=wait_report(job['report'],start);entry.update(report=job['report'],passed=d.get('passed'),error=d.get('error'),cleanup_error=d.get('cleanup_error'))
        else:entry['passed']=True
        report['jobs'].append(entry);output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(entry),flush=True)
        assert entry['passed'] and not entry.get('cleanup_error'),entry
    report['passed']=True
except Exception as error:
    report.update(passed=False,error=str(error));print(report['error'],flush=True)
output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
