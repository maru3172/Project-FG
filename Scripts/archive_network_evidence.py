"""Immutable allowlisted network/recoil evidence; never reads credential config."""
import ast,hashlib,json,re,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
SRC=ROOT/'Saved/Codex/NetworkFoundation'
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-04_NetworkFoundation'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    assert not DEST.exists(),'Use a new directory; historical evidence is immutable'
    required=['Combat','DeadPublicEventFixed','GunFeelCurrent','Phases','Party','Lifecycle','RegionHandoff','LateralRecoilBefore','LateralRecoilAfter','LateralRecoilADS','Cleanup']
    results={name:json.loads((SRC/(name+'.json')).read_text(encoding='utf-8')) for name in required}
    assert all(d.get('passed') and not d.get('cleanup_error') for d in results.values()),'Required runtime report is incomplete'
    DEST.mkdir(parents=True);files=[]
    def copy(path,relative):
        target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
        if path.suffix=='.log':
            raw=path.read_text(encoding='utf-8-sig',errors='replace')
            target.write_text(re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+','<USER_HOME>',raw),encoding='utf-8')
        else:shutil.copy2(path,target)
        files.append({'source':path.relative_to(ROOT).as_posix(),'archive':relative,'sha256':sha(target),'bytes':target.stat().st_size})
    for p in sorted(SRC.glob('*.json')):
        if p.name!='EditorToolSchema.json':copy(p,'Reports/'+p.name)
    for p in sorted(SRC.glob('Build*Success.log')):copy(p,'Builds/'+p.name)
    copy(SRC/'BuildImpactTypeFailure.log','Builds/BuildImpactTypeFailure.log')
    copy(SRC/'ServerRegion02CrashSanitized.txt','Reports/ServerRegion02CrashSanitized.txt')
    copy(SRC/'configure_pie.py','Source/Tools/configure_pie.py')
    scripts=['setup_network_combat_test','verify_network_combat','setup_phase_network_test','verify_phase_network','verify_party_network','verify_network_lifecycle','verify_local_region_handoff','verify_current_gunfeel','verify_gunfeel','verify_recoil_response','analyze_lateral_recoil','diagnose_dead_public_event','run_field_polish_checks','cleanup_network_editor','archive_network_evidence']
    sources=[ROOT/'Scripts'/(n+'.py') for n in scripts]
    for stem in ['FGWorldDirector','FGPublicEventSite','FGPatrolCamp','FGPatrolController','FGRegionGameMode','FGWorldTravelSubsystem','FGFieldRaidSite']:
        sources+=list((ROOT/'Source/ProjectFG/World').glob(stem+'.*'))
    for stem in ['ShooterCharacter','ShooterPlayerController']:
        sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter').glob(stem+'.*'))
    for folder,stems in [('AI',['ShooterNPC']),('Weapons',['ShooterWeapon','ShooterProjectile']),('UI',['ShooterFeedbackHUD'])]:
        for stem in stems:sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter'/folder).glob(stem+'.*'))
    sources+=list((ROOT/'Source/ProjectFG/World').glob('FGWorldHUD.*'))
    for p in sorted(set(sources)):copy(p,'Source/'+p.relative_to(ROOT).as_posix())
    paths=[ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll',ROOT/'Content/Variant_Shooter/Blueprints/BP_ShooterCharacter.uasset']
    paths+=list((ROOT/'Content/World/Prototype/Levels').glob('Lvl_Region*.umap'))
    fingerprints=[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in paths]
    prior=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_TransportMap/manifest.json'
    assets=[f for f in json.loads(prior.read_text(encoding='utf-8'))['asset_and_binary_fingerprints'] if f['path'].startswith('Content/')]
    comparison={'reference':prior.relative_to(ROOT).as_posix(),'compared_assets':len(assets),'mismatches':[f['path'] for f in assets if sha(ROOT/f['path'])!=f['sha256']]}
    assert not comparison['mismatches'],'An earlier preserved asset changed'
    (DEST/'asset_comparison.json').write_text(json.dumps(comparison,indent=2)+'\n',encoding='utf-8')
    for p in (DEST/'Source').rglob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    assert all(sha(DEST/f['archive'])==f['sha256'] for f in files)
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'state':'Uncommitted work; unrelated earlier assets and configuration preserved',
        'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
        'engine':'5.8.2 / Win64 Development Editor / NoSound',
        'previous_evidence':'../2026-12-03_RequirementAudit/manifest.json',
        'excluded':'Credential configuration, full engine logs, personal identifiers and server process dumps',
        'build_scope':'Combat/dead-capture/gun84: earlier network builds. Phase/party: 50.69s build. ADS: visual-guard 9.65s build. Region handoff and final lifecycle: logout-guard 14.02s build. Later native differences affect dedicated presentation, local port parsing, per-connection arrival and logout respawn; no weapon/phase balance changes.',
        'files':files,'asset_binary_fingerprints':fingerprints,'asset_comparison':comparison}
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    validation={'passed':True,'meaning':'Artifact integrity and recorded execution outcomes; not full game completion',
        'files':len(files),'fingerprints':len(fingerprints),'required_reports':{n:bool(d['passed']) for n,d in results.items()},
        'not_tested':['Raid pattern/difficulty (user deferred)','WAN/latency/packet loss','Cross-server authenticated party persistence','Packaged platform performance','Subjective fun/nausea acceptance']}
    (DEST/'validation.json').write_text(json.dumps(validation,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(validation))
if __name__=='__main__':main()
