"""Actual damage, natural regeneration, displayed life bar and animation state."""
import json,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
ui=pc.get_bullet_counter_ui();assert ui
folder=Path(u.Paths.project_saved_dir())/'Codex/Followup';folder.mkdir(parents=True,exist_ok=True)
report={'passed':None,'checks':[],'samples':[],'initial_health':p.get_current_health()}
assert p.get_current_health()>180
old_damage=p.get_editor_property('can_be_damaged');old_open=pc.is_world_map_open()
if old_open:pc.toggle_world_map()
p.disable_input(pc);pc.disable_input(pc);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0)
p.get_movement_component().stop_movement_immediately();p.set_editor_property('can_be_damaged',True)
start=u.GameplayStatics.get_time_seconds(w);timeout=time.monotonic()+30;handle=None
u.GameplayStatics.apply_damage(p,60,pc,None,None)
after=p.get_current_health();delay=p.get_editor_property('health_recovery_delay')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});assert ok,msg
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    if error:report['error']=error
    try:
        p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc);pc.enable_input(pc)
        if old_open:pc.toggle_world_map()
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'RecoveryUI.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    try:
        assert time.monotonic()<timeout,'Recovery UI timeout'
        now=u.GameplayStatics.get_time_seconds(w)-start;hp=p.get_current_health();gauge=ui.get_displayed_life_percent()
        report['samples'].append({'t':now,'hp':hp,'gauge':gauge,'animation':ui.is_any_animation_playing()})
        if now>delay+.15 and hp>after+.1:
            check(abs(gauge-hp/p.get_max_health())<.002,'Natural recovery updates the actual displayed health gauge')
            check(not ui.is_any_animation_playing(),'Recovery does not restart a widget animation')
        if hp>=p.get_max_health()-.01 and now>delay+.2:
            healed=[s for s in report['samples'] if s['t']>delay+.15 and s['hp']>after+.1]
            check(len(healed)>=3,'Actual natural healing has multiple observed gauge samples')
            check(all(b['gauge']>=a['gauge'] for a,b in zip(healed,healed[1:])),'Recovery gauge rises monotonically')
            finish()
    except Exception:finish(traceback.format_exc())
(folder/'RecoveryUI.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
