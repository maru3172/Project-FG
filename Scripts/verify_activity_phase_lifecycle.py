"""Three genuine PIE worlds: co-located objectives, RPC interaction, death/capture.
Patterns and raid difficulty are not exercised. Never save fixture changes.
"""
import json,time,math,traceback
from pathlib import Path
import unreal as u

folder=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent';output=folder/globals().get('output_name','PhaseLifecycle.json')
report={'passed':None,'checks':[],'measurements':{},'fixture':'Real Region01 listen3, unsaved phase capacity2, growth override for co-located shooting control; NPC deaths via authoritative damage; signal default25s; abandonment shortened1.2s for phase1'}
stage='ready';deadline=0;limit=time.monotonic()+150;handle=None
def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def press(p,f):u.SystemLibrary.set_timer(p,f,.01,False)
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def phase(p):return d.get_player_phase(p.get_controller())
def owned(site):return [a for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterNPC) if a.actor_has_tag('ActivityEnemy') and a.get_editor_property('WorldZoneIndex')==site.zone_index and a.get_editor_property('WorldPhaseIndex')==site.phase_index and a.current_hp>0 and math.dist(a.get_actor_location().to_tuple()[:2],site.get_actor_location().to_tuple()[:2])<4200]
def freeze(site):
    for a in owned(site):
        if a.get_controller():a.get_controller().set_actor_tick_enabled(False)
        a.set_actor_tick_enabled(False);a.get_movement_component().disable_movement()
def kill(site,p):
    for a in owned(site):u.GameplayStatics.apply_damage(a,10000,p.get_controller(),p,None)
def ground(v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGActivityObjective))+list(u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity))
    hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,300),v-u.Vector(0,0,900),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def place(p,v):p.set_actor_location(ground(v),False,True);p.get_movement_component().stop_movement_immediately()
