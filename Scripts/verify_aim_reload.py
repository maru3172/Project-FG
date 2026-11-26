"""Check that aiming exits before reload begins and stays off afterwards."""
import json
from pathlib import Path
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
p.disable_input(pc);pc.set_ignore_look_input(True)
p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(0)
camera=p.get_component_by_class(u.CameraComponent)
report={'checks':[]};stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.2
output=Path(u.Paths.project_saved_dir())/'Codex'/'AimReloadVerification.json'

def check(ok,message):
    assert ok,message
    report['checks'].append(message)

def finish():
    p.do_stop_firing();p.do_stop_aiming();p.enable_input(pc);pc.reset_ignore_look_input()
    output.write_text(json.dumps(report,indent=2));u.unregister_slate_post_tick_callback(handle)

def tick(dt):
    global stage,deadline
    try:
        now=u.GameplayStatics.get_time_seconds(w)
        gun=p.get_current_weapon()
        if stage==4 and gun.is_reloading() and gun.get_reload_progress()>.4 and 'surface_capture' not in report:
            report['surface_capture']=True
            u.SystemLibrary.execute_console_command(w,'shot filename='+str((Path(u.Paths.project_dir())/'Saved'/'Codex'/'ReloadSurface.png').resolve())+' -nosuffix',pc)
        if stage==3 and gun.is_reloading() and 'reload_start_fov' not in report:
            report['reload_start_fov']=camera.field_of_view
            check(camera.field_of_view>89,'Reload begins only after the ADS camera has returned to normal')
        if now<deadline:return
        if stage==0:
            pp=camera.get_editor_property('post_process_settings')
            check(pp.get_editor_property('override_motion_blur_amount') and pp.get_editor_property('motion_blur_amount')==0,'The player camera disables the unrequested motion-blur effect')
            p.do_start_firing();p.do_stop_firing();deadline=now+.25
        elif stage==1:
            p.do_start_aiming();deadline=now+.6
        elif stage==2:
            check(camera.field_of_view<70,'Reload request begins from an established ADS pose')
            p.do_reload();check(not gun.is_reloading(),'R first exits ADS before starting the reload timer')
            deadline=now+.4
        elif stage==3:
            check(gun.is_reloading() and camera.field_of_view>89,'Reload runs in the normal held pose')
            deadline=now+1.4
        elif stage==4:
            check(not gun.is_reloading() and gun.get_bullet_count()==gun.get_magazine_size(),'Reload completes and replenishes the magazine')
            check(camera.field_of_view>89,'Completing reload does not automatically resume ADS')
            p.do_start_aiming();deadline=now+.6
        else:
            check(camera.field_of_view<70,'A fresh right-click can re-enter ADS after reload')
            report['passed']=True;finish();u.log('AIM_RELOAD_VERIFICATION_OK');return
        stage+=1
    except Exception:
        report['passed']=False;report['error']=traceback.format_exc();finish();u.log_error(report['error'])

handle=u.register_slate_post_tick_callback(tick)
