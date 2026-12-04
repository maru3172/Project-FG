"""Real remote party and three-process regional state handoff regression."""
import json,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/RegionSession';out=folder/'Runtime.json'
report={'passed':None,'checks':[],'arrivals':[]};stage='ready';deadline=0;limit=time.monotonic()+180
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def press(obj,f):u.SystemLibrary.set_timer(obj,f,.01,False)
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def gid(value):return tuple(value.get_editor_property(k) for k in ['a','b','c','d'])
def worlds():return list(u.EditorLevelLibrary.get_pie_worlds(True))
def current(gi):
    w=next((w for w in worlds() if u.GameplayStatics.get_game_instance(w)==gi),None)
    return (w,u.GameplayStatics.get_player_controller(w,0),u.GameplayStatics.get_player_pawn(w,0)) if w else (None,None,None)
def ammunition(w,p):return {a.get_class().get_path_name():a.get_bullet_count() for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterWeapon) if a.get_owner()==p}
def equipped(slot):
    owner=u.GameplayStatics.get_player_pawn(a,0)
    ready=owner.get_equipped_weapon_slot()==slot and asource.get_equipped_weapon_slot()==slot and not owner.is_switching_weapons() and not asource.is_switching_weapons()
    if not ready and len(report.setdefault('readiness_waits',[]))<30:report['readiness_waits'].append({'stage':stage,'owner_switching':owner.is_switching_weapons(),'server_switching':asource.is_switching_weapons()})
    return ready
def request(pc,zone):
    if not pc.is_world_map_open():pc.toggle_world_map()
    pc.request_world_travel(zone)
