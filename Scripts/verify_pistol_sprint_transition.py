"""PIE: complete a pistol reload, then measure the entry into a raised run."""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert w,'Start PIE before the pistol transition check'
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
origin=p.get_actor_location();rotation=pc.get_control_rotation()
p.disable_input(pc);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting()
p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(1)
p.set_actor_location(u.Vector(-350,-650,110),False,True);pc.set_control_rotation(u.Rotator())
report={'checks':[],'samples':[]};stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.1
timeout=time.monotonic()+30;handle=None
output=Path(u.Paths.project_saved_dir())/'Codex'/'PistolSprintTransition.json'


def check(ok,message):
    assert ok,message
    report['checks'].append(message)


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=error is None
    if error:report['error']=error
    try:
        p.do_stop_sprinting();p.do_move(0,0);p.do_stop_firing()
        p.get_movement_component().stop_movement_immediately();p.enable_input(pc)
        p.set_actor_location(origin,False,True);pc.set_control_rotation(rotation)
    except Exception:report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')


def pose():
    camera=p.get_component_by_class(u.CameraComponent)
    t=u.MathLibrary.make_relative_transform(p.get_current_weapon().get_first_person_mesh().get_world_transform(),camera.get_world_transform())
    return {'p':t.translation.to_tuple(),'q':t.rotation.to_tuple(),'camera_offset_z':camera.get_editor_property('relative_location').z}


def angle(a,b):
    return math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))))))


def tick(dt):
    global stage,deadline,start
    try:
        assert time.monotonic()<timeout,'Pistol transition timeout'
        now=u.GameplayStatics.get_time_seconds(w);gun=p.get_current_weapon()
        if stage==3:
            p.do_move(0,1);sample=pose();sample['t']=now-start;report['samples'].append(sample)
        if now<deadline:return
        if stage==0:
            p.do_start_firing();p.do_stop_firing();stage=1;deadline=now+.25
        elif stage==1:
            p.do_reload();stage=2;deadline=now+gun.get_editor_property('reload_duration')+.15
        elif stage==2:
            check(not gun.is_reloading(),'Pistol reload finishes before sprint starts')
            report['rest']=pose();p.do_start_sprinting();p.do_move(0,1);start=now;deadline=now+1.15;stage=3
        else:
            s=report['samples'];rest=report['rest']
            first_move=math.dist(s[0]['p'],rest['p']);first_turn=angle(s[0]['q'],rest['q'])
            max_step=max(math.dist(a['p'],b['p']) for a,b in zip(s,s[1:]));max_turn=max(angle(a['q'],b['q']) for a,b in zip(s,s[1:]))
            report['metrics']={'first_frame_cm':first_move,'first_frame_degrees':first_turn,'max_step_cm':max_step,'max_step_degrees':max_turn}
            check(first_move<.6 and first_turn<2,'Post-reload sprint begins without a pose jump')
            check(max_step<2.5 and max_turn<8,'Raised carry entry changes gradually across frames')
            check(max(x['camera_offset_z'] for x in s)-min(x['camera_offset_z'] for x in s)<.01,'Raised-run transition adds no camera height bob')
            finish()
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