def face(entry,target,distance):
    w,cp,pc=entry;p=next(p for p in players if pid(p)==pid(cp));place(p,target.get_actor_location()+u.Vector(-distance,0,0))
    eye=p.get_component_by_class(u.CameraComponent).get_world_location();pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,target.get_actor_location()))
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        for w,cp,pc in clients:press(cp,'DoStopFiring');cp.enable_input(pc);pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    save()
def tick(dt):
    global stage,deadline,worlds,server,d,players,clients,site0,site1,p0,p1,c0,c1,core0,core1,h0,h1,pub0,pub1,b0,b1,a0,a1,death_progress,death_time
    try:
        now=time.monotonic();assert now<limit,'Activity phase/lifecycle timeout'
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            if len(worlds)!=3 or len(servers)!=1:return
            server=servers[0];d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);players=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            clients=[(w,u.GameplayStatics.get_player_pawn(w,0),u.GameplayStatics.get_player_controller(w,0)) for w in worlds if w!=server]
            if len(players)!=3 or any(not cp or cp.get_weapon_count()!=3 for _,cp,_ in clients):return
            local=[a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.zone_index==0 and a.phase_index==0 and not a.get_editor_property('bPublic')]
            if not local:return
            site0=local[0];d.set_editor_property('public_events',[])
            ev=u.FGPublicEvent();ev.set_editor_property('region_index',0);ev.set_editor_property('zone_index',0);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+120);ev.set_editor_property('sequence',1001);d.set_editor_property('RegionalActivities',[ev])
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            players.sort(key=pid)
            for i,p in enumerate(players):p.set_editor_property('can_be_damaged',False);place(p,site0.get_actor_location()+u.Vector(-220,i*70,0))
            d.set_editor_property('Members',[]);d.refresh_membership()
            for _,cp,pc in clients:cp.disable_input(pc);pc.disable_input(pc)
            stage='copies';deadline=now+1.5;return
        if stage=='copies':
            matches=[a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.zone_index==0 and a.phase_index==1 and not a.get_editor_property('bPublic')]
            if not matches:return
            site1=matches[0];check(sum(phase(p)==0 for p in players)==2 and sum(phase(p)==1 for p in players)==1,'Capacity two yields separate 2+1 activity phases')
            p0=next(p for p in players if phase(p)==0 and not p.is_locally_controlled());p1=next(p for p in players if phase(p)==1)
            c0=next(c for c in clients if pid(c[1])==pid(p0));c1=next(c for c in clients if pid(c[1])==pid(p1))
            for p in players:
                if p not in [p0,p1]:place(p,site0.get_actor_location()+u.Vector(-2300,2300,0))
            for site in [site0,site1]:site.set_editor_property('Kind',u.FGActivityKind.GROWTH)
            face(c0,site0,220);face(c1,site1,220);stage='use';deadline=now+.7;return
        if stage=='use':c0[2].request_activity_interaction();c1[2].request_activity_interaction();stage='combat';deadline=now+1;return
        if stage=='combat':
            check(site0.state==u.FGActivityState.COMBAT and site1.state==u.FGActivityState.COMBAT,'Both real remote E inputs start only their own co-located activity')
            check(len(owned(site0))==3 and len(owned(site1))==3,'Each phase owns an independent full combat group')
            freeze(site0);freeze(site1);kill(site0,p0);stage='split';deadline=now+.7;return
        if stage=='split':
            check(site0.state==u.FGActivityState.OBJECTIVES and site1.state==u.FGActivityState.COMBAT,'Clearing phase zero never advances phase one')
            kill(site1,p1);stage='targets';deadline=now+.7;return
        if stage=='targets':
            check(len(site0.objectives)==3 and len(site1.objectives)==3,'Each phase creates its own objective set')
            core0=site0.objectives[0];core1=site1.objectives[0]
            check(math.dist(core0.get_actor_location().to_tuple(),core1.get_actor_location().to_tuple())<1,'Shoot control targets physically overlap across phases')
            face(c0,core0,700);d.refresh_membership();stage='visibility';deadline=now+1;return
        if stage=='visibility':
            for w,cp,pc in clients:
                cd=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);expected=cd.get_player_phase(pc)
                foreign=[a for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGActivityObjective) if a.get_owner() and a.get_owner().phase_index!=expected and not pc.is_actor_hidden_from_view(a)]
                check(not foreign,'Remote view has no visible objectives belonging to another phase')
            h0=core0.health;h1=core1.health;press(c0[1],'DoStartFiring');stage='stop';deadline=now+.5;return
        if stage=='stop':press(c0[1],'DoStopFiring');stage='hit';deadline=now+.5;return
        if stage=='hit':
            check(core0.health<h0 and core1.health==h1,'Actual remote bullets hit only the overlapping own-phase growth target')
            report['measurements'].update(own_phase_core_damage=h0-core0.health,other_phase_core_damage=h1-core1.health)
            before=core1.health;u.GameplayStatics.apply_damage(core1,100,p0.get_controller(),p0,None)
            check(core1.health==before,'Direct server damage validation also rejects a cross-phase source')
            # Use independent public sites with the production 25-second signal.
            pub0=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.zone_index==0 and a.phase_index==0 and a.get_editor_property('bPublic'))
            pub1=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGRegionalActivity) if a.zone_index==0 and a.phase_index==1 and a.get_editor_property('bPublic'))
            for i,p in enumerate(players):place(p,pub0.get_actor_location()+u.Vector(-400,i*90,0))
            d.refresh_membership();ev=u.FGPublicEvent();ev.set_editor_property('region_index',0);ev.set_editor_property('zone_index',0);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+90);ev.set_editor_property('sequence',400);ev.set_editor_property('ActivityKind',u.FGActivityKind.SIGNAL);ev.set_editor_property('bActivitySelected',True);d.set_editor_property('public_events',[ev])
            stage='public_combat';deadline=now+1.2;return
        if stage=='public_combat':
            check(pub0.kind==u.FGActivityKind.SIGNAL and pub1.kind==u.FGActivityKind.SIGNAL,'Public rotation selects signal independently in both phases')
            freeze(pub0);freeze(pub1);kill(pub0,p0);kill(pub1,p1);stage='capture_start';deadline=now+.8;return
        if stage=='capture_start':
            freeze(pub0);freeze(pub1);b0=pub0.progress;b1=pub1.progress;stage='capture';deadline=now+1.4;return
        if stage=='capture':
            a0=pub0.progress-b0;a1=pub1.progress-b1;report['measurements'].update(two_player_capture_delta=a0,one_player_capture_delta=a1)
            check(a0>0 and a1>0 and abs(a0/a1-2)<.2,'Real public signal progression uses living 2:1 phase populations')
            p1.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(p1,10000,None,None,None);death_progress=pub1.progress;death_time=d.get_world_time()
            pub1.set_editor_property('AbandonSeconds',1.2);stage='dead';deadline=now+.8;return
        if stage=='dead':
            report['measurements']['dead_capture_delta']=pub1.progress-death_progress
            check(p1.get_current_health()<=0 and abs(pub1.progress-death_progress)<.0001,'Dead participant never contributes to public capture')
            b0=pub0.progress;stage='abandon';deadline=now+1.5;return
        if stage=='abandon':
            if pub1.state!=u.FGActivityState.FAILED and d.get_world_time()<death_time+2.5:deadline=now+.15;return
            check(pub1.state==u.FGActivityState.FAILED and pub1.failure_reason=='참여자 이탈' and not owned(pub1),'All-dead phase abandons and cleans up its public encounter')
            check(pub0.state==u.FGActivityState.OBJECTIVES and pub0.progress>b0,'Another phase keeps progressing after the dead phase fails')
            ev=d.public_events[0];ev.set_editor_property('end_time',d.get_world_time()+.6);d.set_editor_property('public_events',[ev]);stage='expiry';deadline=now+1.2;return
        if stage=='expiry':
            check(pub0.state==u.FGActivityState.FAILED and pub0.failure_reason=='시간 종료' and not owned(pub0),'Public clock expiry fails and retires the remaining phase encounter')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick);u._fg_regional_check={'finish':finish,'output':str(output)}
