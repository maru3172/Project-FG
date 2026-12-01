"""Exercise ordinary enemies in all three worlds, including their lifecycle."""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

camp_class=u.load_class(None,'/Script/ProjectFG.FGPatrolCamp')
controller_class=u.load_class(None,'/Script/ProjectFG.FGPatrolController')
director_class=u.load_class(None,'/Script/ProjectFG.FGWorldDirector')
weapon_class=u.load_class(None,'/Script/ProjectFG.ShooterWeapon')
targets=[(1,4),(2,8),(0,0)]
stage='entry';index=-1;expected=-1;deadline=time.monotonic()+120
report={'checks':[],'regions':[]};output=Path(u.Paths.project_saved_dir())/'Codex'/'WorldPatrolVerification.json'
camp=None;old_respawn=None;players=[];observed_burst=False;observed_ammo=False;patrol_moved=False

def check(ok,message):
    assert ok,message
    report['checks'].append(message)

def protect(p,pc):
    if not any(a==p for a in players):players.append(p)
    p.set_editor_property('can_be_damaged',False);p.disable_input(pc);pc.set_ignore_look_input(True)

def travel(pc):
    global index,expected,stage,deadline
    index+=1;expected,zone=targets[index];stage='arrival';deadline=time.monotonic()+120
    if not pc.is_world_map_open():pc.toggle_world_map()
    pc.select_map_region(expected);pc.request_world_travel(zone)

def cleanup(w,p,pc,d):
    if p:p.set_editor_property('can_be_damaged',True)
    if camp and u.SystemLibrary.is_valid(camp) and old_respawn is not None:camp.set_editor_property('RespawnSeconds',old_respawn)
    for player in players:
        try:
            if u.SystemLibrary.is_valid(player):player.set_editor_property('can_be_damaged',True)
        except (TypeError,RuntimeError):pass  # Previous UWorld has already collected this wrapper.
    if d and d.active_region_index==0:d.travel_to_spawn(pc,0)
    if p:p.enable_input(pc)
    if pc:pc.reset_ignore_move_input();pc.reset_ignore_look_input()

def complete(w,p,pc,d,passed,error=None):
    report['passed']=passed
    if error:report['error']=error
    u.unregister_slate_post_tick_callback(handle)
    try:cleanup(w,p,pc,d)
    except Exception:report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2))
    u.log('WORLD_PATROL_VERIFICATION_'+('OK' if passed else 'FAILED')+' '+str(len(report['checks'])))

def ground_position(w,p,xy):
    hit=u.SystemLibrary.line_trace_single(w,xy+u.Vector(0,0,6000),xy-u.Vector(0,0,6000),u.TraceTypeQuery.ECC_VISIBILITY,False,[p],u.DrawDebugTrace.NONE,True)
    assert hit,'Combat observation position must have ground'
    return hit.to_tuple()[4]+u.Vector(0,0,98)

