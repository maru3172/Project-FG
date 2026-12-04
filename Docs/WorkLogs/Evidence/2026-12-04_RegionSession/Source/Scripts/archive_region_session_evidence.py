"""One immutable allowlisted archive; excludes raw session logs and credentials."""
import ast,hashlib,json,re,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;SAVED=ROOT/'Saved/Codex/RegionSession'
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-04_RegionSession'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    required=['ServiceContract','Runtime','PartyUI','ServiceFailure','RemoteHealthUI','CombatNormal','CombatLagLoss','Lifecycle','GunFeelCurrent','StandaloneTravel','LowHealthAfter','Cleanup','EnvironmentClosed']
    outcomes={n:json.loads((SAVED/(n+'.json')).read_text(encoding='utf-8')) for n in required}
    assert all(d.get('passed') and not d.get('cleanup_error') for d in outcomes.values())
    assert outcomes['RemoteHealthUI']['feature_requirement_met']
    assert outcomes['RemoteHealthUI']['recovery_requirement_met']
    assert not DEST.exists(),'Keep historical evidence immutable'
    DEST.mkdir(parents=True);files=[]
    def copy(source,relative):
        target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
        if source.suffix=='.log':
            raw=source.read_text(encoding='utf-8-sig',errors='replace')
            target.write_text(re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+','<USER_HOME>',raw),encoding='utf-8')
        else:shutil.copy2(source,target)
        files.append({'source':source.relative_to(ROOT).as_posix(),'archive':relative,'sha256':sha(target),'bytes':target.stat().st_size})
    for p in sorted(SAVED.glob('*.json')):copy(p,'Reports/'+p.name)
    for p in sorted(SAVED.glob('Build*.log')):copy(p,'Builds/'+p.name)
    # Only the primary viewport captures inspected with generic fixture names.
    for name in ['PartyPanel.png','PartyInvitation.png','PartyRoster.png']:copy(SAVED/name,'Screenshots/'+name)
    scripts=['local_session_service','run_local_session_environment','verify_local_session_service','verify_region_session_runtime','verify_party_ui','verify_session_service_failure','diagnose_remote_health_ui','verify_network_conditions','verify_standalone_region_state','analyze_region_session_results','archive_region_session_evidence',
             'setup_network_combat_test','setup_phase_network_test','verify_network_combat','verify_network_lifecycle','verify_current_gunfeel','verify_gunfeel','run_field_polish_checks','cleanup_network_editor']
    sources=[ROOT/'Scripts'/(n+'.py') for n in scripts]
    for stem in ['FGLocalSessionSubsystem','FGRegionSessionTypes','FGRegionGameMode','FGWorldTravelSubsystem','FGWorldDirector','FGWorldHUD']:
        sources+=list((ROOT/'Source/ProjectFG/World').glob(stem+'.*'))
    for stem in ['ShooterCharacter','ShooterPlayerController']:
        sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter').glob(stem+'.*'))
    sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter/Weapons').glob('ShooterWeapon.*'))
    sources+=list((ROOT/'Source/ProjectFG/Variant_Shooter/UI').glob('ShooterBulletCounterUI.*'))
    sources+=[ROOT/'Source/ProjectFG/ProjectFG.Build.cs',ROOT/'Saved/Codex/NetworkFoundation/configure_pie.py']
    for p in sorted(set(sources)):copy(p,'Source/'+p.relative_to(ROOT).as_posix())
    prior=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_TransportMap/manifest.json'
    assets=[f for f in json.loads(prior.read_text(encoding='utf-8'))['asset_and_binary_fingerprints'] if f['path'].startswith('Content/')]
    comparison={'reference':prior.relative_to(ROOT).as_posix(),'compared_assets':len(assets),'mismatches':[f['path'] for f in assets if sha(ROOT/f['path'])!=f['sha256']]}
    assert not comparison['mismatches']
    (DEST/'asset_comparison.json').write_text(json.dumps(comparison,indent=2)+'\n',encoding='utf-8')
    fingerprints=[{'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'bytes':p.stat().st_size} for p in [ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll',ROOT/'Binaries/Win64/ProjectFG.exe']]
    for p in (DEST/'Source').rglob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    assert all(sha(DEST/f['archive'])==f['sha256'] for f in files)
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'state':'Uncommitted work; pre-existing changes retained',
        'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'engine':'UE5.8.2 / Win64 Development Editor + Game compile / NoSound',
        'previous_evidence':'../2026-12-04_NetworkFoundation/manifest.json',
        'scope':'Ephemeral local authority, state/party handoff, actual party UI, remote health binding, owner FP initialization and focused regression',
        'build_scope':'Final arrival-readiness Editor33.51s/Game46.86s: runtime25/UI7/failure3/gun84/standalone6+lowHP6. Health-binding Editor39.76s: normal19/emulated19/lifecycle6/remote health+recovery. Final differences only defer restoration until pawn BeginPlay/loadout and remove the artificial health floor of 1; no combat/health-regeneration changes.',
        'excluded':'Config/DefaultEngine.ini, all session engine logs, credentials, environment secrets and transfer values',
        'files':files,'binary_fingerprints':fingerprints,'asset_comparison':comparison}
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    result={'passed':True,'meaning':'Evidence integrity and recorded execution; not production release readiness','files':len(files),'fingerprints':len(fingerprints),
        'required_reports':{n:d['passed'] for n,d in outcomes.items()},'remote_health_ui_requirement_met':True,
        'unverified':['External PC/WAN','Cook/stage/pak and packaged play','Production account identity/TLS/key distribution/persistence','Destination crash after disconnect recovery','Large/long-duration session load','Subjective feel/cooperation acceptance']}
    (DEST/'validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))
if __name__=='__main__':main()
