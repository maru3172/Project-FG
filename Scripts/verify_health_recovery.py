"""PIE real damage/delay/reset/linear recovery/max-clamp verification."""
import json
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
output=Path(u.Paths.project_saved_dir())/'Codex/HealthRecovery.json'
report={'passed':None,'checks':[],'samples':[],'engine':u.SystemLibrary.get_engine_version()}
old_damage=p.get_editor_property('can_be_damaged');old_hp=p.get_current_health()
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
delay=p.get_editor_property('health_recovery_delay');rate=p.get_editor_property('health_recovery_fraction_per_second')*p.get_max_health()
report.update(delay_seconds=delay,rate_hp_per_second=rate,starting_health=old_hp,max_health=p.get_max_health())
assert old_hp>200
p.disable_input(pc);p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
p.set_editor_property('can_be_damaged',True)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
start=u.GameplayStatics.get_time_seconds(w);stage='first';damage_time=start;second_time=None
baseline_events=p.get_health_damage_events();timeout=time.monotonic()+40;handle=None
u.GameplayStatics.apply_damage(p,100,pc,None,None);first=p.get_current_health();report['first_damage_health']=first


def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg})
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    try:
        # The run ends at full health; protected CurrentHP is not writable
        # through editor reflection. Restore controls even on failed checks.
        p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global stage,damage_time,second_time,second
    try:
        assert time.monotonic()<timeout,'Recovery verification timed out'
        now=u.GameplayStatics.get_time_seconds(w);hp=p.get_current_health()
        report['samples'].append({'t':now-start,'hp':hp,'stage':stage})
        if stage=='first' and now-start<delay*.6:
            check(abs(hp-first)<.01,'No healing before initial damage-free delay')
        elif stage=='first':
            u.GameplayStatics.apply_damage(p,40,pc,None,None);second=p.get_current_health();second_time=damage_time=now;stage='second'
            check(abs(second-(first-40))<.01,'Second real damage is applied')
        elif stage=='second':
            if now-damage_time<delay-.05:check(abs(hp-second)<.01,'New damage resets recovery delay')
            elif now-damage_time>delay+.3:
                expected=min(p.get_max_health(),second+rate*(now-damage_time-delay))
                check(abs(hp-expected)<max(2,rate*dt*2),'Recovery is gradual at configured HP/s after reset delay')
                if hp>=p.get_max_health()-.01:
                    check(hp<=p.get_max_health(),'Recovery clamps to max HP')
                    check(p.get_health_damage_events()==baseline_events+2,'Exactly two damage events observed')
                    finish()
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
