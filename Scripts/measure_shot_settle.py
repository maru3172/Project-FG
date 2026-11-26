"""Record a single shot and the ensuing stationary weapon/hand recovery."""
import json
from pathlib import Path
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
u.GameplayStatics.set_game_paused(w,False)
pc.set_ignore_look_input(True);pc.set_ignore_move_input(True);p.disable_input(pc)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(globals().get('slot',0))
u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings')).set_editor_property('bThrottleCPUWhenNotForeground',False)
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.3;samples=[]
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','ShotSettle.json')

def tick(dt):
    global stage,deadline,start
    now=u.GameplayStatics.get_time_seconds(w)
    if stage==1:
        camera=p.get_component_by_class(u.CameraComponent);arms=p.get_arms_presentation();objects={'gun':p.get_current_weapon().get_first_person_mesh().get_world_transform()}
        for bone in ['hand_l','hand_r','lowerarm_l','lowerarm_r']:objects[bone]=arms.get_socket_transform(bone)
        poses={}
        for name,t in objects.items():
            t=u.MathLibrary.make_relative_transform(t,camera.get_world_transform());q=t.rotation;v=t.translation
            poses[name]={'p':[v.x,v.y,v.z],'q':[q.x,q.y,q.z,q.w]}
        samples.append({'t':now-start,'poses':poses})
    if now<deadline:return
    if stage==0:
        p.do_start_firing();p.do_stop_firing();start=now;deadline=now+5;stage=1
    else:
        output.write_text(json.dumps({'samples':samples},indent=2))
        p.enable_input(pc);pc.set_ignore_look_input(False);pc.set_ignore_move_input(False)
        u.unregister_slate_post_tick_callback(handle);u.log('SHOT_SETTLE_CAPTURED '+str(output))

handle=u.register_slate_post_tick_callback(tick)
