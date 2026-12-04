"""Read actual saved buildings/scenery for flat regional and local cartography.

Footprints use transformed mesh bounds; trees/rocks use bound ellipses. This is
an authored static map, not live destruction or dynamic collision rendering.
"""
import json,math,traceback
from pathlib import Path
import unreal as u
root=Path(u.Paths.project_dir());levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
target=root/'Config/MapLandmarks.json';report={'passed':None,'regions':[],'method':'Actual level static mesh bounds projected into XY; scenery instance positions and radii','limits':'Static cartography; bounds approximate curved mesh silhouettes and do not track runtime destruction'}
def hull(points):
    pts=sorted(set((round(p[0],2),round(p[1],2)) for p in points))
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    lo=[];hi=[]
    for p in pts:
        while len(lo)>=2 and cross(lo[-2],lo[-1],p)<=0:lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi)>=2 and cross(hi[-2],hi[-1],p)<=0:hi.pop()
        hi.append(p)
    return lo[:-1]+hi[:-1]
def footprint(component,label,kind):
    mesh=component.get_editor_property('static_mesh')
    if not mesh:return None
    b=mesh.get_bounding_box();t=component.get_world_transform();points=[t.transform_location(u.Vector(x,y,z)) for x in [b.min.x,b.max.x] for y in [b.min.y,b.max.y] for z in [b.min.z,b.max.z]]
    return {'kind':kind,'label':label,'polygon':hull([(p.x,p.y) for p in points]),'height_cm':max(p.z for p in points)-min(p.z for p in points)}
try:
    for r in range(3):
        assert levels.load_level(f'/Game/World/Prototype/Levels/Lvl_Region{r+1:02d}')
        entries=[];beacons=[]
        for a in actors.get_all_level_actors():
            label=a.get_actor_label();tags=[str(t) for t in a.tags]
            if isinstance(a,u.StaticMeshActor):
                if 'SpawnBeacon' in label:
                    c=a.static_mesh_component;beacons.append({'label':label,'before':str(c.get_collision_enabled())});c.set_collision_profile_name('NoCollision');continue
                if label.startswith('FG_TraversalCliff_') or '_Terrain_' in label or '_Road_' in label or '_Perimeter_' in label:continue
                kind='field' if '_Field_' in label else 'wall' if 'Cover' in label else 'building'
                if not any(t in label for t in ['Homestead','Roof','Base_','Tower','Observation','Ruin','Fallen','Cover','_Field_']) and 'RaidDressing' not in tags:continue
                item=footprint(a.static_mesh_component,label,kind)
                if item:entries.append(item)
            elif isinstance(a,u.FGWorldScenery):
                c=a.get_editor_property('instances');mesh=c.get_editor_property('static_mesh')
                if not mesh:continue
                b=mesh.get_bounding_box();extent=(b.max-b.min)*.5;center=(b.max+b.min)*.5
                kind='tree' if label.endswith('_Trees') else 'rock'
                for i in range(c.get_instance_count()):
                    t=c.get_instance_transform(i,True);p=t.transform_location(center)
                    rx=abs(extent.x*t.scale3d.x);ry=abs(extent.y*t.scale3d.y)
                    if kind=='rock' and max(rx,ry)<200:continue
                    entries.append({'kind':kind,'center':[round(p.x,2),round(p.y,2)],'radius':[round(rx,2),round(ry,2)],'yaw':round(t.rotation.rotator().yaw,2)})
            elif isinstance(a,u.FGFieldRaidSite):
                for c in a.get_components_by_class(u.StaticMeshComponent):
                    if not c.get_editor_property('hidden_in_game'):
                        item=footprint(c,label+'_'+c.get_name(),'wall')
                        if item:entries.append(item)
        assert levels.save_current_level();assert levels.load_level(f'/Game/World/Prototype/Levels/Lvl_Region{r+1:02d}')
        after=[a.static_mesh_component.get_collision_profile_name() for a in actors.get_all_level_actors() if isinstance(a,u.StaticMeshActor) and 'SpawnBeacon' in a.get_actor_label()]
        assert len(after)==8 and all(str(p)=='NoCollision' for p in after),'Saved beacon profile must remain nonblocking after level reload'
        report['regions'].append({'region':r,'entries':entries,'counts':{k:sum(e['kind']==k for e in entries) for k in ['building','wall','rock','tree','field']},'beacons_repaired':beacons,'beacon_reload_passed':True})
    report['passed']=True;target.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    u.log('MAP_LANDMARK_EXPORT_PASSED')
except Exception:
    report.update(passed=False,error=traceback.format_exc());(root/'Saved/Codex/HoverBike/LandmarkExportFailure.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');raise
