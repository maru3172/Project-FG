"""Full editor: repair curved approach ownership and verify natively.

No geometry/material/nav/texture mutation. Saves only Director zone definitions.
Before measurements use the loaded old assets; after uses FindZoneAtLocation.
"""
import importlib,json,math,sys,traceback
from pathlib import Path
import unreal as u
assert '-run=' not in u.SystemLibrary.get_command_line().lower(),'Use the full editor; LevelEditorSubsystem is unsafe in this commandlet environment'
root=Path(u.Paths.project_dir());sys.path.insert(0,str(root/'Scripts'))
import world_layout as w,raid_geography as geography
importlib.reload(geography)
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
output=root/'Saved/Codex/FieldPolish/RouteOwnershipRepair.json';report={'passed':None,'levels':[],'checks':[],'mode':u.SystemLibrary.get_command_line().find('-run=')>=0}
def write():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def points(data):
    result=[]
    for a,b in zip(data['route_xy'],data['route_xy'][1:]):
        count=max(1,math.ceil(math.dist(a,b)/500))
        for i in range(count):
            t=i/count;result.append(u.Vector(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,data['position'][2]+96))
    result.append(u.Vector(*data['position'])+u.Vector(0,0,96));return result
try:
    write()
    for index,path in enumerate([r['level'] for r in w.REGIONS]+['/Game/World/Prototype/Lvl_Regions_Prototype']):
        assert levels.load_level(path)
        director=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector));zones=list(director.zones);entry={'path':path,'before':{},'after':{}}
        r=director.active_region_index
        if r>=0:
            route=points(geography.DEFINITIONS[r]);before=[director.find_zone_at_location(p) for p in route]
            entry['before']={'route_samples':len(before),'unowned':sum(x<0 for x in before),'zones':before}
        for data in geography.DEFINITIONS:
            region=data['region'];polygon=geography.boundary(region);vectors=[u.Vector2D(*p) for p in polygon]
            for i in range(region*4,region*4+4):
                z=zones[i];z.set_editor_property('excluded_boundary',vectors);zones[i]=z
            z=zones[data['zone']]
            z.set_editor_property('boundary',vectors)
            z.set_editor_property('minimum',u.Vector2D(*(min(p[i] for p in polygon) for i in range(2))))
            z.set_editor_property('maximum',u.Vector2D(*(max(p[i] for p in polygon) for i in range(2))))
            z.set_editor_property('area_square_meters',w.area(polygon)/10000);zones[data['zone']]=z
        director.set_editor_property('zones',zones)
        if r>=0:
            after=[director.find_zone_at_location(p) for p in route];spawn_checks=[];event_checks=[];camp_checks=[]
            for zi in range(r*4,r*4+4):
                spawn_checks.append(director.find_zone_at_location(director.zones[zi].spawn_location)==zi)
                event_checks.append(director.find_zone_at_location(director.zones[zi].event_location)==zi)
            for camp in (a for a in actors.get_all_level_actors() if isinstance(a,u.FGPatrolCamp)):
                camp_checks.append({'actor':camp.get_actor_label(),'expected':camp.zone_index,'actual':director.find_zone_at_location(camp.get_actor_location())})
            entry['after']={'unowned':sum(x<0 for x in after),'all_approach_in_raid':all(x==12+r for x in after),'zones':after,'spawns':spawn_checks,'events':event_checks,'camps':camp_checks}
            for ok,message in [(all(x==12+r for x in after),'Whole approach resolves to its own dedicated raid zone'),(all(spawn_checks),'Four original spawns keep their own zones'),(all(event_checks),'Four original events keep their own zones'),(all(c['expected']==c['actual'] for c in camp_checks),'All patrols and ordinary bosses keep their original zones')]:report['checks'].append({'region':r,'passed':bool(ok),'message':message})
        assert levels.save_current_level();report['levels'].append(entry);write()
    report['passed']=all(c['passed'] for c in report['checks']);write();assert report['passed']
    u.log('ROUTE_OWNERSHIP_REPAIR_PASSED')
except Exception:
    report.update(passed=False,error=traceback.format_exc());write();raise
