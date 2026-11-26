"""Measure visible wrist and forearm motion in camera space, not only the gun."""
import json
from pathlib import Path
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
u.GameplayStatics.set_game_paused(w,False)
p.disable_input(pc);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(0)
u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings')).set_editor_property('bThrottleCPUWhenNotForeground',False)
mode=globals().get('pose','idle');stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.2;samples=[]
origin=p.get_actor_location();original_rotation=pc.get_control_rotation()
if mode=='sprint' and 'Lvl_GunFeel' in w.get_path_name():
    # Keep the run clear of target stands so collisions cannot restart the jog.
    p.set_actor_location(u.Vector(-350,-650,110),False,True)
    pc.set_control_rotation(u.Rotator())
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','ArmsMotion.json')


def tick(dt):
    global stage,deadline,start
    now=u.GameplayStatics.get_time_seconds(w)
    if mode=='sprint' and stage==3:p.do_move(0,1)
    if stage==3:
        camera=p.get_component_by_class(u.CameraComponent);arms=p.get_arms_presentation();bones={}
        gun=p.get_current_weapon().get_first_person_mesh().get_world_transform()
        for name in ['hand_l','hand_r','lowerarm_l','lowerarm_r']:
            t=u.MathLibrary.make_relative_transform(arms.get_socket_transform(name),camera.get_world_transform());q=t.rotation;v=t.translation
            bones[name]={'p':[v.x,v.y,v.z],'q':[q.x,q.y,q.z,q.w]}
        grips={name:u.MathLibrary.inverse_transform_location(gun,arms.get_socket_location(name)).to_tuple() for name in ['hand_l','hand_r']}
        samples.append({'t':now-start,'bones':bones,'grips':grips,'camera_height':camera.get_world_location().z})
    if now<deadline:return
    if stage==0 and mode=='reload':p.do_start_firing();p.do_stop_firing();stage=1;deadline=now+.25
    elif stage in [0,1]:
        if mode=='reload':p.do_reload()
        if mode=='sprint':p.do_start_sprinting();p.do_move(0,1)
        start=now;stage=3;deadline=now+2.3
    else:
        p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately();p.enable_input(pc)
        p.set_actor_location(origin,False,True);pc.set_control_rotation(original_rotation)
        output.write_text(json.dumps({'pose':mode,'samples':samples},indent=2))
        u.unregister_slate_post_tick_callback(handle);u.log('ARMS_MOTION_CAPTURED '+str(output))


handle=u.register_slate_post_tick_callback(tick)
