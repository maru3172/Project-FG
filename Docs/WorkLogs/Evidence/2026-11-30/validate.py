"""Validate this work's saved evidence and links; never drives Unreal or tests gameplay."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[3]
checks = []


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    checks.append(message)


manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8-sig'))
for item in manifest['files']:
    path = ROOT / item['archive']
    raw = path.read_bytes()
    check(len(raw) == item['bytes'] and hashlib.sha256(raw).hexdigest() == item['sha256'],
          'Archive bytes/hash: ' + item['archive'])
for item in manifest['implementation_files'] + manifest['generated_files']:
    raw = (PROJECT / item['path']).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == item['sha256'], 'Source/generated hash: ' + item['path'])
for path in sorted(ROOT.glob('*.json')):
    if path.name != 'validation.json':
        json.loads(path.read_text(encoding='utf-8-sig'))
        checks.append('JSON parsed: ' + path.name)
for name, count in [('OverheadHealthVerification_NormalFPS.json', 20),
                    ('RifleReloadSequence.json', 14), ('PistolSprintTransition.json', 4),
                    ('AimReloadVerification.json', 8)]:
    data = json.loads((ROOT / name).read_text(encoding='utf-8-sig'))
    check(data.get('passed') is True and len(data['checks']) == count
          and not data.get('error') and not data.get('cleanup_error'), 'Runtime report: ' + name)
for name in ['SprintCadenceFinal.json', 'PistolSprintFinal.json']:
    data = json.loads((ROOT / name).read_text(encoding='utf-8-sig'))
    check(data.get('passed') is True and len(data['samples']) >= 50
          and not data.get('error') and not data.get('cleanup_error'), 'Motion report: ' + name)
scripts = ['measure_arms_motion.py', 'setup_rifle_reload.py', 'verify_rifle_reload.py',
           'review_rifle_reload.py', 'verify_pistol_sprint_transition.py',
           'verify_overhead_health.py', 'verify_aim_reload.py']
for name in scripts:
    path = PROJECT / 'Scripts' / name
    compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec')
    checks.append('Python syntax: ' + name)
logs = [PROJECT / 'Docs/WorkLogs/README.md'] + sorted((PROJECT / 'Docs/WorkLogs').glob('2026-11-30_*.md'))
for path in logs:
    for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
        if re.match(r'\w+://', target) or target.startswith('#'):
            continue
        resolved = (path.parent / target.split('#')[0]).resolve()
        check(resolved.exists(), 'Markdown link: ' + path.name + ' -> ' + target)
changed_content = subprocess.check_output(['git', 'diff', '--name-only', '--', 'Content'], cwd=PROJECT, text=True).splitlines()
check(changed_content == ['Content/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_Rifle.uasset'],
      'Only intended tracked Rifle BP content changed; fixture map clean')
check(subprocess.run(['git', 'diff', '--quiet', '--', 'Config/DefaultEngine.ini'], cwd=PROJECT).returncode == 0,
      'Tracked engine config matches HEAD; generated token excluded')
check(not (PROJECT / 'Content/Variant_Shooter/GunFeel/Meshes/SM_Rifle_ChargingHandle.uasset').exists(),
      'Unused first charging-handle prototype removed')
result = {'passed': True, 'scope': 'Offline document/evidence/source integrity, not a new game test',
          'checks': checks, 'count': len(checks)}
(ROOT / 'validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'passed': True, 'checks': len(checks)}, ensure_ascii=False))
