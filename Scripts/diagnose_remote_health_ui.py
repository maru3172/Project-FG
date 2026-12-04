"""Observe actual owning-client health widget after authoritative damage."""
import json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/RegionSession/RemoteHealthUI.json'
report={'passed':None,'diagnostic_only':True};stage='ready';limit=time.monotonic()+30
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    if 'authority' in globals() and 'original_damage' in globals():authority.set_editor_property('can_be_damaged',original_damage)
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,pc,p,authority,deadline,original_damage
    try:
        assert time.monotonic()<limit,'Health UI diagnostic timeout'
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));server=next(w for w in worlds if u.GameplayStatics.get_game_mode(w));world=next(w for w in worlds if w!=server)
            pc=u.GameplayStatics.get_player_controller(world,0);p=u.GameplayStatics.get_player_pawn(world,0)
            if not p or not pc.get_bullet_counter_ui():return
            authority=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if pid(a)==pid(p));original_damage=authority.get_editor_property('can_be_damaged');authority.set_editor_property('can_be_damaged',True)
            report['before_widget']=pc.get_bullet_counter_ui().get_displayed_life_percent();u.GameplayStatics.apply_damage(authority,137,None,None,None)
            authority.set_editor_property('can_be_damaged',False)
            stage='after';deadline=time.monotonic()+1;return
        if time.monotonic()<deadline:return
        if stage=='after':
            report.update(owner_health=p.get_current_health(),authority_health=authority.get_current_health(),expected_percent=p.get_current_health()/p.get_max_health(),widget_percent=pc.get_bullet_counter_ui().get_displayed_life_percent())
            report['feature_requirement_met']=abs(report['expected_percent']-report['widget_percent'])<.001
            if not globals().get('verify_recovery',False):finish();return
            stage='recovery';deadline=time.monotonic()+4;return
        if p.get_current_health()<=report['owner_health']:return
        ui=pc.get_bullet_counter_ui();report.update(recovery_health=p.get_current_health(),recovery_widget=ui.get_displayed_life_percent(),recovery_animation_playing=ui.is_any_animation_playing())
        if abs(report['recovery_widget']-p.get_current_health()/p.get_max_health())>=.005:return
        report['recovery_requirement_met']=not report['recovery_animation_playing'];finish()
    except Exception:finish(traceback.format_exc())
out.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
