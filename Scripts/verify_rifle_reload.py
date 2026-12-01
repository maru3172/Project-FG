"""Actual PIE magazine/charging-handle sequence. Announces shooting beforehand."""
import json
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
p.disable_input(pc);p.do_stop_sprinting();p.do_stop_firing();p.do_stop_aiming()
p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(0)
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','RifleReloadSequence.json')
report={'checks':[],'samples':[],'record_only':globals().get('record_only',False)}
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+1.1;timeout=time.monotonic()+30
gun=None;handle=None


def check(ok,message):
    assert ok,message
    report['checks'].append(message)


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=not error if not report['record_only'] else None
    if error:report['error']=error
    try:
        p.do_stop_firing();p.do_stop_aiming();p.enable_input(pc)
    except Exception:report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
    u.log('RIFLE_RELOAD_SEQUENCE '+str(report['passed']))


def tick(dt):
    global stage,deadline,gun
    try:
        assert time.monotonic()<timeout,'Rifle sequence timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage==2:
            mesh=gun.get_first_person_mesh();mag=gun.get_magazine_presentation()
            t=u.MathLibrary.make_relative_transform(mag.get_world_transform(),mesh.get_world_transform())
            grip=u.MathLibrary.transform_location(p.get_arms_presentation().get_socket_transform('hand_l'),u.Vector(10,-2.6,0))
            magazine_grip=u.MathLibrary.transform_location(mag.get_world_transform(),u.Vector(0,0,-5.6))
            camera=p.get_component_by_class(u.CameraComponent)
            view=u.MathLibrary.make_relative_transform(mesh.get_world_transform(),camera.get_world_transform())
            report['samples'].append({'p':gun.get_reload_progress(),'reloading':gun.is_reloading(),
                'action_cm':gun.get_action_travel(),'mag_visible':mag.is_visible(),'detached':gun.is_magazine_detached(),
                'mag_local':t.translation.to_tuple(),'mag_grip_error_cm':(grip-magazine_grip).length(),'gun_camera_position':view.translation.to_tuple(),'gun_camera_rotation':view.rotation.to_tuple(),'ammo':gun.get_bullet_count()})
        if now<deadline:return
        if stage==0:
            gun=p.get_current_weapon();p.do_start_firing();p.do_stop_firing();deadline=now+.25;stage=1
        elif stage==1:
            p.do_reload();report['duration']=gun.get_editor_property('reload_duration');deadline=now+report['duration']+.45;stage=2
        else:
            s=report['samples'];active=[x for x in s if x['reloading']]
            assert active,'No actual reload samples'
            report['peak_action_cm']=max(x['action_cm'] for x in active)
            if not report['record_only']:
                check(1.2<=report['duration']<=1.4,'Rifle keeps the requested short reload duration')
                check(gun.get_action_presentation().get_editor_property('static_mesh') is not None,'Charging handle is an actual visible mesh component')
                check(any(x['detached'] and x['p']<.18 for x in active),'Old magazine physically extracts early')
                check(any(not x['mag_visible'] and .18<=x['p']<.33 for x in active),'Empty hand retrieves a different magazine')
                check(any(x['mag_visible'] and x['detached'] and .34<x['p']<.6 for x in active),'Fresh magazine is visible before seating')
                held=[x for x in active if x['mag_visible'] and .35<x['p']<.53]
                check(held and max(x['mag_grip_error_cm'] for x in held)<.25,'Tilted fresh magazine stays centered in the actual closed-hand grip')
                check(any(not x['detached'] and x['p']>.67 for x in active),'Fresh magazine seats before the charging operation')
                check(all(x['action_cm']<.01 for x in active if x['p']<.67),'Charging handle stays forward until magazine is seated')
                check(report['peak_action_cm']>6.2,'Charging handle visibly travels rearward')
                check(any(x['action_cm']>.5 and .75<x['p']<.9 for x in active),'Bolt pull occurs after fresh magazine attachment')
                check(any(x['action_cm']<.01 and x['p']>.97 for x in active),'Released charging handle returns fully forward')
                import math
                charging=[x for x in active if .73<x['p']<.94]
                drift=max(math.dist(x['gun_camera_position'],charging[0]['gun_camera_position']) for x in charging)
                turn=max(math.degrees(2*math.acos(min(1,abs(sum(a*b for a,b in zip(x['gun_camera_rotation'],charging[0]['gun_camera_rotation'])))))) for x in charging)
                report['charging_gun_drift_cm']=drift;report['charging_gun_turn_degrees']=turn
                check(drift<.2 and turn<.5,'Rifle stays in its held pose while the hand cycles the charging handle')
                check(not gun.is_reloading() and gun.get_action_travel()==0,'Reload resets all action travel')
                check(gun.get_bullet_count()==gun.get_magazine_size(),'Reload completion replenishes ammunition')
            finish()
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
