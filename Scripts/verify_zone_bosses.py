"""PIE: visit every boss site and check real spawn, health, maps and lifecycle."""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

folder=Path(u.Paths.project_saved_dir())/'Codex'
report={'checks':[],'zones':[]};zone=-1;stage='entry';deadline=time.monotonic()+120
report['passed']=None
(folder/'ZoneBossVerification.json').write_text(json.dumps(report)+'\n',encoding='utf-8')
camp=None;old_respawn=None;protected=[];captured_regions=set();observed_burst=False;observed_ammo=False


def check(ok,message):
    assert ok,message
    report['checks'].append(message)


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=error is None
    if error:report['error']=error
    try:
        if old_respawn is not None and camp and u.SystemLibrary.is_valid(camp):camp.set_editor_property('respawn_seconds',old_respawn)
        for pawn,damageable in protected:
            try:
                if u.SystemLibrary.is_valid(pawn):pawn.set_editor_property('can_be_damaged',damageable)
            except (TypeError,RuntimeError):pass
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        pc=u.GameplayStatics.get_player_controller(w,0);p=u.GameplayStatics.get_player_pawn(w,0)
        if p:p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.enable_input(pc);p.get_movement_component().stop_movement_immediately()
        if pc:pc.reset_ignore_look_input();pc.reset_ignore_move_input()
        u.GameplayStatics.set_global_time_dilation(w,1)
        if error and pc:
            d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
            if d and d.active_region_index>=0:d.travel_to_spawn(pc,d.active_region_index*4)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    (folder/'ZoneBossVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def next_zone(d,pc):
    global zone,stage,deadline
    zone+=1;deadline=time.monotonic()+120;stage='arrival'
    if zone==12:
        stage='return';u.GameplayStatics.open_level(d,'/Game/World/Prototype/Lvl_Regions_Prototype');return
    check(d.travel_to_spawn(pc,zone),'Travel request accepted for zone '+str(zone))


def ground(w,p,xy):
    hit=u.SystemLibrary.line_trace_single(w,xy+u.Vector(0,0,30000),xy-u.Vector(0,0,30000),u.TraceTypeQuery.ECC_VISIBILITY,False,[p],u.DrawDebugTrace.NONE,True)
    assert hit,'Approach has physical terrain'
    return hit.to_tuple()[4]+u.Vector(0,0,105)


def tick(dt):
    global stage,deadline,camp,boss,watch_until,old_respawn,generation,dead_controller,observed_burst,observed_ammo
    try:
        assert time.monotonic()<deadline,'Zone boss verification timed out at '+stage+' zone '+str(zone)
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
        d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
        if not p or not pc or not d or u.GameplayStatics.get_time_seconds(w)<1.5:return
        if not any(a==p for a,_ in protected):protected.append((p,p.get_editor_property('can_be_damaged')))
        p.set_editor_property('can_be_damaged',False);p.disable_input(pc);pc.set_ignore_look_input(True)
        p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting()
        now=u.GameplayStatics.get_time_seconds(w)
        if stage=='return':
            if d.active_region_index!=-1:return
            check(not u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp),'Atlas return leaves no regional boss/camp actors')
            finish();return
        if stage=='entry':
            check(d.active_region_index==-1,'Start on the global atlas')
            for i,r in enumerate(d.regions):
                t=r.map_texture
                check(t and 'TraversalRelief' in t.get_name(),'Region '+str(i)+' previews recessed walkable terrain without route strokes')
                check(t.blueprint_get_size_x()==4096 and t.blueprint_get_size_y()==4096,'Complete regional extent has a 4K source on both screen axes')
            check(all(str(z.boss_name).strip() for z in d.zones),'Every zone has a named map boss marker')
            check(abs(p.get_movement_component().get_editor_property('walkable_floor_z')-.71)<.001,'Map slope classification matches the actual player movement profile')
            next_zone(d,pc);return
        if d.active_region_index!=zone//4:return
        if stage=='arrival':
            check(d.get_player_zone(pc)==zone,'Arrival in selected zone '+str(zone))
            camps=list(u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp))
            bosses=[c for c in camps if c.get_editor_property('boss_encounter')]
            check(len(bosses)==4 and sum(not c.get_editor_property('boss_encounter') for c in camps)==12,'Four bosses preserve twelve ordinary camps in region '+str(zone//4))
            same=[c for c in bosses if c.zone_index==zone];check(len(same)==1,'Exactly one boss site in zone '+str(zone));camp=same[0]
            check(camp.has_patrol_navigation(),'Boss site retains baked navigation in zone '+str(zone))
            check((camp.get_actor_location()-d.zones[zone].boss_location).length()<45,'Map boss position matches the placed encounter')
            check(min((camp.get_actor_location()-z.spawn_location).length() for z in d.zones if z.region_index==zone//4)>5500,'Boss site clears all arrival pads')
            direction=d.zones[zone].spawn_location-camp.get_actor_location();direction.z=0;direction=direction/direction.length()
            p.set_actor_location(ground(w,p,camp.get_actor_location()+direction*6500),False,True)
            p.get_movement_component().stop_movement_immediately();watch_until=now+1.5;stage='spawn';return
        if stage=='spawn':
            if now<watch_until:return
            active=list(camp.get_editor_property('ActiveNPCs'))
            check(len(active)==1,'Exactly one living boss spawns in zone '+str(zone));boss=active[0]
            check(boss.get_editor_property('bIsZoneBoss') and str(boss.boss_name)==str(d.zones[zone].boss_name),'Boss identity matches the zone marker')
            check(abs(boss.current_hp-900)<.01 and abs(boss.get_health_fraction()-1)<.001,'Boss starts with enhanced full health')
            check(isinstance(boss.get_controller(),u.FGPatrolController),'Boss receives a live patrol/combat controller')
            check(abs(boss.get_actor_scale3d().x-1.2)<.001,'Boss has a readable larger silhouette')
            if zone//4 not in captured_regions:
                captured_regions.add(zone//4)
                if not pc.is_world_map_open():pc.toggle_world_map()
                pc.select_map_region(zone//4)
                u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/f'RegionalTerrainMap_{zone//4+1}.png').resolve())+' -nosuffix',pc)
                watch_until=now+.3;stage='map_capture';return
            stage='damage'
        if stage=='map_capture':
            if now<watch_until:return
            if pc.is_world_map_open():pc.toggle_world_map()
            if zone==0:
                direction=p.get_actor_location()-boss.get_actor_location();direction.z=0;direction=direction/direction.length()
                p.set_actor_location(ground(w,p,boss.get_actor_location()+direction*1200),False,True)
                pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),boss.get_actor_location()+u.Vector(0,0,100)))
                watch_until=now+4;stage='combat';return
            stage='damage'
        if stage=='combat':
            c=boss.get_controller()
            observed_burst=observed_burst or bool(c and c.combat_target==p and c.get_editor_property('bBurstActive'))
            observed_ammo=observed_ammo or any(g.get_owner()==boss and g.get_bullet_count()<g.get_magazine_size() for g in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterWeapon))
            if now<watch_until:return
            check(observed_burst and observed_ammo,'Boss visibly acquires the player and fires real ammunition')
            u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/'ZoneBossCombat.png').resolve())+' -nosuffix',pc)
            watch_until=now+.3;stage='combat_capture';return
        if stage=='combat_capture':
            if now<watch_until:return
            stage='damage'
        if stage=='damage':
            allies=[n for n in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC) if n!=boss and n.current_hp>0 and n.get_controller()]
            if allies:
                hp=boss.current_hp
                applied=u.GameplayStatics.apply_damage(boss,25,allies[0].get_controller(),allies[0],u.DamageType)
                check(applied==0 and boss.current_hp==hp,'Allied NPC crossfire does not deplete the boss')
            before=boss.current_hp;applied=u.GameplayStatics.apply_damage(boss,100,pc,p,u.DamageType)
            report.setdefault('damage_samples',[]).append({'zone':zone,'before':before,'after':boss.current_hp,'applied':applied,'fraction':boss.get_health_fraction(),'tail':boss.get_damage_trail_fraction()})
            check(before>100 and abs(boss.current_hp-(before-100))<.01 and boss.get_damage_trail_fraction()>boss.get_health_fraction(),'Boss health bar preserves a delayed damage segment')
            watch_until=now+.85;stage='trail';return
        if stage=='trail':
            if now<watch_until:return
            check(abs(boss.get_damage_trail_fraction()-boss.get_health_fraction())<.001,'Boss damage trail converges naturally')
            report['zones'].append({'zone':zone,'name':str(boss.boss_name),'health':boss.current_hp,'spawn_generation':camp.spawn_generation})
            if zone==0:
                old_respawn=camp.respawn_seconds;camp.set_editor_property('respawn_seconds',.7);generation=camp.spawn_generation;dead_controller=boss.get_controller()
                u.GameplayStatics.apply_damage(boss,5000,pc,p,u.DamageType)
                check(boss.current_hp==0,'Boss can be defeated through actual damage')
                direction=d.zones[zone].spawn_location-camp.get_actor_location();direction.z=0;direction=direction/direction.length()
                p.set_actor_location(ground(w,p,camp.get_actor_location()+direction*6500),False,True)
                watch_until=now+1.5;stage='respawn';return
            next_zone(d,pc);return
        if stage=='respawn':
            if now<watch_until or camp.spawn_generation==generation:return
            check(len(camp.get_editor_property('ActiveNPCs'))==1 and camp.spawn_generation==generation+1,'Defeated boss respawns once after the configured cooldown')
            check(not u.SystemLibrary.is_valid(dead_controller),'Boss death releases its controller')
            camp.set_editor_property('respawn_seconds',old_respawn);old_respawn=None
            check(d.travel_to_spawn(pc,zone),'Can leave the boss encounter for the arrival pad')
            watch_until=now+1.2;stage='retire';return
        if stage=='retire':
            if now<watch_until:return
            check(not camp.get_editor_property('ActiveNPCs'),'Distant boss retires when the player leaves')
            next_zone(d,pc)
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
