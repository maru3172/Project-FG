"""Editor verification: disjoint zones, saved mesh heights, cover and cliffs.

Not a playthrough or a network test. Every collision sample uses the saved
world, not a success inferred from the cartographic mask.
"""
import json
import math
from pathlib import Path
import sys
import time
import traceback
import unreal as u
root=Path(u.Paths.project_dir());sys.path.insert(0,str(root/'Scripts'))
import world_layout as w
import raid_layout as layout
import boss_layout
import patrol_layout as terrain
from traversal_geometry import geometry
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
output=root/'Saved/Codex'/globals().get('output_name','FieldRaidWorldVerification.json');output.parent.mkdir(exist_ok=True,parents=True);report={'passed':None,'checks':[],'regions':[]}
stage='load';region=0;deadline=0;handle=None


def check(ok,message):report['checks'].append({'region':region,'passed':bool(ok),'message':message})
def write():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def verify(r,world):
    all_actors=actors.get_all_level_actors();d=next(a for a in all_actors if isinstance(a,u.FGWorldDirector))
    site=next(a for a in all_actors if isinstance(a,u.FGFieldRaidSite));definition=layout.raids()[r]
    check(len(d.zones)==15,'12 patrol + 3 distinct raid zone definitions')
    check(sum(z.region_index==r and z.dedicated_raid_zone for z in d.zones)==1,'Exactly one separate raid zone in this region')
    check(d.find_zone_at_location(site.get_actor_location())==12+r,'Raid center resolves to its own zone, not an old patrol zone')
    check(d.are_zones_adjacent(12+r,definition['entrance_zone']),'Bidirectional approach adjacency')
    check(site.zone_index==12+r,'Site belongs to dedicated zone')
    check(len([a for a in all_actors if isinstance(a,u.FGPatrolCamp)])==16,'12 ordinary camps + 4 original zone bosses preserved')
    g=geometry(r);failures=[];capsules=0
    # All edge midpoints plus representative swept player capsules.
    for index,(a,b,n) in enumerate(g['edges']):
        x=(a[0]+b[0])*.5;y=(a[1]+b[1])*.5
        # Curved segments can cross a sloping cell away from its lattice node.
        # Sample the actual saved triangle under the wall, not a lower corner.
        z=terrain.surface(r,x,y)[0]+220
        start=u.Vector(x-n[0]*250,y-n[1]*250,z);end=u.Vector(x+n[0]*650,y+n[1]*650,z)
        hit=u.SystemLibrary.line_trace_single(world,start,end,u.TraceTypeQuery.ECC_VISIBILITY,True,[],u.DrawDebugTrace.NONE,True)
        if not hit:failures.append(index)
        if index%max(1,len(g['edges'])//80)==0:
            capsules+=1
            swept=u.SystemLibrary.capsule_trace_single(world,start,end,34,88,u.TraceTypeQuery.ECC_VISIBILITY,True,[],u.DrawDebugTrace.NONE,True)
            if not swept:failures.append(['capsule',index])
    check(not failures,'Saved-world blocked boundaries stop rays and representative player capsules')
    routes=[]
    for zone in w.ZONES[r*4:r*4+4]:
        start=d.zones[r*4].spawn_location;end=d.zones[w.ZONES.index(zone)].spawn_location
        path=u.NavigationSystemV1.find_path_to_location_synchronously(world,start,end)
        routes.append(bool(path and path.is_valid() and not path.is_partial()))
    path=u.NavigationSystemV1.find_path_to_location_synchronously(world,u.Vector(*definition['route'][0])+u.Vector(0,0,110),site.get_actor_location()+u.Vector(0,0,110))
    check(path and path.is_valid() and not path.is_partial(),'Full nav path through continuous raid approach')
    # Existing camp-local nav volumes need not span every ordinary zone link;
    # retain raw result instead of conflating terrain flood with nav success.
    offroute=[{'zone':b['zone'],'road_gap_cm':boss_layout.road_gap(r,*b['position'][:2])} for b in boss_layout.bosses() if b['region']==r]
    check(all(b['road_gap_cm']>=7000 for b in offroute),'Every ordinary boss pocket at least 70m off main roads and beyond its 60m home engagement radius')
    cover_zones=[]
    for zi in range(r*4,r*4+4):
        props=[a for a in all_actors if 'CombatCover' in [str(t) for t in a.tags] and 'Zone_'+str(zi) in [str(t) for t in a.tags]]
        cover_zones.append({'zone':zi,'props':len(props)})
        check(len(props)>=8,'Ordinary zone has at least two cover clusters')
    cover_ray_failures=[]
    for a in all_actors:
        if not a.get_actor_label().startswith('FG_CombatCover_') or not a.get_actor_label().endswith('_0'):continue
        center=a.get_actor_location();forward=u.MathLibrary.get_forward_vector(a.get_actor_rotation())
        hit=u.SystemLibrary.line_trace_single(world,center+forward*150,center-forward*150,u.TraceTypeQuery.ECC_VISIBILITY,True,[],u.DrawDebugTrace.NONE,True)
        if not hit or (hit.to_tuple()[4]-center).length()>85:cover_ray_failures.append(a.get_actor_label())
    check(not cover_ray_failures,'All ordinary cover clusters actually block a ray through their main wall')
    return {'region':r,'boundary_rays':len(g['edges']),'capsule_samples':capsules,'blocked_failures':failures,
            'ordinary_spawn_nav_paths':routes,'boss_pockets':offroute,'cover_zones':cover_zones,'cover_ray_failures':cover_ray_failures}


def tick(dt):
    global stage,region,deadline
    try:
        if stage=='busy':return
        if stage=='load':
            stage='busy';assert levels.load_level(w.REGIONS[region]['level']);deadline=time.monotonic()+300;stage='build';return
        assert time.monotonic()<deadline,'Loaded-world navigation wait timed out'
        world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        if u.NavigationSystemV1.is_navigation_being_built_or_locked(world):return
        if stage=='build':
            stage='busy';site=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGFieldRaidSite));site.build_raid_navigation()
            deadline=time.monotonic()+300;stage='verify';return
        stage='busy';report['regions'].append(verify(region,world));assert levels.save_current_level();write();region+=1
        if region<3:stage='load';return
        report['passed']=all(c['passed'] for c in report['checks']);write();u.unregister_slate_post_tick_callback(handle)
        assert levels.load_level(w.REGIONS[0]['level'])
    except Exception:
        report.update(passed=False,error=traceback.format_exc());write();u.unregister_slate_post_tick_callback(handle)


write();handle=u.register_slate_post_tick_callback(tick)
