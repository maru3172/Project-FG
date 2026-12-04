"""One remote player crosses real local server processes; others stay put."""
import json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/NetworkFoundation/RegionHandoff.json'
report={'passed':None,'checks':[],'arrivals':[]};stage='ready';deadline=0;limit=time.monotonic()+180;index=0
targets=[(1,6),(2,11),(0,3)]
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    save()
def worlds():return list(u.EditorLevelLibrary.get_pie_worlds(True))
def request(pc):
    if not pc.is_world_map_open():pc.toggle_world_map()
    pc.request_world_travel(targets[index][1])
def tick(dt):
    global stage,deadline,index,source,gi,other_gi,other_id,pawn,pc,ammo,arrival_start
    try:
        now=time.monotonic();assert now<limit,'Regional handoff timed out'
        if now<deadline:return
        if stage=='ready':
            ww=worlds();source=next(w for w in ww if u.GameplayStatics.get_game_mode(w));cc=[w for w in ww if w!=source]
            if len(cc)!=2:return
            if any(not u.GameplayStatics.get_player_pawn(w,0) or u.GameplayStatics.get_player_pawn(w,0).get_weapon_count()!=3 for w in cc):return
            gi=u.GameplayStatics.get_game_instance(cc[0]);other_gi=u.GameplayStatics.get_game_instance(cc[1]);other_id=u.GameplayStatics.get_player_pawn(cc[1],0).get_editor_property('player_state').get_editor_property('player_id')
            for p in u.GameplayStatics.get_all_actors_of_class(source,u.ShooterCharacter):p.set_editor_property('can_be_damaged',False)
            pc=u.GameplayStatics.get_player_controller(cc[0],0);request(pc);stage='arrival';arrival_start=now;return
        ww=worlds();world=next((w for w in ww if u.GameplayStatics.get_game_instance(w)==gi),None)
        if not world:return
        d=u.GameplayStatics.get_actor_of_class(world,u.FGWorldDirector);pc=u.GameplayStatics.get_player_controller(world,0);pawn=u.GameplayStatics.get_player_pawn(world,0)
        region,zone=targets[index]
        if stage=='arrival':
            if not d or d.active_region_index!=region or not pc or not pawn or pawn.get_weapon_count()!=3:return
            if d.get_player_zone(pc)!=zone:return
            check(not u.GameplayStatics.get_game_mode(world),'Destination remains a remote client with server authority elsewhere')
            check(f'Lvl_Region{region+1:02d}' in world.get_path_name() and d.get_player_zone(pc)==zone,'Only selected player arrives in the requested separate region and non-default spawn')
            other=next(w for w in ww if u.GameplayStatics.get_game_instance(w)==other_gi);od=u.GameplayStatics.get_actor_of_class(other,u.FGWorldDirector)
            check(od.active_region_index==0 and u.GameplayStatics.get_player_pawn(other,0).get_editor_property('player_state').get_editor_property('player_id')==other_id,'Second remote player stays connected in the original region')
            expected=3 if region==0 else 2
            check(len(list(u.GameplayStatics.get_all_actors_of_class(source,u.ShooterCharacter)))==expected,'Source authority removes or restores only the traveling connection')
            report['arrivals'].append({'region':region,'zone':zone,'world':world.get_path_name(),'elapsed_seconds':now-arrival_start})
            ammo=pawn.get_current_weapon().get_bullet_count();u.SystemLibrary.set_timer(pawn,'DoStartFiring',.01,False);stage='fire';deadline=now+.35;return
        if stage=='fire':u.SystemLibrary.set_timer(pawn,'DoStopFiring',.01,False);stage='confirm';deadline=now+.5;return
        if stage=='confirm':
            check(pawn.get_current_weapon().get_bullet_count()<ammo,'Arrival possession can fire through its new server and receive authoritative ammo')
            index+=1
            if index==len(targets):finish();return
            request(pc);stage='arrival';arrival_start=now;deadline=now+.1
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick)
