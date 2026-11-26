"""Capture one pistol reload at its physical phases and compare barrel pitch."""
import json
import math
from pathlib import Path
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
u.GameplayStatics.set_game_paused(w,False)
p.disable_input(pc);pc.set_ignore_look_input(True)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(1)
u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings')).set_editor_property('bThrottleCPUWhenNotForeground',False)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0')
folder=Path(u.Paths.project_dir()).resolve()/'Saved'/'Codex'
prefix=globals().get('output_prefix','PistolReloadBefore')
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.3;index=0;data=[]
phases=[.05,.35,.70,.86,.97]

def capture(label):
    gun=p.get_current_weapon();mesh=gun.get_first_person_mesh();eye=p.get_component_by_class(u.CameraComponent).get_world_transform()
    muzzle=mesh.get_socket_transform(gun.get_editor_property('muzzle_socket_name'))
    direction=u.MathLibrary.inverse_transform_direction(eye,u.MathLibrary.get_forward_vector(muzzle.rotation.rotator()))
    t=u.MathLibrary.make_relative_transform(mesh.get_world_transform(),eye)
    data.append({'phase':label,'progress':gun.get_reload_progress(),'pitch':math.degrees(math.atan2(direction.z,math.hypot(direction.x,direction.y))),'p':t.translation.to_tuple(),'q':t.rotation.to_tuple()})
    u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/f'{prefix}_{label}.png')+' -nosuffix',pc)

def tick(dt):
    global stage,deadline,index
    now=u.GameplayStatics.get_time_seconds(w);gun=p.get_current_weapon()
    if stage==2:
        if index<len(phases) and gun.get_reload_progress()>=phases[index]:
            capture(str(index));index+=1
        if not gun.is_reloading() and index:
            capture('return');(folder/f'{prefix}.json').write_text(json.dumps(data,indent=2))
            p.enable_input(pc);pc.reset_ignore_look_input();u.unregister_slate_post_tick_callback(handle);u.log('PISTOL_PHASE_REVIEW_DONE');return
        return
    if now<deadline:return
    if stage==0:
        capture('idle');p.do_start_firing();p.do_stop_firing();stage=1;deadline=now+.7
    else:
        p.do_reload();stage=2

handle=u.register_slate_post_tick_callback(tick)
