"""Capture physical reload stages at temporary slow motion; restore afterwards."""
import json
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
folder=Path(u.Paths.project_saved_dir())/'Codex'
old_dilation=u.GameplayStatics.get_global_time_dilation(w)
p.disable_input(pc);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting()
p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(0)
thresholds=[.12,.44,.62,.85,.98];index=0;stage=0
deadline=u.GameplayStatics.get_time_seconds(w)+1.0;timeout=time.monotonic()+60
report={'phases':[]};handle=None


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=error is None
    if error:report['error']=error
    try:
        u.GameplayStatics.set_global_time_dilation(w,old_dilation)
        p.do_stop_firing();p.enable_input(pc)
        report['restored_time_dilation']=u.GameplayStatics.get_global_time_dilation(w)
    except Exception:report['cleanup_error']=traceback.format_exc()
    (folder/'RifleReloadVisual.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')


def tick(dt):
    global stage,deadline,index
    try:
        assert time.monotonic()<timeout,'Reload capture timeout'
        now=u.GameplayStatics.get_time_seconds(w);gun=p.get_current_weapon()
        if stage==2:
            if index<len(thresholds) and gun.get_reload_progress()>=thresholds[index]:
                name='RifleReloadStage_'+str(index)+'.png'
                mesh=gun.get_first_person_mesh();action=gun.get_action_presentation()
                arms=p.get_arms_presentation()
                wrist=arms.get_socket_location('hand_l')
                palm=wrist+(arms.get_socket_location('middle_01_l')-wrist)*.65
                grip=u.MathLibrary.transform_location(action.get_world_transform(),u.Vector(4.8,0,.25))
                hand_grip=u.MathLibrary.transform_location(arms.get_socket_transform('hand_l'),u.Vector(10,-2.6,0))
                report['phases'].append({'requested':thresholds[index],'actual':gun.get_reload_progress(),
                    'action_cm':gun.get_action_travel(),'palm_to_handle_cm':(palm-grip).length(),
                    'grip_to_handle_cm':(hand_grip-grip).length(),
                    'finger_direction_gun':u.MathLibrary.inverse_transform_direction(mesh.get_world_transform(),arms.get_socket_location('middle_03_l')-palm).to_tuple(),
                    'finger_joints_gun':{f+'_'+str(j):u.MathLibrary.inverse_transform_location(mesh.get_world_transform(),arms.get_socket_location(f+'_'+str(j).zfill(2)+'_l')).to_tuple() for f in ['index','middle','ring','pinky','thumb'] for j in [1,2,3]},'image':name})
                u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/name).resolve())+' -nosuffix',pc)
                index+=1
            if not gun.is_reloading() and index:
                finish()
            return
        if now<deadline:return
        if stage==0:
            p.do_start_firing();p.do_stop_firing();stage=1;deadline=now+.3
        else:
            u.GameplayStatics.set_global_time_dilation(w,.35)
            p.do_reload();stage=2
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
