"""PIE ground-safe patrol/boss minimap visual captures, with state cleanup."""
import json
import math
from pathlib import Path
import sys
import time
import traceback
import unreal as u
root=Path(u.Paths.project_dir());sys.path.insert(0,str(root/'Scripts'))
import patrol_layout as terrain
import world_layout as layout
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
director=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);r=director.active_region_index
origin=p.get_actor_location();rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged');throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
output=root/'Saved/Codex/MinimapCapture.json';report={'passed':None,'cases':[]}
camps=u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp)
targets=[next(a for a in camps if not a.boss_encounter),next(a for a in camps if a.boss_encounter)]
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
index=0;stage='place';deadline=0;handle=None;timeout=time.monotonic()+20


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=not error
    if error:report['error']=error
    try:
        p.set_actor_location(origin,False,True);p.get_movement_component().stop_movement_immediately();pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged',damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(throttle)),pc)
    except Exception:report['passed']=False;report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global index,stage,deadline
    try:
        assert time.monotonic()<timeout,'Minimap capture timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='place':
            c=targets[index].get_actor_location();options=[]
            for i in range(24):
                radius=2300 if index==0 else 4300
                a=i*math.tau/24;x=c.x+math.cos(a)*radius;y=c.y+math.sin(a)*radius
                z,n=terrain.surface(r,x,y)
                if n>.90:options.append((abs(z-c.z),x,y,z))
            assert options,'No stable camera standing position';_,x,y,z=min(options)
            hit=u.SystemLibrary.line_trace_single(w,u.Vector(x,y,z+2000),u.Vector(x,y,z-2000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p],u.DrawDebugTrace.NONE,True)
            assert hit;p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,100),False,True);p.get_movement_component().stop_movement_immediately()
            pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),c+u.Vector(0,0,120)))
            stage='capture';deadline=now+2;return
        if stage=='capture':
            enemies=[n for n in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC) if n.current_hp>0 and math.dist(n.get_actor_location().to_tuple()[:2],p.get_actor_location().to_tuple()[:2])<10000]
            name='Minimap_Patrol_Grounded.png' if index==0 else 'Minimap_ZoneBoss.png'
            report['cases'].append({'image':name,'nearby_alive_enemies':len(enemies),'grounded':not p.get_movement_component().is_falling()})
            assert enemies and not p.get_movement_component().is_falling(),'Standing player and nearby enemies required'
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/name)+' -nosuffix',pc)
            stage='next';deadline=now+.3;return
        index+=1
        if index==2:finish();return
        stage='place'
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
