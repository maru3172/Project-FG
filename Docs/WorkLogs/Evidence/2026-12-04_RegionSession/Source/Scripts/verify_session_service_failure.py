"""Live source-server failure path with an unused loopback service port.

Only changes this test editor process's non-secret service-port environment;
restores it in finish. Regional server processes retain their real environment.
"""
import json,os,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/RegionSession/ServiceFailure.json'
report={'passed':None,'checks':[]};old_port=os.environ['FG_LOCAL_SESSION_PORT'];stage='ready';limit=time.monotonic()+25
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def finish(error=None):
    os.environ['FG_LOCAL_SESSION_PORT']=old_port;u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    if pc.is_world_map_open():pc.toggle_world_map()
    report['port_restored']=os.environ['FG_LOCAL_SESSION_PORT']==old_port;save()
def tick(dt):
    global stage,pc,p,world,identity,ammo,health,request_time
    try:
        now=time.monotonic();assert now<limit,'Service failure timeout'
        if stage=='ready':
            world=next(w for w in u.EditorLevelLibrary.get_pie_worlds(True) if not u.GameplayStatics.get_game_mode(w) and u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector).active_region_index==0)
            pc=u.GameplayStatics.get_player_controller(world,0);p=u.GameplayStatics.get_player_pawn(world,0);identity=p.get_path_name();ammo=p.get_current_weapon().get_bullet_count()
            server=next(w for w in u.EditorLevelLibrary.get_pie_worlds(True) if u.GameplayStatics.get_game_mode(w));pid=p.get_editor_property('player_state').get_editor_property('player_id')
            authority=next(a for a in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if a.get_editor_property('player_state').get_editor_property('player_id')==pid)
            authority.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(authority,37,None,None,None);authority.set_editor_property('can_be_damaged',False);health=authority.get_current_health()
            if pc.is_party_panel_open():pc.toggle_party_panel()
            if not pc.is_world_map_open():pc.toggle_world_map()
            os.environ['FG_LOCAL_SESSION_PORT']='17999';pc.request_world_travel(6);request_time=now;stage='failed';return
        if now-request_time<4:return
        check(u.GameplayStatics.get_player_pawn(world,0).get_path_name()==identity,'Unavailable state service leaves the same player connected in the original world')
        check(not pc.region_travel_pending and pc.is_world_map_open(),'Failed preparation releases the pending flag and keeps the destination map available')
        check(abs(p.get_current_health()-health)<.01 and p.get_current_weapon().get_bullet_count()==ammo,'Failure consumes no ammunition and preserves the damaged health before regeneration delay expires')
        finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
