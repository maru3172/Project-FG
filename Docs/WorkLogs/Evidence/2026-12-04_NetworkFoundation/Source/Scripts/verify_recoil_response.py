"""Actual PIE shots: aim climb, camera-relative kick and stationary settling.
Optional globals: output_name, record_only. No gameplay implementation is mocked.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc and 'Lvl_GunFeel' in w.get_path_name()
original_slot=p.get_equipped_weapon_slot();rotation=pc.get_control_rotation()
original_damage=p.get_editor_property('can_be_damaged');old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
old_look=pc.is_look_input_ignored()
if not old_look:pc.set_ignore_look_input(True)
p.disable_input(pc);p.set_editor_property('can_be_damaged',False)
p.do_stop_aiming();p.do_stop_sprinting();p.do_stop_firing();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
report={'passed':None,'record_only':globals().get('record_only',False),'cases':[],'checks':[],
        'camera_scale':p.get_editor_property('camera_recoil_scale'),'feedback_intensity':p.get_editor_property('feedback_intensity'),'use_ads':globals().get('use_ads',False)}
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','RecoilResponse.json')
output.write_text(json.dumps(report),encoding='utf-8')
index=-1;stage='setup';deadline=0;timeout=time.monotonic()+60;handle=None


def angle(a,b):return math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))))))


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=None if report['record_only'] and not error else not error and all(x['passed'] for x in report['checks'])
    try:
        p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
        p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(original_slot);pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged',original_damage);p.enable_input(pc)
        if not old_look:pc.set_ignore_look_input(False)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')


def pose(now):
    camera=p.get_component_by_class(u.CameraComponent);g=p.get_current_weapon();eye=camera.get_world_transform()
    t=u.MathLibrary.make_relative_transform(g.get_first_person_mesh().get_world_transform(),eye)
    return {'t':now-start,'stage':stage,'p':t.translation.to_tuple(),'q':t.rotation.to_tuple(),
            'control_pitch':pc.get_control_rotation().pitch,'control_yaw':pc.get_control_rotation().yaw,'ammo':g.get_bullet_count(),
            'camera_world_pitch':camera.get_world_rotation().pitch,
            'camera_fov':camera.get_editor_property('field_of_view'),
            'camera_forward':camera.get_forward_vector().to_tuple(),
            'camera_local':camera.get_editor_property('relative_location').to_tuple()}


def begin(now):
    global index,stage,deadline
    index+=1
    if index==3:finish();return
    p.do_stop_firing();pc.set_control_rotation(u.Rotator());p.do_equip_weapon_slot(index)
    stage='equip';deadline=now+1.2
    report['cases'].append({'slot':index,'samples':[]})


def tick(dt):
    global stage,deadline,start,manual_shots,shot_gap
    try:
        assert time.monotonic()<timeout,'Recoil capture timeout'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage=='setup':begin(now);return
        case=report['cases'][-1];gun=p.get_current_weapon()
        if stage in ['fire','recover']:case['samples'].append(pose(now))
        if now<deadline:return
        if stage=='equip':
            assert not p.is_switching_weapons()
            if gun.get_bullet_count()<gun.get_magazine_size():
                p.do_reload();deadline=now+gun.get_editor_property('reload_duration')+.8;return
            if globals().get('use_ads',False) and p.get_component_by_class(u.CameraComponent).get_editor_property('field_of_view')>65.1:
                p.do_start_aiming();deadline=now+.6;return
            start=now;case['rest']=pose(now);case['start_ammo']=gun.get_bullet_count();case['start_pitch']=pc.get_control_rotation().pitch
            p.do_start_firing();manual_shots=1
            if index==0:deadline=now+.7
            else:
                p.do_stop_firing();shot_gap=max(.25,gun.get_editor_property('refire_rate'))+.12;deadline=now+shot_gap
            stage='fire'
        elif stage=='fire':
            if index>0 and manual_shots<3:
                p.do_start_firing();p.do_stop_firing();manual_shots+=1;deadline=now+shot_gap;return
            p.do_stop_firing();case['rounds_fired']=case['start_ammo']-gun.get_bullet_count()
            case['net_pitch']=pc.get_control_rotation().pitch-case['start_pitch'];stage='recover';deadline=now+1.6
        else:
            s=case['samples'];tail=[x for x in s if x['stage']=='recover' and x['t']>s[-1]['t']-.5];rest=case['rest']
            metrics={'aim_pitch_per_round':case['net_pitch']/max(1,case['rounds_fired']),
                     'max_absolute_yaw_step_degrees':max(abs((b['control_yaw']-a['control_yaw']+180)%360-180) for a,b in zip([rest]+s,s)),
                     'yaw_span_degrees':max(x['control_yaw'] for x in [rest]+s)-min(x['control_yaw'] for x in [rest]+s),
                     'settled_yaw_drift_degrees':max(x['control_yaw'] for x in tail)-min(x['control_yaw'] for x in tail),
                     'retained_camera_pitch':s[-1]['camera_world_pitch']-rest['camera_world_pitch'],
                     'retained_control_pitch':s[-1]['control_pitch']-rest['control_pitch'],
                     'max_visual_angle':max(angle(x['q'],rest['q']) for x in s),
                     'max_backward_cm':max(rest['p'][0]-x['p'][0] for x in s),
                     'settled_position_error_cm':math.dist(s[-1]['p'],rest['p']),
                     'tail_depth_range_cm':max(x['p'][0] for x in tail)-min(x['p'][0] for x in tail),
                     'camera_local_drift_cm':max(math.dist(x['camera_local'],rest['camera_local']) for x in s)}
            case['metrics']=metrics
            for ok,msg in [(case['rounds_fired']>=3,'Actual shots consume ammunition'),
                           (.05<=metrics['aim_pitch_per_round']<1,'Aim climbs a visible but bounded amount per shot'),
                           (metrics['retained_camera_pitch']>.1 and abs(metrics['retained_camera_pitch']-metrics['retained_control_pitch'])<.08,'Actual camera aim stays raised after the presentation spring settles'),
                           (metrics['max_visual_angle']<6 and metrics['max_backward_cm']<6,'Presentation kick stays bounded'),
                           (metrics['settled_position_error_cm']<.05 and metrics['tail_depth_range_cm']<.02,'Stationary weapon settles without recurring depth oscillation'),
                           (metrics['camera_local_drift_cm']<.001,'No positional camera bob added')]:
                report['checks'].append({'passed':bool(ok),'slot':index,'message':msg})
            if globals().get('check_lateral_recoil',False):
                for ok,msg in [(.02<metrics['max_absolute_yaw_step_degrees']<.09,'Small lateral aim kick accompanies firing'),(metrics['settled_yaw_drift_degrees']<.001,'Lateral aim does not keep shaking after firing stops')]:
                    report['checks'].append({'passed':bool(ok),'slot':index,'message':msg})
            begin(now)
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