def arrived(gi,region,zone):
    w,pc,p=current(gi)
    if not w or not pc or not p:return None
    d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
    if not d or d.active_region_index!=region or d.get_player_zone(pc)!=zone or p.get_weapon_count()!=3:return None
    return w,pc,p,d
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    save()
def tick(dt):
    global stage,deadline,source,d,clients,a,b,agi,bgi,apc,bpc,asource,initial_ammo,expected_ammo,aid,bid,party,health,started
    try:
        now=time.monotonic();assert now<limit,'Region session test timed out at '+stage
        if now<deadline:return
        if stage=='ready':
            ww=worlds();source=next((w for w in ww if u.GameplayStatics.get_game_mode(w)),None)
            if not source:return
            d=u.GameplayStatics.get_actor_of_class(source,u.FGWorldDirector)
            clients=[(w,u.GameplayStatics.get_player_controller(w,0),u.GameplayStatics.get_player_pawn(w,0)) for w in ww if w!=source]
            players=list(u.GameplayStatics.get_all_actors_of_class(source,u.ShooterCharacter))
            if len(clients)!=2 or len(players)!=3 or any(not p or p.get_weapon_count()!=3 for _,_,p in clients):return
            for i,p in enumerate(players):p.set_editor_property('can_be_damaged',False);p.set_actor_location(d.zones[0].spawn_location+u.Vector(0,i*160,0),False,True);p.get_movement_component().stop_movement_immediately()
            d.set_editor_property('Members',[]);d.refresh_membership()
            a,apc,pa=clients[0];b,bpc,pb=clients[1];agi=u.GameplayStatics.get_game_instance(a);bgi=u.GameplayStatics.get_game_instance(b)
            aid=gid(apc.session_player_id);bid=gid(bpc.session_player_id)
            asource=next(p for p in players if pid(p)==pid(pa));initial_ammo=ammunition(a,pa)
            stage='invite';deadline=now+2;return
        if stage=='invite':
            target=next(s for s in u.GameplayStatics.get_game_state(a).player_array if s.get_editor_property('player_id')==pid(u.GameplayStatics.get_player_pawn(b,0)))
            apc.request_party_invite(target);stage='invited';deadline=now+1.5;return
        if stage=='invited':
            check(bool(bpc.party_invite_name),'Server-authorized invitation reaches the remote recipient')
            bpc.respond_to_party_invite(False);stage='declined';deadline=now+1.2;return
        if stage=='declined':
            check(not bpc.party_invite_name and len(bpc.party_roster)==0,'Declining clears the invitation and creates no party')
            target=next(s for s in u.GameplayStatics.get_game_state(a).player_array if s.get_editor_property('player_id')==pid(u.GameplayStatics.get_player_pawn(b,0)))
            apc.request_party_invite(target);stage='accept';deadline=now+1.2;return
        if stage=='accept':bpc.respond_to_party_invite(True);stage='party';deadline=now+1.5;return
        if stage=='party':
            if len(apc.party_roster)!=2 or len(bpc.party_roster)!=2:return
            check(gid(apc.session_party_id)==gid(bpc.session_party_id),'Both remote clients receive the same authoritative two-person party')
            party=gid(apc.session_party_id)
            check(gid(apc.session_party_leader_id)==aid and gid(bpc.session_party_leader_id)==aid,'Party leader uses a stable session identity')
            members=[m for m in d.members if gid(m.session_player_id) in [aid,bid]]
            check(len(members)==2 and members[0].phase_index==members[1].phase_index,'Capacity-two source phase brings the accepted party together')
            press(u.GameplayStatics.get_player_pawn(a,0),'DoStartFiring');stage='rifle';deadline=now+.35;return
        if stage=='rifle':press(u.GameplayStatics.get_player_pawn(a,0),'DoStopFiring');press(u.GameplayStatics.get_player_pawn(a,0),'SelectSecondWeapon');stage='pistol';deadline=now+1.3;return
        if stage=='pistol':
            if not equipped(1):return
            press(u.GameplayStatics.get_player_pawn(a,0),'DoStartFiring');stage='pistol_stop';deadline=now+.15;return
        if stage=='pistol_stop':press(u.GameplayStatics.get_player_pawn(a,0),'DoStopFiring');press(u.GameplayStatics.get_player_pawn(a,0),'SelectThirdWeapon');stage='launcher';deadline=now+1.3;return
        if stage=='launcher':
            if not equipped(2):return
            press(u.GameplayStatics.get_player_pawn(a,0),'DoStartFiring');stage='launcher_stop';deadline=now+.15;return
        if stage=='launcher_stop':press(u.GameplayStatics.get_player_pawn(a,0),'DoStopFiring');press(u.GameplayStatics.get_player_pawn(a,0),'SelectSecondWeapon');stage='prepare';deadline=now+1.3;return
        if stage=='prepare':
            if not equipped(1):return
            p=u.GameplayStatics.get_player_pawn(a,0);expected_ammo=ammunition(source,asource)
            report['magazines_before']=initial_ammo;report['magazines_after_shooting']=expected_ammo
            check(len(expected_ammo)==3 and all(expected_ammo[k]<v for k,v in initial_ammo.items()),'Real remote shots leave all three magazines partially used')
            check(p.get_equipped_weapon_slot()==1,'Non-default pistol slot is selected before traveling')
            asource.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(asource,237,None,None,None);asource.set_editor_property('can_be_damaged',False)
            health=asource.get_current_health();check(health==263,'Source starts from actual authoritative damage rather than full health')
            request(apc,6);started=now;stage='arrival_a';return
        if stage=='arrival_a':
            result=arrived(agi,1,6)
            if not result:return
            aw,apc,pa,ad=result
            check(abs(pa.get_current_health()-health)<.01,'Damaged health is preserved exactly on the separate destination server')
            ui=apc.get_bullet_counter_ui()
            check(ui and abs(ui.get_displayed_life_percent()-health/pa.get_max_health())<.001,'Owning-client health gauge shows the restored damaged health')
            check(not ui.is_any_animation_playing(),'Arrival initializes the health gauge without a new damage animation')
            check(ammunition(aw,pa)==expected_ammo,'All three partial magazines survive regional handoff')
            check(pa.get_equipped_weapon_slot()==1 and gid(apc.session_player_id)==aid,'Selected slot and player identity survive new possession')
            check(gid(apc.session_party_id)==party and len(apc.party_roster)==2,'Party identity and roster survive when the leader travels alone')
            check(sorted(r.region_index for r in apc.party_roster)==[0,1],'Roster shows party members in different actual regions')
            check(len(list(u.GameplayStatics.get_all_actors_of_class(source,u.ShooterCharacter)))==2,'Only the traveling pawn leaves the source server without a logout respawn')
            report['arrivals'].append({'region':1,'zone':6,'health':pa.get_current_health(),'slot':pa.get_equipped_weapon_slot(),'ammo':ammunition(aw,pa),'elapsed_seconds':now-started})
            request(bpc,6);stage='arrival_b';return
        if stage=='arrival_b':
            result=arrived(bgi,1,6)
            if not result:return
            bw,bpc,pb,bd=result;aw,apc,pa=current(agi)
            check(gid(bpc.session_player_id)==bid and gid(bpc.session_party_id)==party,'Second party member independently arrives with the same party affiliation')
            members=[m for m in bd.members if gid(m.session_player_id) in [aid,bid]]
            if len(members)!=2:return
            check(members[0].phase_index==members[1].phase_index,'Members who travel separately rejoin the same destination phase')
            request(apc,11);stage='arrival_jungle';return
        if stage=='arrival_jungle':
            result=arrived(agi,2,11)
            if not result:return
            aw,apc,pa,ad=result
            check(ammunition(aw,pa)==expected_ammo and pa.get_equipped_weapon_slot()==1,'A second separate region also retains every magazine and selected slot')
            check(gid(apc.session_party_id)==party and len(apc.party_roster)==2,'Party remains intact while its members occupy the snow and jungle servers')
            bpc.leave_party();stage='left';deadline=now+1.5;return
        if stage=='left':
            aw,apc,pa=current(agi)
            check(not apc.party_roster and not bpc.party_roster,'Leaving on one regional server updates the other region and dissolves a single-member party')
            request(apc,3);stage='return';return
        if stage=='return':
            result=arrived(agi,0,3)
            if not result:return
            aw,apc,pa,ad=result
            check(gid(apc.session_player_id)==aid and ammunition(aw,pa)==expected_ammo and pa.get_equipped_weapon_slot()==1,'Returning to the original server preserves identity, ammunition and selection')
            check(len(list(u.GameplayStatics.get_all_actors_of_class(source,u.ShooterCharacter)))==2,'Source contains only the host and the returning player')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
