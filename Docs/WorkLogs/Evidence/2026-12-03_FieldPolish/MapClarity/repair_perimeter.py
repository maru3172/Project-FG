import unreal as u,json,sys,math
from pathlib import Path
sys.path.insert(0,'C:/ProjectFG/ProjectFG/Scripts');import world_layout as w,raid_layout as l
actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors();changed=[];polygon=w.REGIONS[1]['boundary']
for a in actors:
 if not a.get_actor_label().startswith('FG_R2_Perimeter_'):continue
 i=int(a.get_actor_label().rsplit('_',1)[1]);first=polygon[i];second=polygon[(i+1)%len(polygon)];dx=second[0]-first[0];dy=second[1]-first[1]
 before=a.get_actor_location().to_tuple();a.set_actor_location(u.Vector((first[0]+second[0])*.5,(first[1]+second[1])*.5,20000),False,True);a.set_actor_rotation(u.Rotator(yaw=math.degrees(math.atan2(dy,dx))),False);a.set_actor_scale3d(u.Vector((math.hypot(dx,dy)+1000)/100,14,500));changed.append({'actor':a.get_actor_label(),'before':before,'after':a.get_actor_location().to_tuple()})
Path('C:/ProjectFG/ProjectFG/Saved/Codex/MapClarity/PerimeterRepair.json').write_text(json.dumps(changed,indent=2))
site=next(a for a in actors if isinstance(a,u.FGFieldRaidSite));site.build_raid_navigation()
world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();path=u.NavigationSystemV1.find_path_to_location_synchronously(world,u.Vector(*l.raids()[1]['route'][0])+u.Vector(0,0,110),site.get_actor_location()+u.Vector(0,0,110));print('FULL_NAV',bool(path and path.is_valid() and not path.is_partial()));assert path and path.is_valid() and not path.is_partial();assert u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level()
