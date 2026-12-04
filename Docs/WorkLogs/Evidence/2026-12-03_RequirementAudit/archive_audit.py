import ast,hashlib,json,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path('C:/ProjectFG/ProjectFG');FOLDER=ROOT/'Saved/Codex/RequirementAudit'
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_RequirementAudit'
assert not DEST.exists(),'Historical evidence must not be overwritten'
DEST.mkdir(parents=True);files=[]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy(p,relative):
    target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
    files.append({'source':p.relative_to(ROOT).as_posix(),'archive':relative,'sha256':sha(target),'bytes':target.stat().st_size})
for p in sorted(FOLDER.glob('*.json')):copy(p,'Reports/'+p.name)
scripts=['verify_current_gunfeel','verify_gunfeel','diagnose_dead_public_event','verify_launcher_loading','verify_recoil_response','verify_sprint_switch','verify_sprint_jump','verify_continuous_damage','verify_overhead_health','setup_trail_fixtures','run_field_polish_checks','world_layout']
for name in scripts:copy(ROOT/'Scripts'/(name+'.py'),'Source/Scripts/'+name+'.py')
copy(Path(__file__),'archive_audit.py')
paths=['Source/ProjectFG/World/FGPublicEventSite.cpp','Source/ProjectFG/World/FGPublicEventSite.h','Source/ProjectFG/World/FGWorldDirector.cpp','Source/ProjectFG/World/FGWorldDirector.h','Source/ProjectFG/World/FGPatrolController.cpp','Source/ProjectFG/Variant_Shooter/ShooterCharacter.cpp','Source/ProjectFG/Variant_Shooter/ShooterCharacter.h','Source/ProjectFG/Variant_Shooter/Weapons/ShooterWeapon.cpp','Source/ProjectFG/Variant_Shooter/Weapons/ShooterDroppedMagazine.cpp','Config/WorldDesign.json']
for name in paths:copy(ROOT/name,'Source/'+name)
prior=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_TransportMap/manifest.json';old=json.loads(prior.read_text(encoding='utf-8'))
source_records=[f for f in old['files'] if f['archive'].startswith(('Source/','MapSources/'))]
comparison={'source_records':len(source_records),'asset_binary_records':len(old['asset_and_binary_fingerprints']),
 'source_mismatches':[f['source'] for f in source_records if sha(ROOT/f['source'])!=f['sha256']],
 'asset_binary_mismatches':[f['path'] for f in old['asset_and_binary_fingerprints'] if sha(ROOT/f['path'])!=f['sha256']]}
assert not comparison['source_mismatches'] and not comparison['asset_binary_mismatches']
(DEST/'artifact_comparison.json').write_text(json.dumps(comparison,indent=2)+'\n',encoding='utf-8')
results={n:json.loads((FOLDER/n).read_text(encoding='utf-8'))['passed'] for n in ['GunFeelCurrent.json','LauncherLoading.json','Recoil.json','SprintSwitch.json','SprintJump.json','ContinuousDamage.json','OverheadHealth.json','Cleanup.json']}
assert all(results.values())
diagnostic=json.loads((FOLDER/'DeadPublicEvent.json').read_text());assert diagnostic['passed'] and diagnostic['defect_reproduced'] and not diagnostic['feature_requirement_met']
for p in (DEST/'Source/Scripts').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
assert all(sha(DEST/f['archive'])==f['sha256'] for f in files)
manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
 'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'scope':'Requirement audit only; no product changes, native build or commit',
 'previous_evidence':'../2026-12-03_TransportMap/manifest.json','files':files,'artifact_comparison':comparison,
 'privacy':'Credential configuration, full engine logs and other-project private records excluded'}
(DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
validation={'passed':True,'meaning':'Evidence integrity and diagnostic validity; NOT product complete',
 'files':len(files),'functional_reports':results,'diagnostic_completed':True,'dead_capture_feature_requirement_met':False,
 'known_unfixed_defects':['Dead possessed pawn advances public event capture before respawn'],
 'dead_capture_progress_delta':diagnostic['dead_progress_delta'],'source_and_asset_comparison':comparison}
(DEST/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'archived_files':len(files),'integrity_passed':True,'dead_capture_feature_requirement_met':False}))
