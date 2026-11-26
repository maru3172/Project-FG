"""Integration checks in Lvl_Regions_Prototype PIE; cleans up test population."""
import json
import math
from pathlib import Path
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert w,'Start PIE in the regional prototype.'
pc=u.GameplayStatics.get_player_controller(w,0)
p=u.GameplayStatics.get_player_pawn(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.load_class(None,'/Script/ProjectFG.FGWorldDirector'))
assert d
state={'checks':[],'details':{}}
fixtures=[]
origin=p.get_actor_location()
events_original=list(d.get_editor_property('public_events'))
performance=u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
throttle=performance.get_editor_property('bThrottleCPUWhenNotForeground')
performance.set_editor_property('bThrottleCPUWhenNotForeground',False)
p.disable_input(pc)
output=Path(u.Paths.project_saved_dir())/'Codex'/'WorldVerification.json'


def check(ok,message):
    assert ok,message
    state['checks'].append(message)


def retire(actor):
    if not u.SystemLibrary.is_valid(actor): return
    # AController deliberately ignores the Blueprint DestroyActor wrapper.
    # Lifespan expiry calls native Destroy and releases its PlayerState.
    if isinstance(actor,u.PlayerController): actor.set_life_span(.01)
    else: actor.destroy_actor()


def geography():
    check(len(d.regions)==3 and len(d.zones)==12,'Three regions each contain four zones')
    check(len(d.roads)>=12,'Regional road networks include distinct routes and local branches')
    areas=[]
    for r in range(3):
        zones=[(i,z) for i,z in enumerate(d.zones) if z.region_index==r]
        check(len(zones)==4,f'Region {r+1} contains four zones')
        region=d.regions[r]
        check(len(region.boundary)>8 and str(region.level_name)!='None',f'Region {r+1} has a real silhouette and a separate level')
        visited={zones[0][0]}
        for _ in range(4):
            for i in list(visited): visited.update(d.zones[i].neighbors)
        check(visited==set(i for i,z in zones),f'Region {r+1} road graph connects every zone')
        for i,z in zones:
            if r==d.active_region_index:check(d.find_zone_at_location(z.spawn_location)==i,f'Zone {i+1} arrival point belongs to its own zone')
            area=z.area_square_meters/1e6
            areas.append(area)
    check(min(areas)>.4 and max(areas)-min(areas)>.3,'Zone footprints are large and vary in size')
    state['details']['zone_areas_km2']=areas
    for road in d.roads:
        check(road.from_zone==road.to_zone or d.are_zones_adjacent(road.from_zone,road.to_zone),'Road endpoints are adjacent zones or an internal branch')
        check(d.zones[road.from_zone].region_index==d.zones[road.to_zone].region_index,'Road remains inside its region')
        if d.zones[road.from_zone].region_index!=d.active_region_index:continue
        for point in road.points:
            hit=u.SystemLibrary.line_trace_single(w,point+u.Vector(0,0,20000),point-u.Vector(0,0,20000),u.TraceTypeQuery.TRACE_TYPE_QUERY1,False,[],u.DrawDebugTrace.NONE,True)
            check(hit is not None,'Road has continuous physical ground')
            values=hit.to_tuple()
            normal=values[7]
            check(normal.z>.70,'Road ground has a walkable surface normal')


def map_navigation():
    if pc.is_world_map_open():pc.toggle_world_map()
    check(d.travel_to_spawn(pc,0),'Regional arrival point accepts a same-level fast travel')
    d.refresh_membership()
    check(d.get_player_zone(pc)==0,'Walking position determines initial zone membership')
    pc.toggle_world_map()
    check(pc.is_world_map_open() and pc.get_map_region()==0,'M opens the actual current region')
    before=p.get_actor_location()
    pc.browse_next_region()
    check(pc.get_map_region()==1 and p.get_actor_location()==before,'E browses a neighboring region without moving')
    pc.browse_previous_region()
    check(pc.get_map_region()==0,'Q returns to the previous neighboring region')
    pc.browse_previous_region()
    check(pc.get_map_region()==0,'Region browsing stops at the first region')
    pc.show_world_overview()
    check(pc.get_map_region()==-1,'S opens the whole-world overview')
    pc.show_current_region()
    check(pc.get_map_region()==0,'W restores the actual current region')
    pc.select_map_region(2)
    check(pc.get_map_region()==2 and p.get_actor_location()==before,'Overview region selection only changes the displayed map')
    pc.request_world_travel(999)
    check(pc.is_world_map_open() and p.get_actor_location()==before,'Invalid spawn request is rejected')
    pc.select_map_region(0)
    pc.request_world_travel(2)
    check(not pc.is_world_map_open() and d.get_player_zone(pc)==2,'Selecting a valid regional spawn travels and closes the map')
    pc.toggle_world_map()
    check(pc.get_map_region()==0,'Reopening the map uses the actual region, not the browsed region')
    pc.toggle_world_map()
    p.disable_input(pc)
    check(d.travel_to_spawn(pc,0),'Server can return to the initial arrival point')


