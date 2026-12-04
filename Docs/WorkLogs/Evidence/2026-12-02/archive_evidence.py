"""Refresh the local evidence manifest and verify final reports/document links."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

folder=Path(__file__).resolve().parent
root=folder.parents[3]
snapshot=[root/p for p in [
    'Source/ProjectFG/Variant_Shooter/ShooterCharacter.cpp',
    'Source/ProjectFG/Variant_Shooter/ShooterCharacter.h',
    'Source/ProjectFG/Variant_Shooter/Weapons/ShooterWeapon.cpp',
    'Scripts/setup_reload_parts.py','Scripts/setup_launcher_loading_port.py',
    'Scripts/verify_launcher_loading.py','Scripts/verify_sprint_jump.py','Scripts/verify_rifle_ready_pose.py',
    'Content/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_GrenadeLauncher.uasset',
    'Content/Variant_Shooter/GunFeel/Meshes/SM_Launcher_LoadingBody.uasset',
    'Content/Variant_Shooter/GunFeel/Meshes/SM_Launcher_LoadingChamber.uasset',
    'Content/Variant_Shooter/GunFeel/Materials/M_LoadingPortRim.uasset']]


def item(p):
    data=p.read_bytes()
    return {'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}


manifest={'recorded_at':datetime.now(timezone(timedelta(hours=9),'Asia/Seoul')).isoformat(),
          'base_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
          'status':'Uncommitted implementation; no new push performed',
          'runtime':'UE5.8.2 Windows Development Editor PIE; no multiplayer/package/audio validation',
          'preexisting_local_change_preserved':'Config/DefaultEngine.ini excluded; no setting values archived',
          'source_and_asset_snapshot':[item(p) for p in snapshot], 'evidence':[],
          'build_log_copy_note':'Copies replace user-home path with <user>; raw originals remain under ignored Saved/Codex.'}
for p in sorted(folder.iterdir()):
    if p.is_file() and p.name!='manifest.json':
        entry=item(p)
        raw=root/'Saved/Codex'/p.name
        if raw.exists():
            entry['original']=raw.relative_to(root).as_posix()
            entry['same_as_original']=raw.read_bytes()==p.read_bytes()
        manifest['evidence'].append(entry)
(folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

required=['RifleReadyAfter.json','RifleReadyStressAfter.json','RifleReloadFinal.json','LauncherLoadingFinal.json',
          'PistolSprintTransitionFinal.json','SprintJumpFinal.json','FinalRegressionSummary.json']
for name in required:
    d=json.loads((folder/name).read_text(encoding='utf-8'))
    assert d['passed'] is True and not d.get('error') and not d.get('cleanup_error'),name
logs=list((root/'Docs/WorkLogs').glob('2026-12-02_*.md'))
for p in logs:
    for target in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
        if not target.startswith(('http:','https:','#')):
            assert (p.parent/target).exists(),(p.name,target)
for p in folder.iterdir():
    if p.suffix in ['.json','.log','.py']:
        text=p.read_text(encoding='utf-8')
        assert not re.search(r'(?:SecurityToken|LoginId|EpicAccountId)\s*[:=]\s*[A-Za-z0-9]{8}',text,re.I),p.name
print(json.dumps({'final_reports_verified':len(required),'new_log_links_verified':len(logs),
                  'evidence_files':len(manifest['evidence']),'snapshot_files':len(snapshot)}))
