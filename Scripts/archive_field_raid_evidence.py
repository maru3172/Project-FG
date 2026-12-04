"""Preserve this task's actual reports, failures, source and asset fingerprints.

No engine execution, gameplay test or performance measurement occurs here.
Local engine credentials/configuration and full editor logs are excluded.
"""
import ast
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

root=Path(__file__).resolve().parent.parent;saved=root/'Saved/Codex'
dest=root/'Docs/WorkLogs/Evidence/2026-12-02_FieldRaid';dest.mkdir(parents=True,exist_ok=True)
required=['FieldRaidSetup','RaidGeography','RaidCliffBoundaryRefresh','ZoneBossSetup','FieldRaidWorldVerification',
          'HealthRecovery','RaidWeaponRegressions','RecoilAfter','RaidRifleReload','AimReloadVerification',
          'RaidRifleReady','RaidRifleStress','GravitySprintJump','RaidLauncherLoading','MagazineTilt',
          'FieldRaidRuntime_R1','FieldRaidRuntime_R2','FieldRaidRuntime_R3','RaidWalk_R1','RaidWalk_R2','RaidWalk_R3',
          'FieldRaidLocalGroup','FieldRaidLifecycle','RegionalTraversalRelief','MinimapCapture','RaidDecalIsolation','RegionalMapViewVerification','FieldRaidWaveHitControl']
historical=['FieldRaidBaseline','RecoilBefore','FieldRaidWorldInitialVerification','RaidCliffBoundaryRefreshInitialCached',
            'HealthRecoveryFirstCleanupFailure','FieldRaidRuntimeFirstHelperFailure','FieldRaidLocalGroupFirstHelperFailure',
            'MinimapCaptureFirstPlacementFailure','RaidDecalFirstHelperFailure','RaidDecalSecondHelperFailure','RaidDecalBeforeFix','EvidenceArchiveFirstFailure']
figures=['Minimap_Patrol_Grounded','Minimap_ZoneBoss','Minimap_LocalGroup','RaidDecalBeforeFix_Original','RaidDecalBeforeFix_Isolated',
         'RaidDecalIsolation_Original','RaidDecalIsolation_Isolated']
figures += [f'Raid_R{r}_{s}' for r in [1,2,3] for s in ['Telegraph_0','Disabled']]
figures += ['Raid_R2_Telegraph_1']+[f'RegionalMapLarge_{r}' for r in [1,2,3]]
files=[];reports=[]


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy(src,relative,kind):
    target=dest/relative;target.parent.mkdir(parents=True,exist_ok=True)
    if src.suffix in ('.log','.json'):
        text=src.read_text(encoding='utf-8-sig',errors='replace')
        text=re.sub(r'(?i)C:[\\/]Users[\\/][^\\/\s\"]+',r'C:/Users/<user>',text)
        target.write_text(text,encoding='utf-8',newline='\n')
    else:shutil.copy2(src,target)
    files.append({'path':target.relative_to(dest).as_posix(),'source':src.relative_to(root).as_posix(),'kind':kind,'sha256':digest(target),'bytes':target.stat().st_size})


for name in required:
    path=saved/(name+'.json');data=json.loads(path.read_text(encoding='utf-8-sig'))
    assert data.get('passed') is True,(name,data.get('error'))
    assert not data.get('cleanup_error'),(name,data['cleanup_error'])
    reports.append({'report':name+'.json','passed':True,'assertions':len(data.get('checks',[]))})
    copy(path,Path('Reports')/path.name,'completed_report')
for name in historical:
    path=saved/(name+'.json')
    if path.exists():copy(path,Path('History')/path.name,'historical_not_current_acceptance')
seen=set();old_layout=False
for path in sorted((saved/'FieldRaidSetupHistory').glob('*.json')):
    data=json.loads(path.read_text(encoding='utf-8-sig'));error=data.get('error')
    rejected=data.get('passed') and len(data.get('regions',[]))==3 and all(r.get('site',{}).get('zone',99)<12 for r in data['regions'])
    if (error and error not in seen) or (rejected and not old_layout):
        copy(path,Path('History/Setup')/path.name,'failed_or_superseded_placement')
        if error:seen.add(error)
        if rejected:old_layout=True
copy(saved/'FieldRaidEnvironment.json',Path('Reports/Environment.json'),'measurement_environment')
for name in figures:
    path=saved/(name+'.png');assert path.exists(),path
    copy(path,Path('Images')/path.name,'visual_evidence')
for name in ['FieldRaidBuild.log','FieldRaidBuildFirstFailure.log','FieldRaidBuildSecondSuccess.log','FieldRaidBuildDecalSuccess.log','FieldRaidBuildBeforeDecalIsolation.log']:
    path=saved/name
    if path.exists():copy(path,Path('Builds')/name,'sanitized_build_log')

def git(*args):return subprocess.check_output(['git','-c','core.quotepath=false',*args],cwd=root,text=True,encoding='utf-8').strip()
paths=git('ls-files','-m','-o','--exclude-standard','--','Source','Scripts','Config/FieldRaidZones.json').splitlines()
for name in sorted(set(paths)):
    path=root/name
    if path.is_file():copy(path,Path('Source')/name,'current_working_source')
asset_paths=git('ls-files','-m','-o','--exclude-standard','--','Content').splitlines()
assets=[{'path':name,'sha256':digest(root/name),'bytes':(root/name).stat().st_size} for name in sorted(set(asset_paths)) if (root/name).is_file()]
dll=root/'Binaries/Win64/UnrealEditor-ProjectFG.dll'
manifest={'timestamp_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'base_commit':git('rev-parse','HEAD'),
          'status':'uncommitted working tree; no push in this task','files':files,'asset_fingerprints':assets,
          'built_module':{'path':dll.relative_to(root).as_posix(),'sha256':digest(dll)} if dll.exists() else None,
          'exclusions':['Config/DefaultEngine.ini: pre-existing local credential change','Full editor logs: may include account/environment information'],
          'limitations':['Earlier weapon regressions precede final decal isolation and raid-zone spawn-safety filtering.',
                         'Local three-player cooperation is not remote-client networking.',
                         'Controlled pattern tests are not natural difficulty/fun validation.',
                         'JSON assertion totals are not independent runs or overall quality scores.',
                         'Assets are fingerprinted in the workspace, not duplicated into evidence.']}
(dest/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
validation={'passed':None,'completed_reports':reports,'source_files_parsed':0,'bad_links':[],'hashes_verified':0}
# The work log links this output too. Create its pending form before resolving
# links; publishing passed=true happens only after every check below finishes.
(dest/'validation.json').write_text(json.dumps(validation,indent=2)+'\n',encoding='utf-8')
for item in files:
    assert digest(dest/item['path'])==item['sha256'];validation['hashes_verified']+=1
    if item['path'].endswith('.py'):ast.parse((dest/item['path']).read_text(encoding='utf-8-sig'));validation['source_files_parsed']+=1
logs=[root/'Docs/WorkLogs'/name for name in ['2026-12-02_지역별_필드레이드.md','2026-12-02_탄창교체_우측기울임.md','2026-12-02_사격반동_감각보완.md','2026-12-03_우측상단_미니맵.md']]
for path in logs:
    for link in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
        if '://' in link:continue
        target=link.strip('<>').split('#')[0]
        if target and not (path.parent/target).exists():validation['bad_links'].append({'file':path.name,'target':target})
validation['passed']=not validation['bad_links']
(dest/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert validation['passed'],validation['bad_links']
print(json.dumps({'passed':True,'reports':len(required),'files':len(files),'asset_fingerprints':len(assets),'source_parsed':validation['source_files_parsed']}))
