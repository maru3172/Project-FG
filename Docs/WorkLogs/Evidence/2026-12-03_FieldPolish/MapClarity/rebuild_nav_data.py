import unreal as u,json
from pathlib import Path
actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors();changed=[]
for a in actors:
 if not a.get_actor_label().startswith(('FG_R2_Terrain_','FG_TraversalCliff_')):continue
 mesh=a.static_mesh_component.get_editor_property('static_mesh');nav=mesh.get_editor_property('nav_collision')
 changed.append({'mesh':mesh.get_path_name(),'nav_before':nav.get_path_name() if nav else None})
 mesh.set_editor_property('has_navigation_data',False);mesh.set_editor_property('has_navigation_data',True)
 nav=mesh.get_editor_property('nav_collision');changed[-1]['nav_after']=nav.get_path_name() if nav else None
 u.EditorAssetLibrary.save_loaded_asset(mesh,False)
Path('C:/ProjectFG/ProjectFG/Saved/Codex/MapClarity/NavRebuild.json').write_text(json.dumps(changed,indent=2))
next(a for a in actors if isinstance(a,u.FGFieldRaidSite)).build_raid_navigation()
