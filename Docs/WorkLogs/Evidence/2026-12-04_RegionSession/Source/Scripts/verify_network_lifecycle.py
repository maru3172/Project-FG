"""Real multiplayer capture/death/respawn and post-possession firing regression."""
import json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/NetworkFoundation/Lifecycle.json'
report={'passed':None,'checks':[],'measurements':{}};stage='ready';deadline=0;timeout=time.monotonic()+60
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def press(p,f):u.SystemLibrary.set_timer(p,f,.01,False)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    save()
def tick(dt):
    global stage,deadline,server,d,players,clients,site,before0,before1,victim,victim_pc,owner_pc,old_path,newpawn,owner,ammo
    try:
        now=time.monotonic();assert now<timeout,'Network lifecycle timeout'
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));server=next(w for w in worlds if u.GameplayStatics.get_game_mode(w))
            d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);players=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            clients=[(w,u.GameplayStatics.get_player_pawn(w,0),u.GameplayStatics.get_player_controller(w,0)) for w in worlds if w!=server]
            if len(players)!=3 or any(not p or p.get_weapon_count()!=3 for _,p,_ in clients):return
            site=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPublicEventSite) if a.zone_index==0)
            for p in players:p.set_actor_location(site.get_actor_location()+u.Vector(0,150*players.index(p),100),False,True);p.get_movement_component().stop_movement_immediately();p.set_editor_property('can_be_damaged',False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterNPC):a.set_actor_tick_enabled(False)
            d.set_editor_property('Members',[]);d.refresh_membership()
            ev=u.FGPublicEvent();ev.set_editor_property('zone_index',0);ev.set_editor_property('start_time',d.get_world_time()-.1);ev.set_editor_property('end_time',d.get_world_time()+60);ev.set_editor_property('sequence',211);d.set_editor_property('public_events',[ev])
            victim=next(p for p in players if not p.is_locally_controlled() and d.get_player_phase(p.get_controller())==0);victim_pc=victim.get_controller();owner_pc=next(pc for _,p,pc in clients if pid(p)==pid(victim));old_path=victim.get_path_name()
            stage='baseline';deadline=now+.5;return
        if stage=='baseline':before0=site.get_progress(0);before1=site.get_progress(1);stage='living';deadline=now+1;return
        if stage=='living':
            a=site.get_progress(0)-before0;b=site.get_progress(1)-before1;check(a>0 and b>0 and abs(a/b-2)<.15,'Two living players advance capture twice as fast as the other phase with one')
            report['measurements']['living_ratio']=a/b;victim.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(victim,100000,None,None,None)
            check(victim.get_current_health()<=0,'Authoritative real damage kills the remote participant')
            before0=site.get_progress(0);before1=site.get_progress(1);stage='dead';deadline=now+1;return
        if stage=='dead':
            a=site.get_progress(0)-before0;b=site.get_progress(1)-before1;check(a>0 and b>0 and abs(a/b-1)<.15,'Dead pawn contributes zero while its surviving teammate continues capture')
            report['measurements']['one_survivor_ratio']=a/b;stage='respawn';deadline=now+4.5;return
        if stage=='respawn':
            newpawn=u.GameplayStatics.get_player_pawn(server,0)
            newpawn=next((p for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if p.get_controller()==victim_pc and p.get_current_health()>0),None)
            owner=owner_pc.get_pawn() if hasattr(owner_pc,'get_pawn') else next((u.GameplayStatics.get_player_pawn(w,0) for w,_,pc in clients if pc==owner_pc),None)
            if not newpawn or not owner or owner.get_current_health()<=0 or owner.get_weapon_count()!=3:deadline=now+.3;return
            check(newpawn.get_path_name()!=old_path and newpawn.get_weapon_count()==3,'Respawn creates a new server pawn and restores the three-weapon inventory')
            check(owner.get_current_weapon() and owner.get_current_health()>0,'Remote possession receives a living pawn and initialized owned weapon')
            ammo=owner.get_current_weapon().get_bullet_count();press(owner,'DoStartFiring');stage='fire';deadline=now+.35;return
        if stage=='fire':press(owner,'DoStopFiring');stage='settle';deadline=now+.5;return
        if stage=='settle':
            check(owner.get_current_weapon().get_bullet_count()<ammo and owner.get_current_weapon().get_bullet_count()==newpawn.get_current_weapon().get_bullet_count(),'Post-respawn remote trigger reaches authority and synchronized ammunition')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
