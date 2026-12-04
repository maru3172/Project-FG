"""Standalone real OpenLevel round trip must retain clock and completion guard."""
import json,time,traceback,math
from pathlib import Path
import unreal as u
output=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent/ScheduleTravel.json'
report={'passed':None,'checks':[],'fixture':'Standalone regional OpenLevel round trip, region activity sequence2000; native E; NPC kills via damage fixtures'}
stage='ready';deadline=0;limit=time.monotonic()+110;handle=None;object_index=0
def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def living(w):return [a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC) if a.actor_has_tag('ActivityEnemy') and a.current_hp>0]
def ground(w,v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(w,u.Character))+list(u.GameplayStatics.get_all_actors_of_class(w,u.FGActivityObjective))+list(u.GameplayStatics.get_all_actors_of_class(w,u.FGRegionalActivity))
    hit=u.SystemLibrary.line_trace_single(w,v+u.Vector(0,0,300),v-u.Vector(0,0,900),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def aim(w,p,pc,target):
    p.set_actor_location(ground(w,target.get_actor_location()+u.Vector(-220,0,0)),False,True);p.get_movement_component().stop_movement_immediately()
    pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),target.get_actor_location()))
def travel(pc,zone):
    if not pc.is_world_map_open():pc.toggle_world_map()
    pc.request_world_travel(zone)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    save()
def tick(dt):
    global stage,deadline,site,object_index
    try:
        now=time.monotonic();assert now<limit,'Schedule transfer timeout'
        if now<deadline:return
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
        if not d or not p or not pc or p.get_weapon_count()!=3:return
        if stage=='ready':
            check(p.has_authority() and p.is_locally_controlled(),'Standalone source is locally controlled and authoritative')
            sites=[a for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGRegionalActivity) if a.zone_index==0 and not a.get_editor_property('bPublic')]
            if not sites:return
            site=sites[0];d.set_editor_property('PublicEvents',[])
            ev=u.FGPublicEvent();ev.set_editor_property('region_index',0);ev.set_editor_property('zone_index',0);ev.set_editor_property('sequence',2000);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+180);d.set_editor_property('RegionalActivities',[ev])
            # A full region-array is needed by the normal session restore contract.
            others=[]
            for r in [1,2]:
                other=u.FGPublicEvent();other.set_editor_property('region_index',r);other.set_editor_property('zone_index',d.get_rotation_zone(r,0));other.set_editor_property('start_time',d.get_world_time()+300);other.set_editor_property('end_time',d.get_world_time()+480);others.append(other)
            d.set_editor_property('RegionalActivities',[ev]+others)
            for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            p.set_editor_property('can_be_damaged',False);aim(w,p,pc,site);d.refresh_membership();stage='start';deadline=now+.7;return
        if stage=='start':pc.request_activity_interaction();stage='guards';deadline=now+.8;return
        if stage=='guards':
            check(site.state==u.FGActivityState.COMBAT,'Native E starts the scheduled regional window before transfer')
            for a in living(w):u.GameplayStatics.apply_damage(a,10000,pc,p,None)
            stage='objectives';deadline=now+.6;return
        if stage=='objectives':
            check(site.state==u.FGActivityState.OBJECTIVES and len(site.objectives)==3,'Real regional objectives exist before round trip')
            stage='next_object';return
        if stage=='next_object':
            if object_index==3:stage='counterattack';deadline=now+.5;return
            aim(w,p,pc,site.objectives[object_index]);stage='use_object';deadline=now+.5;return
        if stage=='use_object':pc.request_activity_interaction();stage='object_result';deadline=now+.6;return
        if stage=='object_result':
            check(site.completed_objectives==object_index+1,'Native E resolves the recovery objective before travel')
            object_index+=1;stage='next_object';return
        if stage=='counterattack':
            check(site.state==u.FGActivityState.COUNTERATTACK,'Counterattack is active before completion')
            for a in living(w):u.GameplayStatics.apply_damage(a,10000,pc,p,None)
            stage='completed';deadline=now+.6;return
        if stage=='completed':
            check(site.state==u.FGActivityState.COMPLETED,'Activity genuinely completes before region exit')
            travel(pc,4);stage='destination';return
        if stage=='destination':
            if d.active_region_index!=1:return
            e=next(e for e in d.get_editor_property('RegionalActivities') if e.region_index==0)
            check(e.sequence==2000 and e.zone_index==0,'Actual regional load preserves the original rotation sequence and zone')
            travel(pc,0);stage='return';return
        if stage=='return':
            if d.active_region_index!=0:return
            sites=[a for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGRegionalActivity) if a.zone_index==0 and not a.get_editor_property('bPublic')]
            if not sites:return
            site=sites[0]
            if site.sequence!=2000:return
            check(site.state==u.FGActivityState.COMPLETED,'Session completion guard survives actual exit and return')
            aim(w,p,pc,site);stage='replay';deadline=now+.6;return
        if stage=='replay':pc.request_activity_interaction();stage='replay_result';deadline=now+.6;return
        if stage=='replay_result':
            check(site.state==u.FGActivityState.COMPLETED and not living(w),'Returning to the same window cannot replay the completed activity')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick);u._fg_regional_check={'finish':finish,'output':str(output)}
