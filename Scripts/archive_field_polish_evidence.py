"""Archive current evidence without touching prior task snapshots or secrets."""
import ast,hashlib,json,re,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;SAVED=ROOT/'Saved/Codex';DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_FieldPolish'
DEST.mkdir(parents=True,exist_ok=True);files=[]
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def copy(path,relative):
    target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
    if path.suffix in ('.json','.log','.py'):
        data=path.read_text(encoding='utf-8-sig',errors='strict');data=re.sub(r'(?i)C:[\\/]Users[\\/][^\\/\s\"]+',r'C:/Users/<user>',data)
        target.write_text(data,encoding='utf-8',newline='\n')
    else:shutil.copy2(path,target)
    files.append({'path':relative.as_posix(),'source':path.relative_to(ROOT).as_posix(),'bytes':target.stat().st_size,'sha256':digest(target)})

required=['CurvedWorldVerification','RegionalMapViewVerification','MapOrientation','MapPixels','CartographyContrast','ContinuousDamageAfter','OverheadHealth','WorldBoundary','RecoilAfter','RaidWalk_R1','RaidWalk_R2','RaidWalk_R3','CurvedRuntimeResult','SessionRestore']
for name in required:
    data=json.loads((SAVED/'FieldPolish'/f'{name}.json').read_text(encoding='utf-8-sig'));assert data['passed'] is True and not data.get('cleanup_error'),name
for folder in ['FieldBand','FieldPolish','MapClarity','FieldPolishFirstPass']:
    for path in sorted((SAVED/folder).rglob('*')):
        if path.is_file() and path.suffix in ('.json','.png','.log','.py'):copy(path,Path(folder)/path.relative_to(SAVED/folder))
for name in ['RegionalTraversalRelief.json','MinimapCartography.json','FinalRaidGeography.json','FinalFieldRaidSetup.json','FinalZoneBossSetup.json','RelocatedRaidGeography.json']:
    if (SAVED/name).exists():copy(SAVED/name,Path('Generation')/name)
for name in ['BeforeRaidZones.json','BeforeBossSites.json','GeographyVerification.json','IntermediateCentralPlan.json']:
    if (SAVED/'FieldPlacement'/name).exists():copy(SAVED/'FieldPlacement'/name,Path('Placement')/name)

source_names=['Config/FieldRaidZones.json','Source/ProjectFG/World/FGWorldDirector.h','Source/ProjectFG/World/FGWorldDirector.cpp','Source/ProjectFG/World/FGWorldHUD.h','Source/ProjectFG/World/FGWorldHUD.cpp','Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.h','Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.cpp','Source/ProjectFG/Variant_Shooter/ShooterCharacter.cpp']
source_names += ['Scripts/'+name for name in ['crisp_cartography.py','traversal_geometry.py','build_traversal_relief.py','build_minimap_cartography.py','import_traversal_relief.py','import_minimap_cartography.py','raid_geography.py','raid_layout.py','boss_layout.py','patrol_layout.py','refresh_raid_geography.py','setup_world.py','setup_world_patrols.py','setup_zone_bosses.py','setup_field_raids.py','field_rows.py','diagnose_field_bands.py','verify_field_rows.py','verify_raid_geography.py','verify_field_raid_world.py','verify_raid_walk.py','verify_map_orientation.py','verify_cartography_pixels.py','verify_world_boundary.py','verify_continuous_damage.py','setup_trail_fixtures.py','verify_regional_map_view.py','verify_recoil_response.py','run_field_polish_checks.py','archive_field_polish_evidence.py']]
sources=[]
for name in source_names:
    path=ROOT/name;sources.append({'path':name,'sha256':digest(path),'bytes':path.stat().st_size})
    if path.suffix=='.py':ast.parse(path.read_text(encoding='utf-8-sig'))
    copy(path,Path('Source')/name)
def git(*args):return subprocess.check_output(['git','-c','core.quotepath=false',*args],cwd=ROOT,text=True,encoding='utf-8').strip()
assets=[]
for name in git('ls-files','-m','-o','--exclude-standard','--','Content/World','SourceArt/World').splitlines():
    path=ROOT/name
    if path.is_file():assets.append({'path':name,'sha256':digest(path),'bytes':path.stat().st_size})
manifest={'timestamp_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'base_commit':git('rev-parse','HEAD'),'status':'Uncommitted working tree; no push requested for this task','files':files,'source_fingerprints':sources,'affected_asset_fingerprints':assets,'built_module_sha256':digest(ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll'),'exclusions':['Config/DefaultEngine.ini: pre-existing credential-bearing local change','Full editor logs and user account identifiers'],'limits':['Single representative traversal per final region, not exhaustive movement','Current color contrast is a source-image diagnostic, not a usability score or WCAG claim','No remote multiplayer, packaged build or performance comparison in this task']}
(DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for f in files:assert digest(DEST/f['path'])==f['sha256']
validation={'passed':True,'archived_files':len(files),'verified_hashes':len(files),'source_files':len(sources),'required_current_reports':len(required),'base_commit':manifest['base_commit']}
(DEST/'validation.json').write_text(json.dumps(validation,indent=2)+'\n',encoding='utf-8');print(json.dumps(validation))
