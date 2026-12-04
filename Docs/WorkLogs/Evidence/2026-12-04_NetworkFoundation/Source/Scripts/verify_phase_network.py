"""Real three-world phase visibility, collision, damage, events and contexts.

Raid attack ticks are frozen; this is common isolation, not pattern/balance QA.
"""
import json,math,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/NetworkFoundation'
report={'passed':None,'checks':[],'measurements':{},'network_worlds':[]}
stage='ready';deadline=0;timeout=time.monotonic()+150;handle=None;controls=[]
def save():(folder/'Phases.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def phase(p):return d.get_player_phase(p.get_controller())
def press(p,name):u.SystemLibrary.set_timer(p,name,.01,False)
def ground(point):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))
    hit=u.SystemLibrary.line_trace_single(server,point+u.Vector(0,0,6000),point-u.Vector(0,0,6000),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def place_all(point):
    for i,p in enumerate(players):p.set_actor_location(ground(point+u.Vector(0,i*150,0)),False,True);p.get_movement_component().stop_movement_immediately()
    d.set_editor_property('Members',[]);d.refresh_membership()
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        for p,pc in controls:
            if u.SystemLibrary.is_valid(p):press(p,'DoStopFiring');p.enable_input(pc)
            if u.SystemLibrary.is_valid(pc):pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    save()
def tick(dt):
    global stage,deadline,server,worlds,clients,players,d,camp,origin,phase0,phase1,remote0,remote1,npc0,npc1,hp0,hp1,site,progress0,progress1,site0,site1,boss0,boss1
    try:
        assert time.monotonic()<timeout,'Phase network verification timed out'
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            if len(worlds)!=3 or len(servers)!=1:return
            server=servers[0];d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector)
            players=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            clients=[(w,u.GameplayStatics.get_player_pawn(w,0),u.GameplayStatics.get_player_controller(w,0)) for w in worlds if w!=server]
            if len(players)!=3 or any(not p or p.get_weapon_count()!=3 for _,p,_ in clients):return
            check(d.active_region_index==0,'Three network worlds use the real plain region')
            players.sort(key=pid);report['network_worlds']=[w.get_path_name() for w in worlds]
            for p in players:p.set_editor_property('can_be_damaged',False)
            for _,p,pc in clients:p.disable_input(pc);pc.disable_input(pc);controls.append((p,pc))
            camps=list(u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp))
            for a in camps:a.set_actor_tick_enabled(False)
            camp=next(a for a in camps if a.zone_index==0 and not a.get_editor_property('bBossEncounter'))
            origin=camp.get_actor_location()
            point=next(origin+u.Vector(math.cos(a)*4500,math.sin(a)*4500,0) for a in [i*math.pi/4 for i in range(8)] if all(d.find_zone_at_location(origin+u.Vector(math.cos(a)*4500,i*150+math.sin(a)*4500,0))==0 for i in range(3)))
            place_all(point);camp.set_actor_tick_enabled(True);stage='spawn';deadline=time.monotonic()+3;return
        if time.monotonic()<deadline:return
        if stage=='spawn':
            copies=[a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp) if a.zone_index==0 and a.get_editor_property('PhaseIndex')==1]
            if not copies:deadline=time.monotonic()+.5;return
            check(len([p for p in players if phase(p)==0])==2 and len([p for p in players if phase(p)==1])==1,'Capacity two produces independent 2+1 phase populations')
            check(any(math.dist(a.get_actor_location().to_tuple(),origin.to_tuple())<1 for a in copies),'Occupied second phase gets its own real patrol spawner')
            npcs=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterNPC))
            own=[a for a in npcs if a.get_editor_property('WorldZoneIndex')==0 and not a.get_editor_property('bIsZoneBoss')]
            groups={i:[a for a in own if a.get_editor_property('WorldPhaseIndex')==i] for i in [0,1]}
            if not all(groups.values()):deadline=time.monotonic()+.5;return
            check(all(groups.values()),'Both phase populations have independent living ordinary enemies')
            phase0=next(p for p in players if phase(p)==0 and not p.is_locally_controlled());phase1=next(p for p in players if phase(p)==1)
            remote0=next(c for c in clients if pid(c[1])==pid(phase0));remote1=next(c for c in clients if pid(c[1])==pid(phase1))
            npc0=groups[0][0];npc1=groups[1][0]
            for a in npcs:a.set_actor_enable_collision(False);a.set_actor_tick_enabled(False);a.get_movement_component().disable_movement()
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            center=ground(origin);npc0.set_actor_location(center,False,True);npc1.set_actor_location(center,False,True)
            npc0.set_editor_property('current_hp',2000);npc1.set_editor_property('current_hp',2000)
            npc0.set_actor_enable_collision(False);npc1.set_actor_enable_collision(True)
            start=center+u.Vector(-500,0,0);end=center+u.Vector(500,0,0)
            phase0.set_actor_location(start,False,True);phase0.set_actor_location(end,True,False)
            check(math.dist(phase0.get_actor_location().to_tuple(),end.to_tuple())<5,'Character sweep passes through an enemy from another phase')
            npc0.set_actor_enable_collision(True);npc1.set_actor_enable_collision(False)
            phase0.set_actor_location(start,False,True);phase0.set_actor_location(end,True,False)
            check(math.dist(phase0.get_actor_location().to_tuple(),end.to_tuple())>50,'Same-phase enemy still blocks the identical sweep control')
            npc1.set_actor_enable_collision(True)
            phase0.set_actor_location(ground(origin+u.Vector(-2200,0,0)),False,True);phase0.get_movement_component().stop_movement_immediately()
            stage='visibility';deadline=time.monotonic()+2;return
        if stage=='visibility':
            for world,local,pc in clients:
                cd=u.GameplayStatics.get_actor_of_class(world,u.FGWorldDirector);expected=cd.get_player_phase(pc)
                seen=list(u.GameplayStatics.get_all_actors_of_class(world,u.ShooterNPC))
                wrong=[a for a in seen if a.get_editor_property('WorldZoneIndex')==0 and a.get_editor_property('WorldPhaseIndex')!=expected and not pc.is_actor_hidden_from_view(a)]
                check(not wrong,'Remote viewport has no visible NPC from another phase')
            # Runtime replicated names may be reassigned after channel recreation.
            own_rep=min((a for a in u.GameplayStatics.get_all_actors_of_class(remote0[0],u.ShooterNPC) if a.get_editor_property('WorldZoneIndex')==0 and a.get_editor_property('WorldPhaseIndex')==0),key=lambda a:math.dist(a.get_actor_location().to_tuple(),npc0.get_actor_location().to_tuple()))
            eye=remote0[1].get_component_by_class(u.CameraComponent).get_world_location();remote0[2].set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,own_rep.get_actor_location()+u.Vector(0,0,35)))
            hp0=npc0.current_hp;hp1=npc1.current_hp;press(remote0[1],'DoStartFiring');stage='fire';deadline=time.monotonic()+.5;return
        if stage=='fire':press(remote0[1],'DoStopFiring');stage='damage';deadline=time.monotonic()+.5;return
        if stage=='damage':
            check(npc0.current_hp<hp0 and abs(npc1.current_hp-hp1)<.01,'Real remote rifle shots hit the co-located own-phase enemy and never the other-phase enemy')
            report['measurements']['own_phase_damage']=hp0-npc0.current_hp;report['measurements']['other_phase_damage']=hp1-npc1.current_hp
            before=npc1.current_hp;u.GameplayStatics.apply_damage(npc1,100,phase0.get_controller(),phase0,None)
            check(npc1.current_hp==before,'Direct authoritative damage guard also rejects a cross-phase source')
            site=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPublicEventSite) if a.zone_index==0)
            place_all(site.get_actor_location());ev=u.FGPublicEvent();ev.set_editor_property('region_index',0);ev.set_editor_property('zone_index',0);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+60);ev.set_editor_property('sequence',201);d.set_editor_property('public_events',[ev])
            stage='event_start';deadline=time.monotonic()+.5;return
        if stage=='event_start':progress0=site.get_progress(0);progress1=site.get_progress(1);stage='event';deadline=time.monotonic()+1;return
        if stage=='event':
            a=site.get_progress(0)-progress0;b=site.get_progress(1)-progress1
            check(a>0 and b>0 and abs(a/b-2)<.15,'Two versus one living players advance independent event phase gauges at the expected ratio')
            report['measurements']['capture_phase_ratio']=a/b
            site0=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite) if a.get_editor_property('PhaseIndex')==0)
            # The long approach starts in the connected patrol zone. Enter the
            # dedicated basin itself; freeze boss AI for context-only checks.
            site0.active_boss.set_actor_tick_enabled(False)
            place_all(site0.get_actor_location()+u.Vector(1500,700,0));stage='raid_context';deadline=time.monotonic()+2;return
        if stage=='raid_context':
            sites=list(u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite));site1=next((s for s in sites if s.zone_index==site0.zone_index and s.get_editor_property('PhaseIndex')==1),None)
            if not site1:deadline=time.monotonic()+.5;return
            boss0=site0.active_boss;boss1=site1.active_boss
            check(boss0 and boss1 and boss0!=boss1 and site0!=site1,'Raid phases have independent encounter and boss objects')
            check(all(a!=b for a,b in zip(site0.terrain_covers,site1.terrain_covers)),'Destructible cover components are not shared across raid phases')
            # Do not run patterns or assess difficulty; only damage identity.
            boss0.set_actor_tick_enabled(False);boss1.set_actor_tick_enabled(False)
            p=next(p for p in players if phase(p)==0);p.set_actor_location(ground(site0.get_actor_location()+u.Vector(1500,700,0)),False,True);d.refresh_membership()
            hp0=boss0.current_hp;hp1=boss1.current_hp;u.GameplayStatics.apply_damage(boss0,100,p.get_controller(),p,None);u.GameplayStatics.apply_damage(boss1,100,p.get_controller(),p,None)
            check(boss0.current_hp<hp0 and boss1.current_hp==hp1,'Raid direct damage is accepted only by the matching encounter phase')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
