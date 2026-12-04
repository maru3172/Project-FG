"""Verify separate UWorld travel and ensure neighboring regions are not loaded."""
import json
from pathlib import Path
import time
import traceback
import unreal as u

director_class=u.load_class(None,'/Script/ProjectFG.FGWorldDirector')
report={'checks':[],'regions':[]}
targets=[(0,0),(1,6),(2,11),(0,3)]
index=-1;expected=-1;stage='entry';deadline=time.monotonic()+90;previous_clock=-1
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','RegionalTravelVerification.json')
output.parent.mkdir(parents=True,exist_ok=True)
output.write_text(json.dumps(dict(report,passed=None)),encoding='utf-8')
performance=u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
old_throttle=performance.get_editor_property('bThrottleCPUWhenNotForeground')
performance.set_editor_property('bThrottleCPUWhenNotForeground',False)


def check(ok,message):
    assert ok,message
    report['checks'].append(message)


def request(pc,d):
    global index,expected,stage,deadline,previous_clock
    previous_clock=d.get_world_time()
    index+=1;deadline=time.monotonic()+90
    if index==len(targets):
        u.GameplayStatics.open_level(d,'/Game/World/Prototype/Lvl_Regions_Prototype')
        expected=-1;stage='return';return
    expected,zone=targets[index]
    if not pc.is_world_map_open():pc.toggle_world_map()
    pc.select_map_region(expected);pc.request_world_travel(zone)
    stage='arrival'


def tick(dt):
    global stage,handle
    try:
        assert time.monotonic()<deadline,'Regional travel did not finish before the timeout.'
        w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
        if not w:return
        d=u.GameplayStatics.get_actor_of_class(w,director_class)
        pc=u.GameplayStatics.get_player_controller(w,0)
        p=u.GameplayStatics.get_player_pawn(w,0)
        if not d or not pc or not p or u.GameplayStatics.get_time_seconds(w)<.7:return
        if stage=='entry':
            check(d.active_region_index==-1 and pc.is_world_map_open() and pc.get_map_region()==-1,'Atlas entry opens the global map without loading a regional terrain')
            check(len({str(r.level_name) for r in d.regions})==3,'All three regions use separate level assets')
            check(len({(r.maximum.x-r.minimum.x,r.maximum.y-r.minimum.y) for r in d.regions})==3,'Every region has its own dimensions and aspect ratio')
            request(pc,d);return
        if d.active_region_index!=expected:return
        if stage=='arrival':
            region,zone=targets[index]
            check(d.get_player_zone(pc)==zone,f'Region {region+1} loads at the selected zone {zone+1}, including non-default arrivals')
            check(f'Lvl_Region{region+1:02d}' in w.get_path_name(),'Travel replaces the active UWorld with the destination region level')
            terrain=[a.get_actor_label() for a in u.GameplayStatics.get_all_actors_of_class(w,u.StaticMeshActor) if '_Terrain_' in a.get_actor_label()]
            check(bool(terrain) and all(label.startswith(f'FG_R{region+1}_') for label in terrain),'Only the active region terrain is present; other regions cannot be seen')
            check(d.get_world_time()>=previous_clock,'Public event clock continues across regional level loads')
            samples=0
            for road in d.roads:
                if d.zones[road.from_zone].region_index!=region:continue
                for point in road.points:
                    hit=u.SystemLibrary.line_trace_single(w,point+u.Vector(0,0,30000),point-u.Vector(0,0,30000),u.TraceTypeQuery.ECC_VISIBILITY,False,[p],u.DrawDebugTrace.NONE,True)
                    check(hit is not None,'Regional route has physical ground')
                    normal=hit.to_tuple()[7].z
                    if normal<=.7:report['blocked_route']={'region':region,'point':point.to_tuple(),'normal_z':normal}
                    check(normal>.7,'Regional route remains walkable over its landforms')
                    samples+=1
            report['regions'].append({'region':region,'zone':zone,'terrain_chunks':len(terrain),'road_samples':samples})
            request(pc,d);return
        if stage=='return' and pc.is_world_map_open():
            check(pc.get_map_region()==-1,'Returning to the entry scene restores the full-world map')
            report['passed']=True
            output.write_text(json.dumps(report,indent=2),encoding='utf-8')
            performance.set_editor_property('bThrottleCPUWhenNotForeground',old_throttle)
            u.unregister_slate_post_tick_callback(handle)
            u.log('REGIONAL_TRAVEL_VERIFICATION_OK '+str(len(report['checks']))+' checks')
    except Exception:
        report['passed']=False;report['error']=traceback.format_exc()
        output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        performance.set_editor_property('bThrottleCPUWhenNotForeground',old_throttle)
        u.unregister_slate_post_tick_callback(handle)
        u.log_error('REGIONAL_TRAVEL_VERIFICATION_FAILED '+report['error'])


handle=u.register_slate_post_tick_callback(tick)
u.log('REGIONAL_TRAVEL_VERIFICATION_STARTED')