def tick(dt):
    global stage,deadline,camp,old_respawn,watch_until,origins,patrol_moved,observed_burst,observed_ammo,old_controllers,generation
    w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
    p=u.GameplayStatics.get_player_pawn(w,0) if w else None
    pc=u.GameplayStatics.get_player_controller(w,0) if w else None
    d=u.GameplayStatics.get_actor_of_class(w,director_class) if w else None
    try:
        assert time.monotonic()<deadline,'Patrol validation timed out'
        if not w or not p or not pc or not d:return
        now=u.GameplayStatics.get_time_seconds(w)
        if now<1.5:return
        protect(p,pc)
        if stage=='entry':
            check(d.active_region_index==-1,'The atlas entry contains no regional enemies')
            check(not u.GameplayStatics.get_all_actors_of_class(w,camp_class),'Enemy camps only exist inside regional levels')
            travel(pc);return
        if d.active_region_index!=expected:return
        if stage=='arrival':
            camps=[c for c in u.GameplayStatics.get_all_actors_of_class(w,camp_class) if not c.get_editor_property('boss_encounter')]
            check(len(camps)==12,f'Region {expected+1} contains twelve ordinary patrol groups')
            for zone in range(expected*4,expected*4+4):check(sum(c.get_editor_property('ZoneIndex')==zone for c in camps)==3,'Every zone has three dispersed groups')
            check(all(c.has_patrol_navigation() for c in camps),'Baked navigation survives loading the destination')
            active=[npc for c in camps for npc in c.get_editor_property('ActiveNPCs')]
            if not active:return
            check(all(isinstance(npc.get_controller(),u.FGPatrolController) for npc in active),'Spawned enemies use the local patrol controller')
            check(all(npc.get_controller().get_editor_property('CombatTarget') is None for npc in active),'Enemies do not target players at arrival points')
            for npc in active:
                check(min((npc.get_actor_location()-z.spawn_location).length() for z in d.zones if z.region_index==expected)>5500,'Enemy spawn stays clear of all landing pads')
            report['regions'].append({'region':expected,'groups':len(camps),'active_near_arrival':len(active)})
            if index<2:travel(pc);return
            camp=min((c for c in camps if c.get_editor_property('ZoneIndex')==0),key=lambda c:(c.get_actor_location()-p.get_actor_location()).length())
            old_respawn=camp.get_editor_property('RespawnSeconds');origins={npc.get_name():npc.get_actor_location() for npc in camp.get_editor_property('ActiveNPCs')}
            watch_until=now+3;stage='patrol';return
        if stage=='patrol':
            for npc in camp.get_editor_property('ActiveNPCs'):
                if npc.get_name() in origins and (npc.get_actor_location()-origins[npc.get_name()]).length()>30:patrol_moved=True
            if now<watch_until:return
            check(patrol_moved,'Ordinary enemies walk along their navigable patrol area')
            # Observe from the approach side of a camp, outside landing protection.
            anchor=camp.get_actor_location();direction=d.zones[0].spawn_location-anchor;direction.z=0;direction=direction/direction.length()
            position=ground_position(w,p,anchor+direction*1600)
            p.set_actor_location(position,False,True)
            pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),anchor+u.Vector(0,0,100)))
            watch_until=now+6;stage='combat';return
        if stage=='combat':
            active=list(camp.get_editor_property('ActiveNPCs'))
            for npc in active:
                controller=npc.get_controller()
                if controller and controller.get_editor_property('CombatTarget')==p and controller.get_editor_property('bBurstActive'):observed_burst=True
            for gun in u.GameplayStatics.get_all_actors_of_class(w,weapon_class):
                if gun.get_owner() in active and gun.get_bullet_count()<gun.get_magazine_size():observed_ammo=True
            if now<watch_until:return
            check(observed_burst and observed_ammo,'A visible player triggers short bursts and real enemy ammunition consumption')
            u.SystemLibrary.execute_console_command(w,'shot filename='+str((Path(u.Paths.project_dir())/'Saved'/'Codex'/'WorldEnemiesReview.png').resolve())+' -nosuffix',pc)
            watch_until=now+.4;stage='capture';return
        if stage=='capture':
            if now<watch_until:return
            active=list(camp.get_editor_property('ActiveNPCs'))
            camp.set_editor_property('RespawnSeconds',1.0);generation=camp.get_editor_property('SpawnGeneration')
            old_controllers=[npc.get_controller() for npc in active]
            for npc in active:u.GameplayStatics.apply_damage(npc,500,pc,p,u.DamageType)
            d.travel_to_spawn(pc,0);watch_until=now+3;stage='respawn';return
        if stage=='respawn':
            if now<watch_until:return
            check(camp.get_editor_property('SpawnGeneration')>generation and len(camp.get_editor_property('ActiveNPCs'))>0,'A cleared group respawns after its configured cooldown')
            check(all(not u.SystemLibrary.is_valid(c) for c in old_controllers),'Enemy deaths release their AI controllers')
            camp.set_editor_property('RespawnSeconds',old_respawn)
            old_controllers=[npc.get_controller() for npc in camp.get_editor_property('ActiveNPCs')]
            check(d.travel_to_spawn(pc,3),'Player can travel away from a populated patrol area')
            watch_until=now+1;stage='despawn';return
        if stage=='despawn':
            if now<watch_until:return
            check(not camp.get_editor_property('ActiveNPCs'),'Distant groups are retired when every player leaves')
            check(all(not u.SystemLibrary.is_valid(c) for c in old_controllers),'Distance cleanup also releases controllers')
            complete(w,p,pc,d,True)
    except Exception:
        complete(w,p,pc,d,False,traceback.format_exc())

handle=u.register_slate_post_tick_callback(tick)
u.log('WORLD_PATROL_VERIFICATION_STARTED')
