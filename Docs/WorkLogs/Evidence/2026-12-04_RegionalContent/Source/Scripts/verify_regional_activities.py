"""Real regional PIE worlds, native E RPC, objective shots and all encounter paths.

NPC kills after the shot control use authoritative damage fixtures. This verifies
state/placement/network contracts, not encounter balance or subjective fun.
"""
import json,time,math,traceback
from pathlib import Path
import unreal as u

folder=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent';folder.mkdir(parents=True,exist_ok=True)
region=int(globals().get('region_index',0));output=folder/globals().get('output_name',f'Region{region+1}.json')
report={'passed':None,'region':region,'checks':[],'placements':[],'encounters':[],
        'fixture':'Real regional level; three PIE worlds; active scheduled window injected per location; public kind explicitly selected for coverage (random scheduler checked separately); invulnerable players; camps/raid site ticks disabled; damage fixtures except shot controls; public signal 2s; no balance claim'}
stage='ready';deadline=0;ready_limit=time.monotonic()+45;limit=time.monotonic()+500;handle=None;case_index=0;cases=[];shot_done=False;relay_interrupt_done=False

def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def press(p,f):u.SystemLibrary.set_timer(p,f,.01,False)
def npcs(site):return [a for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterNPC) if a.actor_has_tag('ActivityEnemy') and a.get_editor_property('WorldZoneIndex')==site.zone_index and a.get_editor_property('WorldPhaseIndex')==site.phase_index and a.current_hp>0 and math.dist(a.get_actor_location().to_tuple()[:2],site.get_actor_location().to_tuple()[:2])<4200]
def freeze(site):
    for a in npcs(site):
        if a.get_controller():a.get_controller().set_actor_tick_enabled(False)
        a.set_actor_tick_enabled(False);a.get_movement_component().disable_movement()
def kill(site):
    for a in npcs(site):u.GameplayStatics.apply_damage(a,10000,player.get_controller(),player,None)
def ground(v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGActivityObjective))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity))
    hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,300),v-u.Vector(0,0,900),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    if not hit:hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,1000),v-u.Vector(0,0,2000),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit,'No terrain under fixture';return hit.to_tuple()[4]+u.Vector(0,0,100)
def place(p,point):p.set_actor_location(ground(point),False,True);p.get_movement_component().stop_movement_immediately()
def aim(target,distance=220):
    place(player,target.get_actor_location()+u.Vector(-distance,0,0));d.refresh_membership()
    eye=player.get_component_by_class(u.CameraComponent).get_world_location()
    client_pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,target.get_actor_location()))
    # The server-side view is a fixture only for the authoritative player.
    if client_player==player:player.get_controller().set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,target.get_actor_location()))
def event(sequence,seconds=90,public=True,zone=None,kind=None):
    ev=u.FGPublicEvent();ev.set_editor_property('region_index',region);ev.set_editor_property('zone_index',public_zone)
    if zone is not None:ev.set_editor_property('zone_index',zone)
    ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+seconds);ev.set_editor_property('sequence',sequence)
    if kind is not None:ev.set_editor_property('ActivityKind',kind)
    ev.set_editor_property('bActivitySelected',True)
    d.set_editor_property('public_events' if public else 'RegionalActivities',[ev])
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        press(client_player,'DoStopFiring')
        for w in worlds:
            pc=u.GameplayStatics.get_player_controller(w,0);p=u.GameplayStatics.get_player_pawn(w,0)
            if pc:pc.enable_input(pc)
            if p:p.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    save()

