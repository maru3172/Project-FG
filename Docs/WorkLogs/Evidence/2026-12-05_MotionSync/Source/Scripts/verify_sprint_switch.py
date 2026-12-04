"""Actual held-sprint weapon changes, compared with each weapon's run pose."""
import json,math,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert 'Lvl_GunFeel' in w.get_path_name()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
m=p.get_movement_component();camera=p.get_component_by_class(u.CameraComponent)
origin=p.get_actor_location();rotation=pc.get_control_rotation();slot=p.get_equipped_weapon_slot();damage=p.get_editor_property('can_be_damaged')
folder=Path(u.Paths.project_saved_dir())/'Codex/Followup';folder.mkdir(parents=True,exist_ok=True)
report={'passed':None,'checks':[],'samples':[],'references':{},'cases':[]}
p.disable_input(pc);pc.disable_input(pc);p.set_editor_property('can_be_damaged',False)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
stage='reference_setup';index=0;deadline=0;handle=None;timeout=time.monotonic()+55
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg,'case':index});assert ok,msg
def angle(a,b):return math.degrees(2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))))))
def place():
    m.stop_movement_immediately();p.set_actor_location(u.Vector(-350,-650,110),False,True);pc.set_control_rotation(u.Rotator())
def sample(now):
    gun=p.get_current_weapon();eye=camera.get_world_transform()
    pose=u.MathLibrary.make_relative_transform(gun.get_first_person_mesh().get_world_transform(),eye)
    return {'t':now,'stage':stage,'case':index,'slot':p.get_equipped_weapon_slot(),'switching':p.is_switching_weapons(),
            'sprinting':p.is_sprinting(),'speed':math.hypot(p.get_velocity().x,p.get_velocity().y),
            'limit':m.get_editor_property('max_walk_speed'),'p':pose.translation.to_tuple(),'q':pose.rotation.to_tuple(),
            'camera_relative':camera.get_editor_property('relative_location').to_tuple()}
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    if error:report['error']=error
    try:
        p.do_stop_sprinting();p.do_move(0,0);m.stop_movement_immediately();p.set_actor_location(origin,False,True)
        pc.set_control_rotation(rotation);p.do_equip_weapon_slot(slot);p.set_editor_property('can_be_damaged',damage);p.enable_input(pc);pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'SprintSwitch.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,index,deadline,start,selected
    try:
        assert time.monotonic()<timeout,'Sprint switch timeout'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage in ['reference_run','source_run','switch','settled','release']:
            p.do_move(0,1);report['samples'].append(sample(now))
        if now<deadline:return
        if stage=='reference_setup':
            p.do_stop_sprinting();p.do_move(0,0);place();p.do_equip_weapon_slot(index);stage='reference_equip';deadline=now+1.1;return
        if stage=='reference_equip':
            p.do_start_sprinting();stage='reference_run';deadline=now+1.2;return
        if stage=='reference_run':
            report['references'][str(index)]=sample(now);index+=1
            if index<3:stage='reference_setup';return
            index=0;stage='source_setup';return
        if stage=='source_setup':
            p.do_stop_sprinting();p.do_move(0,0);place();p.do_equip_weapon_slot(index);stage='source_equip';deadline=now+1.1;return
        if stage=='source_equip':
            p.do_start_sprinting();stage='source_run';deadline=now+1.2;return
        if stage=='source_run':
            selected=(index+1)%3;start=now;p.do_equip_weapon_slot(selected);check(p.is_sprinting(),'Held sprint remains true immediately after selecting a different weapon')
            stage='switch';deadline=now+.01;return
        if stage=='switch':
            if p.is_switching_weapons():
                check(now-start<2,'Actual stow and draw finish');deadline=now+.01;return
            check(p.get_equipped_weapon_slot()==selected,'The requested new weapon is equipped')
            stage='settled';deadline=now+.4;return
        if stage=='settled':
            frames=[s for s in report['samples'] if s['case']==index and s['stage'] in ['switch','settled']]
            check(frames and all(s['sprinting'] for s in frames),'Sprint state stays active throughout stow, draw and settled run')
            check(all(abs(s['limit']-900)<.1 and s['speed']>880 for s in frames),'Actual sprint speed is maintained through the weapon change')
            final=sample(now);reference=report['references'][str(selected)];difference=angle(final['q'],reference['q'])
            check(difference<6,'New weapon returns directly to its own running orientation')
            check(all(math.dist(s['camera_relative'],reference['camera_relative'])<.001 for s in frames),'Switch adds no camera-position shake')
            report['cases'].append({'from':index,'to':selected,'switch_seconds':frames[-1]['t']-start,'settled_angle_to_reference_degrees':difference,'minimum_speed_cm_s':min(s['speed'] for s in frames)})
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/f'SprintSwitch_{index}_{selected}.png')+' -nosuffix',pc)
            p.do_stop_sprinting();stage='release';deadline=now+.7;return
        if stage=='release':
            check(not p.is_sprinting(),'Releasing Shift exits the carried sprint normally');index+=1
            if index==3:finish();return
            stage='source_setup'
    except Exception:finish(traceback.format_exc())
(folder/'SprintSwitch.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
