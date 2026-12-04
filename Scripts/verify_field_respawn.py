"""Real on-foot deaths in three patrol zones and three dedicated zones."""
import json,math,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/HoverBike'
report={'passed':None,'checks':[],'cases':[],'network_test':False}
index=0;stage='enter';deadline=0;handle=None;busy=False;timeout=time.monotonic()+150;old_pawn=None
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg,'case':index});assert ok,msg
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();pc=u.GameplayStatics.get_player_controller(w,0);p=u.GameplayStatics.get_player_pawn(w,0)
        if p:p.enable_input(pc)
        if pc:pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'FieldRespawn.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,index,deadline,busy,old_pawn,expected,death_time
    if busy:return
    busy=True
    try:
        assert time.monotonic()<timeout,'Field respawn verification timeout'
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0);p=u.GameplayStatics.get_player_pawn(w,0);d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
        if not p or not pc or not d or u.GameplayStatics.get_time_seconds(w)<.8:return
        r=index//2;raid=index%2;zone=r*4+2
        if d.active_region_index!=r:
            if stage!='travel':
                if not pc.is_world_map_open():pc.toggle_world_map()
                pc.select_map_region(r);stage='travel';pc.request_world_travel(zone)
            return
        if time.monotonic()<deadline:return
        pc.disable_input(pc);p.disable_input(pc)
        if pc.is_world_map_open():pc.toggle_world_map()
        if stage in ['enter','travel']:
            p.do_stop_sprinting();p.do_stop_firing();p.do_stop_aiming();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
            if raid:
                site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0];center=site.get_actor_location()+u.Vector(1500,700,0)
                actors=list(u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC))+[p]
                hit=u.SystemLibrary.line_trace_single(w,center+u.Vector(0,0,4000),center-u.Vector(0,0,4000),u.TraceTypeQuery.ECC_VISIBILITY,True,actors,u.DrawDebugTrace.NONE,True);assert hit
                p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,99),False,True)
                expected=next(i for i in d.zones[12+r].neighbors if not d.zones[i].dedicated_raid_zone)
            else:check(d.travel_to_spawn(pc,zone),'Travel to an explicit non-default patrol spawn');expected=zone
            stage='kill';deadline=time.monotonic()+.5;return
        if stage=='kill':
            check(d.get_player_zone(pc)==(12+r if raid else zone),'Actual zone membership matches the death location')
            old_pawn=p;p.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(p,p.get_max_health()+100,pc,None,None)
            check(p.get_current_health()<=0,'Actual lethal damage kills the on-foot player');death_time=time.monotonic();stage='respawn';deadline=death_time+.6;return
        if stage=='respawn':
            if p==old_pawn or p.get_current_health()<=0:return
            stage='settle';deadline=time.monotonic()+.6;return
        check(d.get_player_zone(pc)==expected,'Respawn belongs to the intended patrol spawn, including raid exit fallback')
        distance=math.dist(p.get_actor_location().to_tuple()[:2],d.zones[expected].spawn_location.to_tuple()[:2])
        check(distance<150,'Respawn is physically within 1.5m of the intended spawn')
        check(p.get_current_health()==p.get_max_health() and pc.get_view_target()==p and not p.get_current_weapon().get_editor_property('hidden'),'New pawn has full HP, normal camera and visible weapon')
        report['cases'].append({'region':r,'dedicated_raid_death':bool(raid),'expected_spawn_zone':expected,'spawn_error_xy_cm':distance,'observed_death_to_restored_seconds':time.monotonic()-death_time})
        index+=1
        if index==6:finish();return
        stage='enter';deadline=0
    except Exception:finish(traceback.format_exc())
    finally:busy=False
(folder/'FieldRespawn.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