def tick(dt):
    global stage,deadline,server,worlds,d,players,player,client_player,client_pc,base_sites,cases,case_index,site,object_index,target,shot_before,shot_done,relay_interrupt_done,public_zone,finish_case,timeout_site
    try:
        now=time.monotonic();assert now<limit,'Regional activity runtime timeout'
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            if len(servers)!=1:return
            server=servers[0];d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector)
            if not d or d.active_region_index!=region:return
            players=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            if not players or any(p.get_weapon_count()!=3 for p in players):return
            base_sites=[a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.phase_index==0]
            if len(base_sites)!=8:
                assert now<ready_limit,f'Only {len(base_sites)}/8 base activity anchors were created';return
            report['worlds']=[w.get_path_name() for w in worlds]
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            for p in players:p.set_editor_property('can_be_damaged',False)
            for w in worlds:
                pc=u.GameplayStatics.get_player_controller(w,0);p=u.GameplayStatics.get_player_pawn(w,0)
                if pc:pc.disable_input(pc)
                if p:p.disable_input(pc)
            for a in base_sites:
                zone=d.zones[a.zone_index];pos=a.get_actor_location();safe=min(math.dist(pos.to_tuple()[:2],z.spawn_location.to_tuple()[:2]) for z in d.zones if z.region_index==region and not z.get_editor_property('bDedicatedRaidZone'))
                report['placements'].append({'zone':a.zone_index,'public':a.get_editor_property('bPublic'),'position':pos.to_tuple(),'spawn_clearance_cm':safe})
                check(d.find_zone_at_location(pos)==a.zone_index and safe>=8499,'Activity anchor is on its ordinary zone and outside arrival safety radius')
                a.set_editor_property('FailureCooldown',.8);a.set_editor_property('SignalSeconds',2)
            check(len([a for a in base_sites if not a.get_editor_property('bPublic')])==4,'Four ordinary zones each have a regional activity and separate public site')
            # Silence the automatic clock while verifying the always-available activities.
            d.set_editor_property('public_events',[])
            cases=sorted([a for a in base_sites if not a.get_editor_property('bPublic')],key=lambda a:a.zone_index)
            player=next((p for p in players if not p.is_locally_controlled()),players[0])
            player_id=player.get_editor_property('player_state').get_editor_property('player_id')
            client_world=next(w for w in worlds if (p:=u.GameplayStatics.get_player_pawn(w,0)) and p.is_locally_controlled() and p.get_editor_property('player_state').get_editor_property('player_id')==player_id)
            client_player=u.GameplayStatics.get_player_pawn(client_world,0);client_pc=u.GameplayStatics.get_player_controller(client_world,0)
            check(client_player!=player if len(worlds)>1 else True,'Interaction control uses a real remote owning pawn in network PIE')
            stage='next';return
        if stage=='next':
            if case_index==4 and len(cases)==4:
                public_zone=cases[0].zone_index;pub=next(a for a in base_sites if a.get_editor_property('bPublic') and a.zone_index==public_zone)
                other=sorted([a for a in base_sites if a.get_editor_property('bPublic') and a.zone_index!=public_zone],key=lambda a:a.zone_index)
                cases.extend([pub,pub,pub]+other);stage='next';return
            if case_index>=len(cases):stage='timeout_start';return
            site=cases[case_index]
            for p in players:place(p,d.zones[site.zone_index].spawn_location)
            aim(site);d.refresh_membership()
            check(d.get_player_phase(player.get_controller())==0,'Test participant uses the phase-zero encounter')
            public_zone=site.zone_index
            if site.get_editor_property('bPublic'):
                kind=[u.FGActivityKind.SIGNAL,u.FGActivityKind.HUNT,u.FGActivityKind.SWEEP][case_index-4] if case_index<7 else u.FGActivityKind.SIGNAL
                event(300+case_index,kind=kind)
            else:event(100+case_index,public=False,zone=site.zone_index,seconds=180)
            stage='activate';deadline=now+.7;return
        if stage=='activate':
            if not site.get_editor_property('bPublic'):client_pc.request_activity_interaction()
            stage='combat';deadline=now+1;return
        if stage=='combat':
            check(site.state==u.FGActivityState.COMBAT,'Native E RPC or public proximity starts authoritative combat')
            guards=npcs(site);check(len(guards)==(4 if site.get_editor_property('bPublic') and site.kind!=u.FGActivityKind.HUNT else 3),'Encounter creates its full live guard group')
            check(all(a.get_controller() and a.get_editor_property('WorldZoneIndex')==site.zone_index and a.get_editor_property('WorldPhaseIndex')==0 for a in guards),'Activity combatants have native AI and matching phase identity')
            freeze(site)
            if not shot_done:
                target=guards[0];shot_before=target.current_hp;aim(target,900);stage='shoot_guard';deadline=now+.6;return
            kill(site);stage='objectives';deadline=now+.6;return
        if stage=='shoot_guard':press(client_player,'DoStartFiring');stage='stop_guard';deadline=now+.6;return
        if stage=='stop_guard':press(client_player,'DoStopFiring');stage='guard_hit';deadline=now+.4;return
        if stage=='guard_hit':
            check(target.current_hp<shot_before,'Real owning-client rifle shot damages the new encounter guard');shot_done=True;kill(site);stage='objectives';deadline=now+.6;return
        if stage=='objectives':
            if site.kind==u.FGActivityKind.HUNT:stage='complete';return
            if site.kind==u.FGActivityKind.SWEEP:
                check(site.state==u.FGActivityState.COUNTERATTACK and npcs(site),'Public incursion creates its second real attack wave');freeze(site);kill(site);stage='complete';deadline=now+.6;return
            check(site.state==u.FGActivityState.OBJECTIVES,'Defeating guards advances to the region-specific objective')
            if site.kind==u.FGActivityKind.SIGNAL:
                aim(site,600);stage='signal';deadline=now+.6;return
            check(len(site.objectives)==3,'Three terrain-projected regional objectives are created')
            object_index=0;stage='objective_next';return
        if stage=='signal':
            check(site.progress>0,'Living participant advances the public signal while reinforcements are alive')
            freeze(site);stage='signal_done';deadline=now+2.5;return
        if stage=='signal_done':
            check(site.state==u.FGActivityState.COUNTERATTACK,'Signal completion leads to a real counterattack');freeze(site);kill(site);stage='complete';deadline=now+.6;return
        if stage=='objective_next':
            if object_index==3:
                check(site.state==u.FGActivityState.COUNTERATTACK and npcs(site),'Resolved regional goals cause a real counterattack');freeze(site);kill(site);stage='complete';deadline=now+.6;return
            target=site.objectives[object_index];aim(target,220 if site.kind!=u.FGActivityKind.GROWTH else 700);stage='objective_use';deadline=now+.65;return
        if stage=='objective_use':
            if site.kind==u.FGActivityKind.GROWTH:
                shot_before=target.health;press(client_player,'DoStartFiring');stage='core_stop';deadline=now+.4;return
            client_pc.request_activity_interaction();stage='objective_result';deadline=now+(.7 if site.kind==u.FGActivityKind.RECOVERY else 1);return
        if stage=='core_stop':press(client_player,'DoStopFiring');stage='core_hit';deadline=now+.4;return
        if stage=='core_hit':
            check(target.health<shot_before,'Actual network projectile damages shootable growth core')
            if not target.get_editor_property('bResolved'):u.GameplayStatics.apply_damage(target,10000,player.get_controller(),player,None)
            stage='objective_result';deadline=now+.4;return
        if stage=='objective_result':
            if site.kind==u.FGActivityKind.RELAY and not target.get_editor_property('bResolved'):
                freeze(site)
                if not relay_interrupt_done:
                    check(site.progress>0 and npcs(site),'Relay channel advances with actual counterattack enemies present')
                    place(player,target.get_actor_location()+u.Vector(-650,0,0));stage='interrupt';deadline=now+.7;return
                stage='objective_result';deadline=now+.7;return
            check(target.get_editor_property('bResolved') and site.completed_objectives==object_index+1,'The actual interaction/shot resolves exactly one regional goal')
            object_index+=1;stage='objective_next';deadline=now+.4;return
        if stage=='interrupt':
            check(site.progress==0 and not target.get_editor_property('bResolved'),'Leaving the relay cancels its channel without granting progress')
            relay_interrupt_done=True;aim(target);stage='objective_use';deadline=now+.7;return
        if stage=='complete':
            check(site.state==u.FGActivityState.COMPLETED and not npcs(site) and not site.objectives,'Encounter completion cleans up living threats/objectives')
            report['encounters'].append({'zone':site.zone_index,'public':site.get_editor_property('bPublic'),'kind':str(site.kind),'result':str(site.state)})
            if not site.get_editor_property('bPublic'):client_pc.request_activity_interaction();stage='no_replay';deadline=now+.7;return
            case_index+=1;stage='next';deadline=now+1;return
        if stage=='no_replay':
            check(site.state==u.FGActivityState.COMPLETED and not npcs(site),'Completed regional window cannot be replayed before the zone rotation')
            case_index+=1;stage='next';deadline=now+.4;return
        if stage=='timeout_start':
            d.set_editor_property('public_events',[]);timeout_site=cases[0];event(500,public=False,zone=timeout_site.zone_index,seconds=180);timeout_site.set_editor_property('FailureCooldown',4);timeout_site.set_editor_property('ActivitySeconds',1.5);aim(timeout_site);stage='timeout_use';deadline=now+.7;return
        if stage=='timeout_use':client_pc.request_activity_interaction();stage='timeout';deadline=now+2.5;return
        if stage=='timeout':
            check(timeout_site.state==u.FGActivityState.FAILED and timeout_site.failure_reason=='시간 종료' and not npcs(timeout_site),'Timeout fails the activity and retires its enemies')
            stage='retry';deadline=now+4;return
        if stage=='retry':
            if timeout_site.state!=u.FGActivityState.READY and d.get_world_time()<timeout_site.next_available_time+.5:
                deadline=now+.2;return
            report['cooldown_observation']={'state':str(timeout_site.state),'world_time':d.get_world_time(),'available_at':timeout_site.next_available_time}
            check(timeout_site.state==u.FGActivityState.READY,'Regional activity becomes replayable after its cooldown')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick);u._fg_regional_check={'finish':finish,'output':str(output)}
