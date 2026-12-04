"""Mounted region travel, actual death and respawn in standalone PIE."""
import json,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/HoverBike';report={'passed':None,'checks':[],'network_test':False}
stage='mount';deadline=0;timeout=time.monotonic()+80;handle=None;busy=False;old_pawn=None
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});assert ok,msg
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
        if p:p.enable_input(pc);p.get_hover_bike().force_dismount()
        if pc:pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'Lifecycle.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,busy,old_pawn
    if busy:return
    busy=True
    try:
        assert time.monotonic()<timeout,'Bike lifecycle timeout'
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0);d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
        if not p or not pc or not d:return
        now=u.GameplayStatics.get_time_seconds(w)
        if now<.8 or time.monotonic()<deadline:return
        if stage=='mount':
            check(d.active_region_index==0,'Start in the physical plain region')
            if pc.is_world_map_open():pc.toggle_world_map()
            pc.disable_input(pc);p.disable_input(pc);p.do_move(0,0);p.do_stop_sprinting();p.get_movement_component().stop_movement_immediately()
            p.do_toggle_hover_bike();check(p.get_hover_bike().is_mounted(),'Summon before cross-region travel')
            pc.toggle_world_map();pc.select_map_region(1);stage='arrival';pc.request_world_travel(6);return
        if stage=='arrival':
            if d.active_region_index!=1:return
            pc.disable_input(pc);p.disable_input(pc)
            check(d.get_player_zone(pc)==6,'Mounted travel arrives at the chosen snow spawn in a new UWorld')
            check(not p.get_hover_bike().is_mounted() and not u.GameplayStatics.get_all_actors_of_class(w,u.FGHoverBike),'Previous mounted visual/state does not leak into the new region')
            check(pc.get_view_target()==p,'Destination has the normal player camera')
            if pc.is_world_map_open():pc.toggle_world_map()
            p.do_toggle_hover_bike();check(p.get_hover_bike().is_mounted(),'Bike can be summoned again in the destination')
            old_pawn=p;stage='death';deadline=time.monotonic()+.5;return
        if stage=='death':
            p.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(p,p.get_max_health()+100,pc,None,None)
            check(p.get_current_health()<=0 and not p.get_hover_bike().is_mounted(),'Actual lethal damage dismounts the rider immediately')
            stage='respawn';deadline=time.monotonic()+.6;return
        if stage=='respawn':
            check(not u.GameplayStatics.get_all_actors_of_class(w,u.FGHoverBike),'Death removes the visual after camera blend')
            stage='wait_respawn'
        if stage=='wait_respawn':
            if p==old_pawn or p.get_current_health()<=0:return
            check(p.get_current_health()==p.get_max_health() and pc.get_view_target()==p,'Respawn restores full health and normal camera on a new player pawn')
            check(not p.get_hover_bike().is_mounted() and not p.get_current_weapon().get_editor_property('hidden'),'Respawn starts on foot with a visible usable weapon')
            finish()
    except Exception:finish(traceback.format_exc())
    finally:busy=False
(folder/'Lifecycle.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
