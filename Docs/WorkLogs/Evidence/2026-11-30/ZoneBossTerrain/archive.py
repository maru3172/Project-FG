"""Snapshot this task's saved reports; never drive the editor or rerun gameplay."""
import hashlib
import json
from pathlib import Path
import re
from datetime import datetime,timezone,timedelta

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[4]
assert (PROJECT/'ProjectFG.uproject').exists()
previous=json.loads((ROOT/'manifest.json').read_text()) if (ROOT/'manifest.json').exists() else {'files':[]}
items={item['archive']:item for item in previous['files']}
names=['ZoneBossSetup.json','ZoneBossLayout.json','ZoneBossLayout_BeforeSeparation.json',
       'ZoneBossLayoutFinalValidation.json','ZoneBossLayoutValidation.json','ZoneBossVerification.json',
       'ZoneBossVerification_FirstDamageAttempt.json','ZoneBossVerification_NearbyEncounters.json',
       'ZoneBossVerification_FrozenPIE.json','ZoneBossVerification_CleanupAttempt.json',
       'ZoneBossSetup_OverlappingLevelLoad.json','RegionalTravelVerification.json','WorldPatrolVerification.json',
       'RegionalMapViewVerification.json','RegionalMapViewVerification_CoverAttempt.json','RegionalMapLarge_CoverAttempt.png',
       'RegionalTraversalRelief.json','RegionalTraversalRelief_1536.json','RegionalTraversalRelief_Aspect4K.json',
       'RegionalTerrainCapture.json','RegionalTerrainCapture_ReadPastIEND.json','RegionalTerrainCapture_FeatherOnly.json',
       'MapGeneratorDependency.json','MapValidationEnvironment.json','ZoneBossCombat.png',
       'TraversalRelief_BeforeSmoothing.png','TraversalRelief_1536.png',
       'ZoneBossTerrainMapBuild.log','ZoneBossFriendlyFireBuild.log','TraversalReliefFinalBuild.log',
       'RegionalMapZoomBuild.log','MapEdgeClarityBuild.log','FullScreenMapBuild.log','FullScreenMapOverlayBuild.log',
       'FullScreenMapFinalBuild.log','CompleteRegionalMapBuild.log',
       'FinalRegionAssetInspection.json','FinalRegionAssetInspection_BeforeSquare.json','FinalMapTextureInspection.json']
names += [f'RegionalMap{mode}_{i}.png' for mode in ['Large','Fit'] for i in range(1,4)]
sources=[('Saved/Codex/'+name,name) for name in names]
sources += [('SourceArt/World/T_Region_1_TerrainCapture.png','DiscardedSatelliteMap.png')]
for source,name in sources:
    path=PROJECT/source
    if not path.exists():
        if name in items:continue
        raise FileNotFoundError(source)
    raw=path.read_bytes();data=raw
    if path.suffix in ['.json','.log']:
        data=re.sub(rb'C:[\\/]+Users[\\/]+[^\\/\r\n"]+',b'<USERPROFILE>',data)
    (ROOT/name).write_bytes(data)
    items[name]={'source':source,'archive':name,'source_sha256':hashlib.sha256(raw).hexdigest(),
                 'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),
                 'transformation':'user-home paths redacted' if raw!=data else 'unchanged bytes'}

paths=['Config/WorldDesign.json','Source/ProjectFG/World/FGPatrolCamp.h','Source/ProjectFG/World/FGPatrolCamp.cpp',
       'Source/ProjectFG/World/FGPatrolController.cpp','Source/ProjectFG/World/FGWorldDirector.h','Source/ProjectFG/World/FGWorldHUD.cpp',
       'Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.h','Source/ProjectFG/Variant_Shooter/AI/ShooterNPC.cpp',
       'Source/ProjectFG/Variant_Shooter/UI/ShooterFeedbackHUD.cpp',
       'Source/ProjectFG/Variant_Shooter/ShooterPlayerController.h','Source/ProjectFG/Variant_Shooter/ShooterPlayerController.cpp',
       'Content/World/Prototype/Enemies/BP_RegionalBoss.uasset','Content/World/Prototype/Lvl_Regions_Prototype.umap']
paths += ['Scripts/'+name for name in ['boss_layout.py','setup_zone_bosses.py','build_traversal_relief.py',
         'terrain_map_image.py','capture_region_maps.py','import_traversal_relief.py','install_map_generator_dependencies.py',
         'setup_world.py','verify_zone_bosses.py','verify_regional_map_view.py','verify_world_patrols.py']]
for i in range(1,4):
    paths += [f'Content/World/Prototype/Levels/Lvl_Region{i:02d}.umap',
              f'Content/World/Prototype/Maps/T_Region_{i}_TraversalRelief.uasset',
              f'SourceArt/World/T_Region_{i}_TraversalRelief.png']
manifest={'baseline':'58f6f4f + preceding uncommitted gun/health changes',
          'archived_kst':datetime.now(timezone(timedelta(hours=9),'Asia/Seoul')).isoformat(timespec='seconds'),
          'status':'Uncommitted local task; report timestamps and native build stages differ as documented',
          'files':list(items.values()),
          'implementation_files':[{'path':p,'sha256':hashlib.sha256((PROJECT/p).read_bytes()).hexdigest()} for p in paths]}
(ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'archived_files':len(items),'implementation_files':len(paths)}))
