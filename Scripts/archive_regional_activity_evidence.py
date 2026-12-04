"""One immutable content checkpoint before the separate motion-sync task."""
import ast,hashlib,json,re,shutil,subprocess
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parent.parent;SAVED=ROOT/'Saved/Codex/RegionalContent'
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-04_RegionalContent'
REQUIRED=['Region1_Final2','Region2_Final1','Region3_Final2','ScheduleRegion1_Final1','ScheduleRegion2_Final1','ScheduleRegion3_Final2','PhaseLifecycle_Final1','CombatRegression_Final1','ScheduleTravel','VisualRegion1_Final','VisualRegion2_Final','VisualRegion3_Final','Cleanup','EnvironmentClosed']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    reports={n:json.loads((SAVED/(n+'.json')).read_text(encoding='utf-8-sig')) for n in REQUIRED}
    assert all(r.get('passed') and not r.get('cleanup_error') for r in reports.values())
    assert not DEST.exists(),'Never overwrite historical evidence'
    DEST.mkdir(parents=True);copied=[]
    def copy(p,rel):
        target=DEST/rel;target.parent.mkdir(parents=True,exist_ok=True)
        if p.suffix=='.log':target.write_text(re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+','<USER_HOME>',p.read_text(encoding='utf-8-sig',errors='replace')),encoding='utf-8')
        else:shutil.copy2(p,target)
        copied.append({'source':p.relative_to(ROOT).as_posix(),'archive':rel,'sha256':sha(target),'bytes':target.stat().st_size})
    for p in sorted(SAVED.glob('*.json')):copy(p,'Reports/'+p.name)
    for p in sorted(SAVED.glob('Build*.log')):copy(p,'Builds/'+p.name)
    for p in sorted(SAVED.glob('*.png')):copy(p,'Screenshots/'+p.name)
    scripts=['setup_regional_activity_assets','verify_regional_activities','verify_activity_schedule','verify_activity_phase_lifecycle','verify_activity_schedule_travel','capture_regional_activity','archive_regional_activity_evidence','setup_phase_network_test','setup_network_combat_test','verify_network_combat','run_field_polish_checks','cleanup_network_editor']
    sources=[ROOT/'Scripts'/(n+'.py') for n in scripts]
    for n in ['FGRegionalActivity','FGPublicEventSite','FGWorldDirector','FGWorldHUD','FGWorldTravelSubsystem','FGPatrolCamp','FGPatrolController']:
        sources+=list((ROOT/'Source/ProjectFG/World').glob(n+'.*'))
    for n in ['ShooterCharacter','ShooterPlayerController']:
        sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter').glob(n+'.*'))
    sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter/Weapons').glob('ShooterProjectile.*'))
    sources+=[ROOT/'Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.cpp',ROOT/'Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.h',ROOT/'Config/WorldDesign.json',ROOT/'Saved/Codex/NetworkFoundation/configure_pie.py']
    for p in sorted(set(sources)):copy(p,'Source/'+p.relative_to(ROOT).as_posix())
    for p in (DEST/'Source').rglob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    previous=ROOT/'Docs/WorkLogs/Evidence/2026-12-04_RegionSession/manifest.json'
    prior=json.loads(previous.read_text(encoding='utf-8'))['asset_comparison']['reference']
    assets=json.loads((ROOT/prior).read_text(encoding='utf-8'))['asset_and_binary_fingerprints']
    assets=[f for f in assets if f['path'].startswith('Content/')]
    comparison={'reference':prior,'compared_assets':len(assets),'mismatches':[f['path'] for f in assets if sha(ROOT/f['path'])!=f['sha256']]}
    assert not comparison['mismatches'],comparison
    material=ROOT/'Content/World/Prototype/Materials/M_Activity.uasset'
    fingerprint_paths=[ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll',ROOT/'Binaries/Win64/ProjectFG.exe',material]
    fingerprints=[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in fingerprint_paths]
    counts={n:len(r.get('checks',[])) for n,r in reports.items()}
    summary={'passed':True,'checks_by_report':counts,'encounters_by_region':{n:len(reports[n]['encounters']) for n in REQUIRED[:3]},
             'random_draws':{n:{'count':len(reports[n]['random_kinds']),'observed_kinds':reports[n]['observed_random_kind_count']} for n in REQUIRED[3:6]},
             'phase_measurements':reports['PhaseLifecycle_Final1']['measurements'],'asset_comparison':comparison,
             'visual_review':'Final gameplay and regional-map images inspected separately; initial Region1 Activity.png captured the map by mistake and is retained as failed capture evidence.',
             'unverified':['Subjective fun and combat balance','Dedicated-server/WAN behavior for new activities','Packaged/cook/stage play','Long-duration/large-population load','Economy/progression and production persistence']}
    (DEST/'validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
              'scope':'Regional fixed gameplay on periodic no-repeat four-zone rotation; independent public random kinds and four-zone rotation; authority/phase/objective/arrival safety, session-only completion guard',
              'engine':'UE5.8.2, Win64 Development Editor07/Game04, NoSound; PIE listen3 and standalone real regional loads',
              'state':'Uncommitted content checkpoint before subsequent character motion synchronization; existing unrelated modifications retained',
              'excluded':'Config/DefaultEngine.ini, raw session engine logs, credentials, names and tokens',
              'binary_and_new_material_fingerprints':fingerprints,'asset_comparison':comparison,'files':copied}
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert all(sha(DEST/f['archive'])==f['sha256'] for f in copied)
    print(json.dumps({'passed':True,'files':len(copied),'checks':counts,'fingerprints':len(fingerprints),'asset_mismatches':comparison['mismatches']}))
if __name__=='__main__':main()
