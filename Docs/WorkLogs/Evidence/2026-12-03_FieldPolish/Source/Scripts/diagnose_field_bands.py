"""PIE controlled visibility isolation for the reported farm-band obstruction."""
import json
import math
from pathlib import Path
import sys
import time
import traceback
import unreal as u
root=Path(u.Paths.project_dir());sys.path.insert(0,str(root/'Scripts'))
import patrol_layout as terrain
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
folder=root/'Saved/Codex/FieldBand';folder.mkdir(exist_ok=True)
report={'passed':None,'images':[]};output=folder/globals().get('output_name','Isolation.json')
origin=p.get_actor_location();rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged');throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
props=u.GameplayStatics.get_all_actors_of_class(w,u.StaticMeshActor)
fields=[a for a in props if a.get_actor_label().startswith('FG_R1_Field_')]
roads=[a for a in props if '_Road_' in a.get_actor_label()]
visibility=[(a,a.get_editor_property('hidden')) for a in fields+roads]
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
camp=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp) if not a.boss_encounter)
c=camp.get_actor_location();options=[]
for i in range(24):
    a=i*math.tau/24;x=c.x+math.cos(a)*2300;y=c.y+math.sin(a)*2300;z,n=terrain.surface(0,x,y)
    if n>.90:options.append((abs(z-c.z),x,y,z))
_,x,y,z=min(options)
hit=u.SystemLibrary.line_trace_single(w,u.Vector(x,y,z+2000),u.Vector(x,y,z-2000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p],u.DrawDebugTrace.NONE,True);assert hit
p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,100),False,True);p.get_movement_component().stop_movement_immediately()
pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),c+u.Vector(0,0,120)))
report.update(fields=len(fields),roads=len(roads),location=p.get_actor_location().to_tuple(),rotation={'pitch':pc.get_control_rotation().pitch,'yaw':pc.get_control_rotation().yaw,'roll':pc.get_control_rotation().roll})
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1;handle=None;timeout=time.monotonic()+20


def shot(name):
    u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/(name+'.png'))+' -nosuffix',pc);report['images'].append(name+'.png')
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        for a,hidden in visibility:a.set_actor_hidden_in_game(hidden)
        p.set_actor_location(origin,False,True);p.get_movement_component().stop_movement_immediately();pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged',damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline
    try:
        assert time.monotonic()<timeout,'Visibility comparison timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage==0:shot('After' if globals().get('capture_only',False) else 'Before');stage=5 if globals().get('capture_only',False) else 1
        elif stage==1:
            for a in fields:a.set_actor_hidden_in_game(True)
            stage=2
        elif stage==2:shot('WithoutFields');stage=3
        elif stage==3:
            for a,hidden in visibility:a.set_actor_hidden_in_game(hidden)
            for a in roads:a.set_actor_hidden_in_game(True)
            stage=4
        elif stage==4:shot('WithoutRoads');stage=5
        else:finish();return
        deadline=now+.25
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