def population():
    u.SystemLibrary.execute_console_command(w,'EnableCheats',pc)
    for i in range(41):
        before={a.get_name() for a in u.GameplayStatics.get_all_actors_of_class(w,u.PlayerController)}
        u.SystemLibrary.execute_console_command(w,'Summon /Script/Engine.PlayerController',pc)
        bot=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.PlayerController) if a.get_name() not in before)
        fixtures.append(bot)
        before={a.get_name() for a in u.GameplayStatics.get_all_actors_of_class(w,u.DefaultPawn)}
        u.SystemLibrary.execute_console_command(w,'Summon /Script/Engine.DefaultPawn',pc)
        pawn=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.DefaultPawn) if a.get_name() not in before)
        fixtures.append(pawn)
        pawn.set_actor_enable_collision(False)
        pawn.set_actor_location(d.zones[0].spawn_location+u.Vector(0,0,8000),False,False)
        bot.possess(pawn)
        check(bot.get_editor_property('player_state') is not None,'Test population receives an authoritative player state')
    d.refresh_membership()
    counts=[d.get_phase_population(0,i) for i in range(3)]
    check(sorted(counts)==[2,20,20],'A population of 42 splits into 20 / 20 / 2')
    state['details']['population_counts']=counts
    check(d.travel_to_spawn(pc,1),'Adjacent zone arrival assigns a destination phase')
    check(d.get_player_zone(pc)==1 and d.get_phase_population(1,d.get_player_phase(pc))==1,'Zone membership changes independently of the previous zone population')
    for actor in reversed(fixtures):
        retire(actor)
    d.travel_to_spawn(pc,0)


def population_released():
    d.refresh_membership()
    check(len(d.members)==1,'Disconnected players release their phase slots')
    fixtures.clear()


def begin_event():
    global site,old_capture
    site=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.load_class(None,'/Script/ProjectFG.FGPublicEventSite')) if a.get_editor_property('zone_index')==0)
    old_capture=site.get_editor_property('capture_seconds')
    site.set_editor_property('capture_seconds',.75)
    now=d.get_world_time()
    events=[]
    for original in events_original:
        event=u.FGPublicEvent()
        for key,value in dict(region_index=original.region_index,sequence=original.sequence+100,zone_index=0 if original.region_index==0 else -1,start_time=now-.1 if original.region_index==0 else now+100,end_time=now+2.5 if original.region_index==0 else now+200).items(): event.set_editor_property(key,value)
        events.append(event)
    d.set_editor_property('public_events',events)
    p.set_actor_location(d.zones[0].event_location+u.Vector(0,0,110),False,False)
    d.refresh_membership()


def begin_walk():
    road=d.roads[0]
    a,b=next((a,b) for a,b in zip(road.points,road.points[1:]) if d.find_zone_at_location(a)==road.from_zone and d.find_zone_at_location(b)==road.to_zone)
    lo,hi=0,1
    for _ in range(18):
        mid=(lo+hi)/2
        if d.find_zone_at_location(a+(b-a)*mid)==road.from_zone:lo=mid
        else:hi=mid
    crossing=a+(b-a)*((lo+hi)/2)
    direction=(b-a);direction.z=0;direction=direction/direction.length()
    start=crossing-direction*900
    hit=u.SystemLibrary.line_trace_single(w,start+u.Vector(0,0,20000),start-u.Vector(0,0,20000),u.TraceTypeQuery.TRACE_TYPE_QUERY1,False,[p],u.DrawDebugTrace.NONE,True)
    position=hit.to_tuple()[4]+u.Vector(0,0,110)
    p.set_actor_location(position,False,False)
    pc.set_control_rotation(u.Rotator(yaw=math.degrees(math.atan2(direction.y,direction.x))))
    d.refresh_membership()
    check(d.get_player_zone(pc)==road.from_zone,'Walking test begins on the near side of the road boundary')
    state['walk_origin']=[position.x,position.y,position.z]
    state['drive']=True


def finish_walk():
    state['drive']=False;p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
    check(d.get_player_zone(pc)==d.roads[0].to_zone,'Walking along the road naturally enters the adjacent zone')
    distance=(p.get_actor_location()-u.Vector(*state['walk_origin'])).length()
    check(900<distance<4000,'Boundary crossing preserves continuous movement without teleporting')
    d.travel_to_spawn(pc,0)


def event_active():
    check(d.is_event_active(0),'Public event becomes active against the server clock')
    check(site.get_progress(d.get_player_phase(pc))>=1,'Remaining at the public signal completes the phase objective')


def event_expired():
    check(not d.is_event_active(0),'Public event expires and schedules the next event')
    check(any(e.region_index==0 and e.start_time>d.get_world_time() for e in d.public_events),'Public event scheduling is periodic')


def cleanup():
    state['drive']=False;p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
    for actor in reversed(fixtures):
        retire(actor)
    if 'site' in globals(): site.set_editor_property('capture_seconds',old_capture)
    d.set_editor_property('public_events',events_original)
    if pc.is_world_map_open(): pc.toggle_world_map()
    p.set_actor_location(origin,False,False)
    d.refresh_membership()
    p.enable_input(pc)
    performance.set_editor_property('bThrottleCPUWhenNotForeground',throttle)


steps=[(.8,geography),(.1,map_navigation),(.2,population),(.4,population_released),(.2,begin_walk),(5,finish_walk),(.2,begin_event),(1.5,event_active),(1.5,event_expired)]
index=0;last=u.GameplayStatics.get_time_seconds(w);elapsed=0


def tick(delta):
    global index,last,elapsed
    try:
        now=u.GameplayStatics.get_time_seconds(w);elapsed+=now-last;last=now
        if state.get('drive'): p.do_move(0,1)
        delay,action=steps[index]
        if elapsed<delay: return
        action();index+=1;elapsed=0
        if index==len(steps):
            state['passed']=True;cleanup()
            output.write_text(json.dumps(state,indent=2),encoding='utf-8')
            u.log('WORLD_VERIFICATION_OK '+str(len(state['checks']))+' checks')
            u.unregister_slate_post_tick_callback(handle)
    except Exception:
        state['passed']=False;state['error']=traceback.format_exc()
        cleanup();output.write_text(json.dumps(state,indent=2),encoding='utf-8')
        u.log_error('WORLD_VERIFICATION_FAILED '+state['error'])
        u.unregister_slate_post_tick_callback(handle)


handle=u.register_slate_post_tick_callback(tick)
u.log('WORLD_VERIFICATION_STARTED')
