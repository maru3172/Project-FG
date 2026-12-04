"""Standalone OpenLevel keeps the same snapshot contract without the service."""
import json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/RegionSession'/globals().get('output_name','StandaloneTravel.json')
report={'passed':None,'checks':[]};stage='ready';deadline=0;limit=time.monotonic()+50
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});assert ok,msg
def ammo(w,p):return {g.get_class().get_path_name():g.get_bullet_count() for g in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterWeapon) if g.get_owner()==p}
def press(p,f):u.SystemLibrary.set_timer(p,f,.01,False)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,snapshot,health,identity
    try:
        now=time.monotonic();assert now<limit,'Standalone state timeout'
        if now<deadline:return
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0);d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
        if not p or not pc or not d or p.get_weapon_count()!=3:return
        if stage=='ready':
            check(p.has_authority() and p.is_locally_controlled(),'Actual standalone pawn is both locally controlled and authoritative')
            p.set_editor_property('can_be_damaged',False);press(p,'DoStartFiring');stage='fire';deadline=now+.3;return
        if stage=='fire':press(p,'DoStopFiring');press(p,'SelectSecondWeapon');stage='equip';deadline=now+1.2;return
        if stage=='equip':
            if p.get_equipped_weapon_slot()!=1 or p.is_switching_weapons():return
            snapshot=ammo(w,p);p.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(p,p.get_current_health()-float(globals().get('target_health',281)),None,None,None);health=p.get_current_health();identity=tuple(pc.session_player_id.get_editor_property(k) for k in ['a','b','c','d'])
            if not pc.is_world_map_open():pc.toggle_world_map()
            pc.request_world_travel(6);stage='arrival';return
        if stage=='arrival':
            if d.active_region_index!=1 or d.get_player_zone(pc)!=6:return
            report.update(expected_health=health,arrival_health=p.get_current_health())
            check(abs(p.get_current_health()-health)<.01,'Standalone OpenLevel preserves damaged health')
            check(ammo(w,p)==snapshot and p.get_equipped_weapon_slot()==1,'Standalone preserves all clip counts and non-default selected weapon')
            check(tuple(pc.session_player_id.get_editor_property(k) for k in ['a','b','c','d'])==identity,'Standalone preserves session identity through the new controller')
            ui=pc.get_bullet_counter_ui();check(ui and abs(ui.get_displayed_life_percent()-health/p.get_max_health())<.001,'Standalone destination initializes the visible health gauge correctly')
            check(not ui.is_any_animation_playing(),'Standalone arrival triggers no artificial damage animation')
            report.update(health=health,ammo=snapshot,slot=1);finish()
    except Exception:finish(traceback.format_exc())
out.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
