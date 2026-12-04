"""Explicit allowlist: preserve follow-up evidence without full editor/config logs."""
import hashlib,json,re,shutil,subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
DEST=ROOT/'Docs/WorkLogs/Evidence/2026-12-03_TransportMap'
SAVED=ROOT/'Saved/Codex'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def archive(path,relative):
    target=DEST/relative;target.parent.mkdir(parents=True,exist_ok=True)
    if path.suffix.lower()=='.log':
        raw=path.read_text(encoding='utf-8-sig',errors='replace')
        sanitized=re.sub(r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+','<USER_HOME>',raw)
        assert not target.exists(),'Refusing to replace a historical build log'
        target.write_text(sanitized,encoding='utf-8')
        return {'source':path.relative_to(ROOT).as_posix(),'archive':relative.as_posix(),'bytes':target.stat().st_size,'sha256':digest(target),'format':'User-home paths redacted; build text otherwise preserved'}
    if target.exists():
        assert digest(target)==digest(path),'Refusing to overwrite different historical evidence: '+str(target)
    else:shutil.copy2(path,target)
    return {'source':path.relative_to(ROOT).as_posix(),'archive':relative.as_posix(),'bytes':target.stat().st_size,'sha256':digest(target)}
def main():
    DEST.mkdir(parents=True,exist_ok=True);files=[]
    for folder in ['HoverBike','Followup']:
        for path in sorted((SAVED/folder).glob('*')):
            if path.suffix.lower() in ['.json','.png'] or (path.suffix.lower()=='.log' and path.name.startswith('Build')):
                files.append(archive(path,Path('Reports')/folder/path.name))
    for name in ['RouteOwnershipAudit.json','RouteOwnershipRepair.json','OwnershipPlacementRegression.json','OwnershipTravel.json','MapPixels.json','MapOrientation.json']:
        path=SAVED/'FieldPolish'/name
        if path.exists():files.append(archive(path,Path('Reports/OwnershipAndMap')/name))
    for path in sorted((SAVED/'FieldPolish').glob('*Heading_*.png')):
        files.append(archive(path,Path('Reports/OwnershipAndMap')/path.name))
    for name in ['MinimapCartography.json','RegionalTraversalRelief.json','AimReloadVerification.json']:
        files.append(archive(SAVED/name,Path('Reports')/name))
    scripts=['archive_transport_map_evidence','verify_hover_bike','verify_hover_lifecycle','verify_field_respawn','verify_sprint_switch','verify_recovery_ui','verify_map_ui',
             'setup_hover_bike_assets','setup_hover_bike_fixtures','setup_trail_fixtures','verify_map_orientation','verify_cartography_pixels',
             'verify_regional_map_view','verify_regional_travel','run_field_polish_checks','export_map_landmarks','cartography_landmarks',
             'crisp_cartography','build_minimap_cartography','build_traversal_relief','import_traversal_relief','import_minimap_cartography',
             'raid_geography','refresh_zone_ownership','setup_world','world_layout','traversal_geometry','terrain_map_image',
             'verify_rifle_ready_pose','verify_sprint_jump','verify_rifle_reload','verify_aim_reload']
    sources=[ROOT/'Scripts'/(name+'.py') for name in scripts]
    sources += list((ROOT/'Source/ProjectFG/World').glob('FGHoverBike*'))
    for stem in ['ShooterCharacter','ShooterPlayerController']:
        sources += list((ROOT/'Source/ProjectFG/Variant_Shooter').glob(stem+'.*'))
    for stem in ['FGWorldHUD','FGFieldRaidBoss']:
        sources += list((ROOT/'Source/ProjectFG/World').glob(stem+'.*'))
    for stem in ['ShooterBulletCounterUI','ShooterFeedbackHUD']:
        sources += list((ROOT/'Source/ProjectFG/Variant_Shooter/UI').glob(stem+'.*'))
    sources += [ROOT/'Config/MapLandmarks.json',ROOT/'Config/FieldRaidZones.json']
    for path in sorted(sources):files.append(archive(path,Path('Source')/path.relative_to(ROOT)))
    for path in sorted((ROOT/'SourceArt/World').glob('T_Region_*')):
        if path.suffix=='.png' and ('Minimap' in path.name or 'TraversalRelief' in path.name):
            files.append(archive(path,Path('MapSources')/path.name))
    assets=list((ROOT/'Content/World/Transport').rglob('*.uasset'))
    assets+=list((ROOT/'Content/World/Prototype/Maps').glob('T_Region_*TraversalRelief.uasset'))
    assets+=list((ROOT/'Content/World/Prototype/Maps').glob('T_Region_*Minimap.uasset'))
    assets+=list((ROOT/'Content/World/Prototype/Levels').glob('Lvl_Region*.umap'))
    assets += [ROOT/'Content/World/Prototype/Lvl_Regions_Prototype.umap',ROOT/'Binaries/Win64/UnrealEditor-ProjectFG.dll']
    fingerprints=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(assets)]
    manifest={'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'state':'Uncommitted current workspace; unrelated prior changes preserved',
              'archived_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
              'excluded':'Config/DefaultEngine.ini, raw engine logs and credentials are never read or archived',
              'verification_build_note':'Runtime32 passed on camera-fix build (44.27s). Latest native change only adds field respawn in PlayerController (12.72s); mounted lifecycle, six field death cases and recovery UI are checked on that build. Weapon/map checks are earlier unchanged-code focused regressions.',
              'previous_evidence':'../2026-12-03_FieldPolish/manifest.json','files':files,'asset_and_binary_fingerprints':fingerprints}
    path=DEST/'manifest.json';assert not path.exists(),'Use a new archive directory for later changes'
    path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    valid=all(digest(DEST/f['archive'])==f['sha256'] for f in files)
    (DEST/'validation.json').write_text(json.dumps({'passed':valid,'archived_files':len(files),'fingerprinted_assets_and_binary':len(fingerprints)},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':valid,'files':len(files),'fingerprints':len(fingerprints)}))
if __name__=='__main__':main()
