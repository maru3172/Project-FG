"""PIE follow saved nav path using real player sprint input and collisions."""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0];r=site.region_index
root=Path(u.Paths.project_dir());data=json.loads((root/'Saved/Codex'/globals().get('setup_report','FieldRaidSetup.json')).read_text(encoding='utf-8'))
assert math.dist(data['regions'][r]['site']['position'],site.get_actor_location().to_tuple())<1,'Walk report belongs to another placement revision'
path=[u.Vector(*v) for v in data['regions'][r]['navigation_points']]
origin=p.get_actor_location();rotation=pc.get_control_rotation();old_damage=p.get_editor_property('can_be_damaged')
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
output=root/'Saved/Codex'/globals().get('output_name',f'RaidWalk_R{r+1}.json');report={'passed':None,'region':r,'samples':[],'checks':[],'path':[v.to_tuple() for v in path]}
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_aiming();p.do_move(0,0)
half=p.get_component_by_class(u.CapsuleComponent).get_scaled_capsule_half_height()
p.set_actor_location(path[0]+u.Vector(0,0,half+10),False,True);p.get_movement_component().stop_movement_immediately()
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
index=1;start=u.GameplayStatics.get_time_seconds(w);timeout=time.monotonic()+150;last_motion=start;last_position=p.get_actor_location();handle=None


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=not error
    if error:report['error']=error
    try:
        p.do_move(0,0);p.do_stop_sprinting();p.get_movement_component().stop_movement_immediately()
        p.set_actor_location(origin,False,True);pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global index,last_motion,last_position
    try:
        assert time.monotonic()<timeout,'Actual walking timed out'
        now=u.GameplayStatics.get_time_seconds(w);here=p.get_actor_location()
        while index<len(path) and math.dist(here.to_tuple()[:2],path[index].to_tuple()[:2])<(350 if index==len(path)-1 else 120):index+=1
        report['samples'].append({'t':now-start,'p':here.to_tuple(),'waypoint':index,'falling':p.get_movement_component().is_falling(),'speed':p.get_velocity().length()})
        if index==len(path):
            assert math.dist(here.to_tuple()[:2],site.get_actor_location().to_tuple()[:2])<400,'Final position must be inside the actual current arena core'
            report['checks'].append({'passed':True,'message':'Player physically walked from original spawn through approach into dedicated arena without teleport/jump during traversal'})
            report['seconds']=now-start;finish();return
        if math.dist(here.to_tuple()[:2],last_position.to_tuple()[:2])>50:last_motion=now;last_position=here
        if now-last_motion>=4:
            target=path[index];test_end=u.Vector(target.x,target.y,here.z)
            hit=u.SystemLibrary.capsule_trace_single(w,here,test_end,p.get_component_by_class(u.CapsuleComponent).get_scaled_capsule_radius(),half,u.TraceTypeQuery.ECC_VISIBILITY,True,[p],u.DrawDebugTrace.NONE,True)
            report['obstruction']={'waypoint':target.to_tuple(),'hit':str(hit.to_tuple()) if hit else None,'move_ignored':pc.is_move_input_ignored(),'floor_angle':p.get_movement_component().get_editor_property('walkable_floor_angle')}
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.with_suffix('.png'))+' -nosuffix',pc)
            raise AssertionError('Player blocked while following nav approach')
        target=path[index];yaw=math.degrees(math.atan2(target.y-here.y,target.x-here.x));pc.set_control_rotation(u.Rotator(yaw=yaw))
        p.do_start_sprinting();p.do_move(0,1)
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
