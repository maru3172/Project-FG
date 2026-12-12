"""Repeat affected dedicated checks after the runtime font/MCP fixes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

root = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
report = {'passed': False, 'started_utc': datetime.now(timezone.utc).isoformat(), 'stages': []}

def run(arguments, name, timeout=240):
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8'] + arguments,
                            cwd=root, capture_output=True, text=True,
                            encoding='utf-8', timeout=timeout)
    (evidence / (name + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    assert result.returncode == 0, name + ' process failed'
    return result.stdout

try:
    launch = json.loads(run(['Scripts/dedicated_server.py', 'start', '--clients', '2',
                             '--verify-hooks', '--render-clients'], 'FinalClusterStart', 30))
    report['launch'] = launch
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        active = json.loads((root / 'Saved/DedicatedServer/Active.json').read_text(encoding='utf-8-sig'))
        if active.get('manager_pid') == launch['manager_pid']:
            assert active.get('state') != 'failed', active.get('error')
            if active.get('state') == 'ready':
                report['active'] = active
                break
        time.sleep(.2)
    else:
        raise TimeoutError('Final cluster readiness')
    run(['Scripts/verify_dedicated_server.py', 'Network02.json'], 'Network02Runner')
    network = json.loads((root / 'Saved/Codex/DedicatedServer/Network02.json').read_text())
    assert network['passed'] and not network.get('cleanup_error'), network.get('error')
    report['stages'].append({'name': 'Network02', 'checks': len(network['checks']), 'passed': True})
    retry = evidence / 'verify_late_join_retry.py'
    late_code = ("from pathlib import Path; p=Path(" + repr(str(retry)) + "); "
                 "s=p.read_text(encoding='utf-8'); "
                 "assert s.count(\"'LateJoinRetry.json'\")==1; "
                 "s=s.replace(\"'LateJoinRetry.json'\",\"'LateJoinFinal.json'\"); "
                 "exec(compile(s,str(p),'exec'),{'__file__':str(p)})")
    run(['-c', late_code], 'LateJoinFinalRunner')
    late = json.loads((root / 'Saved/Codex/DedicatedServer/LateJoinFinal.json').read_text())
    assert late['passed'] and not late.get('cleanup_error'), late.get('error')
    report['stages'].append({'name': 'LateJoinFinal', 'checks': len(late['checks']), 'passed': True})
    run(['Scripts/capture_dedicated_server.py'], 'FinalCaptureRunner')
    report['passed'] = True
except Exception:
    report['error'] = traceback.format_exc()
finally:
    try:
        run(['Scripts/dedicated_server.py', 'stop'], 'FinalClusterStop', 30)
        if report.get('launch'):
            closed = Path(report['launch']['run_dir']) / 'EnvironmentClosed.json'
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline and not closed.exists():
                time.sleep(.2)
            assert closed.exists(), 'Final cluster cleanup report missing'
            report['cleanup'] = json.loads(closed.read_text())
            assert report['cleanup']['passed']
    except Exception:
        report.update(passed=False, cleanup_error=traceback.format_exc())
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    (evidence / 'FinalNetworkPipeline.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
