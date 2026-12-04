"""PIE actual bore roll: magazine cant ends before bolt/slide operation."""
import json
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
slot=p.get_equipped_weapon_slot();rotation=pc.get_control_rotation();old_damage=p.get_editor_property('can_be_damaged')
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
output=Path(u.Paths.project_saved_dir())/'Codex/MagazineTilt.json';report={'passed':None,'checks':[],'cases':[]}
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_move(0,0);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.get_movement_component().stop_movement_immediately()
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
index=-1;stage='next';deadline=0;handle=None;timeout=time.monotonic()+25


def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg,'slot':index})
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    try:
        p.do_stop_firing();p.do_stop_aiming();p.do_equip_weapon_slot(slot);pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global stage,deadline,index
    try:
        assert time.monotonic()<timeout,'Magazine tilt check timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage=='reload':
            g=p.get_current_weapon();eye=p.get_component_by_class(u.CameraComponent).get_world_transform()
            muzzle=g.get_first_person_mesh().get_socket_transform(g.get_editor_property('muzzle_socket_name'))
            rotation=u.MathLibrary.make_relative_transform(muzzle,eye).rotation.rotator()
            report['cases'][-1]['samples'].append({'progress':g.get_reload_progress(),'reloading':g.is_reloading(),'roll':rotation.roll,'pitch':rotation.pitch,'action':g.get_action_travel()})
        if now<deadline:return
        if stage=='next':
            index+=1
            if index==2:finish();return
            p.do_equip_weapon_slot(index);pc.set_control_rotation(u.Rotator());report['cases'].append({'slot':index,'samples':[]});stage='equip';deadline=now+1.1
        elif stage=='equip':
            p.do_start_firing();p.do_stop_firing();stage='shot';deadline=now+.3
        elif stage=='shot':
            p.do_reload();stage='reload';deadline=now+p.get_current_weapon().get_editor_property('reload_duration')+.3
        else:
            samples=[s for s in report['cases'][-1]['samples'] if s['reloading']]
            tilted=[s for s in samples if .14<s['progress']<.6]
            action=[s for s in samples if s['action']>.3 and s['progress']>.74]
            check(tilted and all(6.5<s['roll']<7.5 for s in tilted),'Rifle/pistol magazine exchange has a slight rightward bore roll')
            check(action and max(abs(s['roll']) for s in action)<.5,'Receiver is level during actual bolt/slide travel')
            check(not p.get_current_weapon().is_reloading() and abs(report['cases'][-1]['samples'][-1]['roll'])<.5,'Completion restores normal bore roll')
            stage='next';deadline=now+.2
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
