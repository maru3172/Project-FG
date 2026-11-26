"""Record eye-relative reload motion, including the return to the held pose."""
import json
import math
from pathlib import Path
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0)
pc=u.GameplayStatics.get_player_controller(w,0)
u.GameplayStatics.set_game_paused(w,False)
if hasattr(pc,'is_world_map_open') and pc.is_world_map_open(): pc.toggle_world_map()
p.disable_input(pc)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting()
p.get_movement_component().stop_movement_immediately()
u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings')).set_editor_property('bThrottleCPUWhenNotForeground',False)
p.do_equip_weapon_slot(globals().get('slot',0))
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.1
samples=[]
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','ReloadMotion.json')


def tick(dt):
    global stage,deadline,start,duration
    now=u.GameplayStatics.get_time_seconds(w)
    gun=p.get_current_weapon()
    if stage==2:
        camera=p.get_component_by_class(u.CameraComponent)
        transform=u.MathLibrary.make_relative_transform(gun.get_first_person_mesh().get_world_transform(),camera.get_world_transform())
        pos=transform.translation;quat=transform.rotation
        samples.append({'t':now-start,'p':[pos.x,pos.y,pos.z],'q':[quat.x,quat.y,quat.z,quat.w]})
    if now<deadline:return
    if stage==0:
        p.do_start_firing();p.do_stop_firing();deadline=now+.25;stage=1
    elif stage==1:
        p.do_reload();start=now;duration=gun.get_editor_property('reload_duration');deadline=now+duration+.6;stage=2
    else:
        output.write_text(json.dumps({'duration':duration,'samples':samples},indent=2))
        p.enable_input(pc)
        u.unregister_slate_post_tick_callback(handle)
        u.log('WEAPON_MOTION_CAPTURED '+str(output))


handle=u.register_slate_post_tick_callback(tick)
