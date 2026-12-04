"""Primary-view terrain/activity/objectives and regional-map visual fixtures."""
import json,time,traceback
from pathlib import Path
import unreal as u

folder=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent'
server=next(w for w in u.EditorLevelLibrary.get_pie_worlds(True) if u.GameplayStatics.get_game_mode(w))
d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);r=d.active_region_index
p=u.GameplayStatics.get_player_pawn(server,0);pc=u.GameplayStatics.get_player_controller(server,0)
report={'passed':None,'region':r,'images':[],'fixture':'Primary viewport; existing real terrain; invulnerable camera player; guard kills via authoritative damage; no maps saved'}
output=folder/f'VisualRegion{r+1}_Final.json';stage='ready';deadline=0;limit=time.monotonic()+35
def ground(v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGActivityObjective))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity))
    hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,300),v-u.Vector(0,0,900),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def place(target,offset):
    p.set_actor_location(ground(target.get_actor_location()+offset),False,True);p.get_movement_component().stop_movement_immediately();d.refresh_membership()
    pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),target.get_actor_location()))
def capture(name):
    u.SystemLibrary.execute_console_command(server,'shot filename='+str(folder/name)+' -nosuffix',pc);report['images'].append(name)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    if pc.is_world_map_open():pc.toggle_world_map()
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,site
    try:
        now=time.monotonic();assert now<limit,'Visual fixture timeout'
        if now<deadline:return
        if stage=='ready':
            d.set_editor_property('public_events',[])
            site=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if not a.get_editor_property('bPublic') and a.phase_index==0)
            ev=u.FGPublicEvent();ev.set_editor_property('region_index',r);ev.set_editor_property('zone_index',site.zone_index);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+180);ev.set_editor_property('sequence',9001);d.set_editor_property('RegionalActivities',[ev])
            site.set_editor_property('ActivitySeconds',150);p.set_editor_property('can_be_damaged',False);p.disable_input(pc)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            place(site,u.Vector(-220,0,0));stage='start';deadline=now+.8;return
        if stage=='start':pc.request_activity_interaction();stage='clear';deadline=now+.8;return
        if stage=='clear':
            assert site.state==u.FGActivityState.COMBAT
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterNPC):
                if a.actor_has_tag('ActivityEnemy') and a.current_hp>0 and a.get_editor_property('WorldZoneIndex')==site.zone_index and a.get_editor_property('WorldPhaseIndex')==0:u.GameplayStatics.apply_damage(a,10000,pc,p,None)
            stage='objectives';deadline=now+.8;return
        if stage=='objectives':
            assert site.state==u.FGActivityState.OBJECTIVES and len(site.objectives)==3
            target=site.objectives[0];place(target,u.Vector(-650,-250,0));stage='view';deadline=now+1;return
        if stage=='view':
            capture(f'Region{r+1}_Activity_Final.png');stage='open_map';deadline=now+.7;return
        if stage=='open_map':pc.toggle_world_map();stage='map';deadline=now+.7;return
        if stage=='map':capture(f'Region{r+1}_ActivityMap_Final.png');stage='done';deadline=now+.7;return
        finish()
    except Exception:finish(traceback.format_exc())
handle=u.register_slate_post_tick_callback(tick);u._fg_regional_check={'finish':finish,'output':str(output)}
