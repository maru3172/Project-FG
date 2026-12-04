"""PIE outside-polygon recovery (physical collision is checked separately)."""
import json,time,traceback,math
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);r=d.active_region_index;region=d.regions[r]
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','FieldPolish/WorldBoundary.json');report={'passed':None,'region':r,'checks':[],'cases':[]}
origin=p.get_actor_location();rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged')
p.disable_input(pc);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0);p.set_editor_property('can_be_damaged',False)
tests=[u.Vector(region.maximum.x+3000,origin.y,origin.z),u.Vector(origin.x,region.maximum.y+3000,origin.z),u.Vector(region.minimum.x-3000,origin.y,origin.z)]
stage='teleport';index=0;deadline=u.GameplayStatics.get_time_seconds(w)+.8;handle=None;timeout=time.monotonic()+20
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error and all(report['checks'])
    if error:report['error']=error
    p.set_actor_location(origin,False,True);p.get_movement_component().stop_movement_immediately();pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',damage);p.enable_input(pc)
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global index,stage,deadline
    try:
        assert time.monotonic()<timeout
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='teleport':
            p.set_actor_location(tests[index],False,True);p.get_movement_component().stop_movement_immediately();stage='check';deadline=now+.6;return
        actual=p.get_actor_location();distance=math.dist(actual.to_tuple()[:2],origin.to_tuple()[:2])
        report['cases'].append({'forced_outside':tests[index].to_tuple(),'recovered':actual.to_tuple(),'distance_from_original_cm':distance})
        report['checks'].append(distance<200 and d.active_region_index==r);index+=1
        if index==len(tests):finish();return
        stage='teleport';deadline=now+.5
    except Exception:finish(traceback.format_exc())
output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
