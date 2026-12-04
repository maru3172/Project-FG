"""Immutable motion checkpoint; never archive sensitive engine configuration."""
import ast, hashlib, json, re, shutil, subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
SAVED=ROOT/'Saved/Codex/MotionSync'
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-05_MotionSync'
REQUIRED=['Runtime_Attempt1','Runtime_Dedicated_Attempt1','Runtime_LagLoss_Attempt1',
          'Visual_Final1','CombatFinal','GunFeelFinal','SprintJumpFinal','SprintSwitch',
          'HoverBike/Runtime','PIERestored','Cleanup','EnvironmentClosed']

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    reports={name:json.loads((SAVED/(name+'.json')).read_text(encoding='utf-8-sig')) for name in REQUIRED}
    assert all(r.get('passed') and not r.get('cleanup_error') for r in reports.values())
    assert not DEST.exists(),'Historical evidence must never be overwritten'
    DEST.mkdir(parents=True);copied=[]
    def copy(path,relative):
        target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
        if path.suffix in ['.log','.json','.py','.cpp','.h']:
            value=path.read_text(encoding='utf-8-sig',errors='strict')
            value=re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s"\']+','<USER_HOME>',value)
            target.write_text(value,encoding='utf-8')
        else:shutil.copy2(path,target)
        copied.append({'source':path.relative_to(ROOT).as_posix(),'archive':relative,
                       'sha256':sha(target),'bytes':target.stat().st_size})
    for path in sorted(SAVED.rglob('*')):
        if not path.is_file():continue
        if path.suffix=='.json':copy(path,'Reports/'+path.relative_to(SAVED).as_posix())
        elif path.suffix=='.png':copy(path,'Screenshots/'+path.relative_to(SAVED).as_posix())
        elif path.name.startswith('Build') and path.suffix=='.log':copy(path,'Builds/'+path.name)
        elif path.name=='BeforeScript.py':copy(path,'DiagnosticBaseline/'+path.name)
    scripts=['diagnose_motion_replication','verify_motion_sync','capture_motion_sync','configure_motion_pie',
             'run_field_polish_checks','verify_network_combat','setup_network_combat_test',
             'verify_current_gunfeel','verify_gunfeel','verify_sprint_jump','verify_sprint_switch',
             'verify_hover_bike','setup_hover_bike_fixtures','cleanup_network_editor','analyze_motion_sync_results','archive_motion_sync_evidence']
    sources=[ROOT/'Scripts'/(name+'.py') for name in scripts]
    for name in ['ShooterCharacter','ShooterMotionState','ShooterThirdPersonPresentation','ShooterArmsPresentation']:
        sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter').glob(name+'.*'))
    sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter/Weapons').glob('ShooterWeapon.*'))
    sources.append(ROOT/'Saved/Codex/NetworkFoundation/configure_pie.py')
    for path in sorted(set(sources)):copy(path,'Source/'+path.relative_to(ROOT).as_posix())
    for path in (DEST/'Source').rglob('*.py'):ast.parse(path.read_text(encoding='utf-8-sig'))
    content=ROOT/'Docs/WorkLogs/Evidence/2026-12-04_RegionalContent/manifest.json'
    checkpoint=json.loads(content.read_text(encoding='utf-8'))
    reference=checkpoint['asset_comparison']['reference']
    assets=[f for f in json.loads((ROOT/reference).read_text(encoding='utf-8'))['asset_and_binary_fingerprints'] if f['path'].startswith('Content/')]
    material=next(f for f in checkpoint['binary_and_new_material_fingerprints'] if f['path'].endswith('M_Activity.uasset'))
    assets.append(material)
    comparison={'reference':content.relative_to(ROOT).as_posix(),'compared_assets':len(assets),
                'mismatches':[f['path'] for f in assets if sha(ROOT/f['path'])!=f['sha256']]}
    assert not comparison['mismatches'],comparison
    bins=[ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll',ROOT/'Binaries/Win64/ProjectFG.exe']
    fingerprints=[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in bins]
    counts={name:len(report.get('checks',[])) for name,report in reports.items()}
    summary={'passed':True,'checks_by_report':counts,'asset_comparison':comparison,
             'runtime_cases':{name:len(reports[name]['cases']) for name in REQUIRED[:3]},
             'arm_length_maximum_error_cm':{name:reports[name]['maximum_sampled_arm_length_error_cm'] for name in REQUIRED[:3]},
             'visual_review':'All ten Final1 images manually inspected; earlier overhead-elbow failure retained.',
             'unverified':['Human judgment of naturalness, feel and fun','Real WAN or separate executable-process motion session',
                           'Late join/relevancy loss and regain in the middle of a transition','Packaged/cook/stage play',
                           'CPU/GPU/bandwidth overhead and large-population soak']}
    (DEST/'validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
              'scope':'Shared authority/predicted movement; compact replicated combat motion and third-person presentation; run/jump/ADS/fire/hold/switch',
              'engine':'UE5.8.2, Win64 Development Editor06/Game01, NoSound; listen3/dedicated authority+2 clients/emulated lag-loss/standalone PIE',
              'state':'Uncommitted working-tree checkpoint; unrelated earlier changes retained; no motion asset save',
              'excluded':'Config/DefaultEngine.ini, raw engine session logs, credentials and user home identifiers',
              'content_checkpoint':content.relative_to(ROOT).as_posix(),'asset_comparison':comparison,
              'binary_fingerprints':fingerprints,'files':copied}
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert all(sha(DEST/entry['archive'])==entry['sha256'] for entry in copied)
    print(json.dumps({'passed':True,'files':len(copied),'checks':counts,'asset_mismatches':comparison['mismatches']}))

if __name__=='__main__':main()
