"""PIE: repeat moving weapon switches, sprint exits and sprint-to-fire.

Optional globals: output_name, repeats=3, record_only=False, screenshot_prefix.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0); pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc and 'Lvl_GunFeel' in w.get_path_name()
origin=p.get_actor_location(); rotation=pc.get_control_rotation(); original_slot=p.get_equipped_weapon_slot()
original_damage=p.get_editor_property('can_be_damaged')
old_stow=p.get_editor_property('weapon_stow_duration')
if 'stow_duration' in globals():p.set_editor_property('weapon_stow_duration',globals()['stow_duration'])
old_dilation=u.GameplayStatics.get_global_time_dilation(w)
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
folder=Path(u.Paths.project_saved_dir())/'Codex'; output=folder/globals().get('output_name','RifleReadyPose.json')
report={'passed':None,'samples':[],'checks':[],'record_only':globals().get('record_only',False),
        'stow_duration':p.get_editor_property('weapon_stow_duration')}
output.write_text(json.dumps(report),encoding='utf-8')
p.disable_input(pc);p.set_editor_property('can_be_damaged',False)
u.GameplayStatics.set_game_paused(w,False);u.GameplayStatics.set_global_time_dilation(w,1)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(1)
stage='setup';deadline=u.GameplayStatics.get_time_seconds(w)+1.2;timeout=time.monotonic()+90
repeat=0;handle=None;start=0;baseline=None


def angle(a,b):return math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))))))


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=None if report['record_only'] and not error else not error and all(c['passed'] for c in report['checks'])
    try:
        p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
        p.get_movement_component().stop_movement_immediately();p.set_actor_location(origin,False,True)
        pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',original_damage)
        p.do_equip_weapon_slot(original_slot);p.enable_input(pc)
        p.set_editor_property('weapon_stow_duration',old_stow)
        u.GameplayStatics.set_global_time_dilation(w,old_dilation)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')


def check(ok,message):report['checks'].append({'passed':bool(ok),'message':message,'repeat':repeat})


def pose(now):
    camera=p.get_component_by_class(u.CameraComponent);gun=p.get_current_weapon()
    t=u.MathLibrary.make_relative_transform(gun.get_first_person_mesh().get_world_transform(),camera.get_world_transform())
    muzzle=u.MathLibrary.make_relative_transform(gun.get_first_person_mesh().get_socket_transform(gun.get_editor_property('muzzle_socket_name')),camera.get_world_transform())
    return {'t':now-start,'stage':stage,'repeat':repeat,'slot':p.get_equipped_weapon_slot(),
            'switching':p.is_switching_weapons(),'sprinting':p.is_sprinting(),
            'ammo':gun.get_bullet_count(),'reloading':gun.is_reloading(),
            'p':t.translation.to_tuple(),'q':t.rotation.to_tuple(),'muzzle_roll':muzzle.rotation.rotator().roll,
            'speed':p.get_velocity().length(),'camera_relative':camera.get_editor_property('relative_location').to_tuple()}


def begin(now):
    global stage,deadline,start,repeat
    gun=p.get_current_weapon()
    if gun.get_bullet_count()<gun.get_magazine_size():
        p.do_reload();stage='refill';deadline=now+gun.get_editor_property('reload_duration')+.5
        return
    repeat+=1;start=now
    p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
    p.set_actor_location(u.Vector(-350,-650,110),False,True);pc.set_control_rotation(u.Rotator())
    p.do_start_sprinting();p.do_move(0,1)
    stage='sprint';deadline=now+1.25


def tick(dt):
    global stage,deadline,baseline
    try:
        assert time.monotonic()<timeout,'Ready pose timeout'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage not in ['setup','clean_setup']:
            if stage in ['sprint','to_pistol','pistol_sprint','to_rifle','rifle_sprint','fire']:p.do_move(0,1)
            report['samples'].append(pose(now))
        if now<deadline:return
        if stage=='setup':
            p.do_equip_weapon_slot(0);stage='clean_setup';deadline=now+1.2
        elif stage=='clean_setup':
            baseline=pose(now);report['baseline']=baseline;begin(now)
        elif stage=='refill':
            assert not p.get_current_weapon().is_reloading(),'Preparation reload did not finish'
            begin(now)
        elif stage=='sprint':p.do_equip_weapon_slot(1);stage='to_pistol';deadline=now+1.0
        elif stage=='to_pistol':stage='pistol_sprint';deadline=now+.9
        elif stage=='pistol_sprint':p.do_equip_weapon_slot(0);stage='to_rifle';deadline=now+1.0
        elif stage=='to_rifle':stage='rifle_sprint';deadline=now+.65
        elif stage=='rifle_sprint':p.do_start_firing();stage='fire';deadline=now+.65
        elif stage=='fire':
            p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
            stage='idle';deadline=now+1.5
        else:
            final=pose(now);firing=[s for s in report['samples'] if s['repeat']==repeat and s['stage']=='fire']
            fire_start=firing[0]['t']
            settled=[s for s in firing if s['t']-fire_start>=.16]
            metrics={'repeat':repeat,'idle_angle_error':angle(final['q'],baseline['q']),
                     'idle_position_error':math.dist(final['p'],baseline['p']),
                     'fire_angle_max_after_160ms':max(angle(s['q'],baseline['q']) for s in settled),
                     'final_roll':final['muzzle_roll']}
            report.setdefault('metrics',[]).append(metrics)
            check(metrics['idle_angle_error']<1 and metrics['idle_position_error']<.25,'Moving switch and sprint exit return to the same idle pose')
            check(metrics['fire_angle_max_after_160ms']<3,'Sprint-to-fire is within 3 degrees of ready pose after 160 ms')
            check(all(math.dist(s['camera_relative'],baseline['camera_relative'])<.001 for s in report['samples']),'Pose transition adds no camera-relative bob')
            if globals().get('screenshot_prefix'):
                u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/(globals()['screenshot_prefix']+str(repeat)+'.png')).resolve())+' -nosuffix',pc)
            if repeat==globals().get('repeats',3):finish()
            else:begin(now)
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
