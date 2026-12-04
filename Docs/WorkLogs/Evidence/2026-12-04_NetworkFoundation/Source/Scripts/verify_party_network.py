"""Real client invite/accept/leave RPCs and capacity-aware regional affinity."""
import json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/NetworkFoundation/Party.json'
report={'passed':None,'checks':[]};stage='ready';deadline=0;timeout=time.monotonic()+70
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def member(p):return next(m for m in d.members if m.player==p.get_editor_property('player_state'))
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    save()
def tick(dt):
    global stage,deadline,worlds,server,d,players,clients,leader,follower,outsider,lc,fc,leader_id,zone
    try:
        assert time.monotonic()<timeout,'Party timeout'
        now=time.monotonic()
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));server=next(w for w in worlds if u.GameplayStatics.get_game_mode(w))
            d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);players=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            clients=[(w,u.GameplayStatics.get_player_pawn(w,0),u.GameplayStatics.get_player_controller(w,0)) for w in worlds if w!=server]
            if len(players)!=3 or any(not p for _,p,_ in clients):return
            players.sort(key=pid)
            for p in players:p.set_editor_property('can_be_damaged',False);p.set_actor_location(d.zones[0].spawn_location+u.Vector(0,150*players.index(p),0),False,True);p.get_movement_component().stop_movement_immediately()
            d.set_editor_property('Members',[]);d.refresh_membership()
            leader=next(p for p in players if not p.is_locally_controlled() and d.get_player_phase(p.get_controller())==0)
            follower=next(p for p in players if d.get_player_phase(p.get_controller())==1);outsider=next(p for p in players if p not in [leader,follower])
            lc=next(pc for _,p,pc in clients if pid(p)==pid(leader));fc=next(pc for _,p,pc in clients if pid(p)==pid(follower));leader_id=pid(leader)
            fc.respond_to_party_invite(True);stage='forged';deadline=now+.5;return
        if stage=='forged':
            check(all(not m.party_leader for m in d.members),'Acceptance without a server-issued invitation creates no party')
            target=next(s for s in u.GameplayStatics.get_game_state(lc).player_array if s.get_editor_property('player_id')==pid(follower))
            lc.request_party_invite(target);stage='invited';deadline=now+.5;return
        if stage=='invited':
            check(fc.pending_party_inviter and fc.pending_party_inviter.get_editor_property('player_id')==leader_id,'Invitation RPC reaches only the invited remote controller')
            fc.respond_to_party_invite(True);stage='joined';deadline=now+.7;return
        if stage=='joined':
            check(member(leader).party_leader==member(follower).party_leader==leader.get_editor_property('player_state'),'Server stores the accepted party affiliation')
            check(member(leader).phase_index==member(follower).phase_index!=member(outsider).phase_index,'Party moves together without exceeding a phase capacity of two')
            check(all(d.get_phase_population(0,i)<=2 for i in range(3)),'Existing unrelated players retain a bounded phase')
            zone=1;leader.set_actor_location(d.zones[zone].spawn_location,False,True);d.refresh_membership();stage='cross';deadline=now+.5;return
        if stage=='cross':
            follower.set_actor_location(d.zones[zone].spawn_location+u.Vector(0,150,0),False,True);d.refresh_membership();stage='affinity';deadline=now+.7;return
        if stage=='affinity':
            check(member(leader).zone_index==member(follower).zone_index==zone and member(leader).phase_index==member(follower).phase_index,'Party affinity survives staggered entry into the neighboring zone')
            for world,p,pc in clients:
                cd=u.GameplayStatics.get_actor_of_class(world,u.FGWorldDirector);own=next(m for m in cd.members if m.player==p.get_editor_property('player_state'))
                check(own.party_leader and own.party_leader.get_editor_property('player_id')==leader_id,'Both remote views receive the authoritative affiliation')
            fc.leave_party();stage='leave';deadline=now+.5;return
        if stage=='leave':
            check(all(not m.party_leader for m in d.members),'Leaving dissolves a party with only one member remaining')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
