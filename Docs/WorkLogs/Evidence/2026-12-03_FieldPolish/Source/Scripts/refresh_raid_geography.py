"""Editor-only saved terrain update and visible collision cliffs from map mask.

Only owned terrain/road assets, affected scenery instances and FG_TraversalCliff
actors are changed. Each region is saved before continuing. No PIE allowed.
"""
import json
import importlib
import math
from pathlib import Path
import sys
import traceback
import unreal as u

root=Path(u.Paths.project_dir());sys.path.insert(0,str(root/'Scripts'))
import world_layout as w
import patrol_layout as terrain
import raid_geography as geography
import traversal_geometry
importlib.reload(w);importlib.reload(geography);importlib.reload(terrain)
importlib.reload(traversal_geometry)
from traversal_geometry import geometry
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
output=root/'Saved/Codex'/globals().get('output_name','RaidGeography.json')
report={'passed':None,'regions':[]};output.write_text(json.dumps(report),encoding='utf-8')
update_regions=globals().get('regions_to_update',[0,1,2]);region_step=0
stage='load';region=update_regions[0];handle=None


def write():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def restore_scenery(r):
    """Restore instances removed by the rejected subarea prototype, once only."""
    files=list((root/'Saved/Codex').glob('**/FieldRaidSetupHistory/*.json'))
    files+=[p for p in (root/'Saved/Codex').glob('**/*RaidSetup.json')]
    files+=[root/'Saved/Codex/FieldRaidSetup.json'];originals={}
    for file in files:
        if not file.exists():continue
        for entry in json.loads(file.read_text(encoding='utf-8')).get('removed_scenery',[]):
            if entry['region']!=r:continue
            for a in entry['actors']:
                for t in a['transforms']:
                    key=tuple(round(v,2) for v in t['p'][:2])
                    originals.setdefault(a['actor'],{})[key]=t
    restored=0
    for a in actors.get_all_level_actors():
        if a.get_actor_label() not in originals:continue
        component=a.get_editor_property('instances')
        existing={tuple(round(v,2) for v in component.get_instance_transform(i,True).translation.to_tuple()[:2]) for i in range(component.get_instance_count())}
        for key,t in originals[a.get_actor_label()].items():
            if key in existing:continue
            q=u.Quat(*t['q']);component.add_instance(u.Transform(location=u.Vector(*t['p']),rotation=q.rotator(),scale=u.Vector(*t['s'])),True)
            restored+=1
    return restored


def refresh(r):
    only_cliffs=globals().get('cliffs_only',False)
    restored=0 if only_cliffs else restore_scenery(r);count=0;rebased=0
    ground_material=None
    for a in actors.get_all_level_actors():
        label=a.get_actor_label()
        if label.startswith('FG_TraversalCliff_'):actors.destroy_actor(a);continue
        if not label.startswith(f'FG_R{r+1}_'):continue
        if '_Perimeter_' in label:
            i=int(label.rsplit('_',1)[1]);polygon=w.REGIONS[r]['boundary'];first=polygon[i];second=polygon[(i+1)%len(polygon)]
            dx=second[0]-first[0];dy=second[1]-first[1]
            a.set_actor_location(u.Vector((first[0]+second[0])*.5,(first[1]+second[1])*.5,20000),False,True)
            a.set_actor_rotation(u.Rotator(yaw=math.degrees(math.atan2(dy,dx))),False)
            a.set_actor_scale3d(u.Vector((math.hypot(dx,dy)+1000)/100,14,500))
            continue
        if '_Terrain_' in label or '_Road_' in label:
            component=a.static_mesh_component;asset=component.get_editor_property('static_mesh');mesh=u.DynamicMesh()
            if '_Terrain_' in label:ground_material=component.get_material(0)
            if only_cliffs:continue
            rebuild_ground='_Terrain_' in label and globals().get('regenerate_ground',False)
            if rebuild_ground:
                u.GeometryScript_Primitives.append_rectangle_xy(mesh,u.GeometryScriptPrimitiveOptions(),u.Transform(),dimension_x=20000,dimension_y=20000,steps_width=17,steps_height=17)
                result=u.GeometryScriptOutcomePins.SUCCESS
            else:
                _,result=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(asset,mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD())
            assert result==u.GeometryScriptOutcomePins.SUCCESS
            origin=a.get_actor_location()
            for i in range(mesh.get_num_vertex_i_ds()):
                p,valid=mesh.get_vertex_position(i)
                if valid:
                    x=p.x+origin.x;y=p.y+origin.y
                    z=terrain.surface(r,x,y)[0]+8 if '_Road_' in label else w.height(r,x,y)
                    mesh.set_vertex_position(i,u.Vector(p.x,p.y,z-origin.z),True)
            if rebuild_ground:
                remove=[]
                for i in range(mesh.get_num_triangle_i_ds()):
                    tri,valid=mesh.get_triangle_indices(i)
                    if not valid:continue
                    points=[mesh.get_vertex_position(k)[0] for k in [tri.x,tri.y,tri.z]]
                    if not w.contains(w.REGIONS[r]['boundary'],origin.x+sum(p.x for p in points)/3,origin.y+sum(p.y for p in points)/3):remove.append(i)
                if remove:u.GeometryScript_MeshEdits.delete_triangles_from_mesh(mesh,u.GeometryScript_List.convert_array_to_index_list(remove,u.GeometryScriptIndexType.TRIANGLE))
            u.GeometryScript_Normals.set_per_vertex_normals(mesh)
            _,result=u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh,asset,u.GeometryScriptCopyMeshToAssetOptions(enable_recompute_tangents=True),u.GeometryScriptMeshWriteLOD())
            assert result==u.GeometryScriptOutcomePins.SUCCESS
            assert u.EditorAssetLibrary.save_loaded_asset(asset,False);count+=1
        elif label.endswith(('_Trees','_Rocks')):
            if only_cliffs:continue
            component=a.get_editor_property('instances')
            for i in range(component.get_instance_count()):
                t=component.get_instance_transform(i,True);p=t.translation
                desired=terrain.surface(r,p.x,p.y)[0]-35
                if abs(desired-p.z)<.1:continue
                t.translation=u.Vector(p.x,p.y,desired)
                component.update_instance_transform(i,t,True,True,True);rebased+=1
    if not only_cliffs and r==0:
        from field_rows import conform_fields
        conform_fields(r)
    assert ground_material
    # Solid rock faces straddle only blocked-side cells. Their bases extend
    # into terrain, tops exceed jump height, and neighboring faces overlap.
    g=geometry(r);tiles={};primitive=u.GeometryScriptPrimitiveOptions()
    for a,b,n in g['edges']:
        x=(a[0]+b[0])*.5;y=(a[1]+b[1])*.5
        key=(math.floor(x/20000),math.floor(y/20000));mesh=tiles.setdefault(key,u.DynamicMesh())
        za=terrain.surface(r,*a)[0];zb=terrain.surface(r,*b)[0]
        bottom=min(za,zb)-160;top=max(za,zb)+520+140*w.noise(x/1800,y/1800,r+109)
        thickness=420
        transform=u.Transform(location=u.Vector(x+n[0]*(thickness*.5-20),y+n[1]*(thickness*.5-20),(bottom+top)*.5),rotation=u.Rotator(yaw=math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))))
        u.GeometryScript_Primitives.append_box(mesh,primitive,transform,dimension_x=math.dist(a,b)+60,dimension_y=thickness,dimension_z=top-bottom,origin=u.GeometryScriptPrimitiveOriginMode.CENTER)
    for (tx,ty),mesh in tiles.items():
        name=f'SM_TraversalCliff_R{r+1}_{tx}_{ty}';path='/Game/World/FieldRaids/Geography/'+name
        u.GeometryScript_Normals.set_per_face_normals(mesh)
        if u.EditorAssetLibrary.does_asset_exist(path):
            asset=u.load_asset(path)
            _,result=u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh,asset,u.GeometryScriptCopyMeshToAssetOptions(enable_recompute_tangents=True),u.GeometryScriptMeshWriteLOD())
        else:
            opts=u.GeometryScriptCreateNewStaticMeshAssetOptions(enable_collision=True,collision_mode=u.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE,enable_nanite=False)
            asset,result=u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh,path,opts)
        assert result==u.GeometryScriptOutcomePins.SUCCESS
        asset.set_material(0,ground_material);assert u.EditorAssetLibrary.save_loaded_asset(asset,False)
        actor=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(),u.Rotator());actor.set_actor_label(f'FG_TraversalCliff_R{r+1}_{tx}_{ty}')
        actor.set_folder_path('World/TraversalCliffs');actor.tags=['TraversalBoundary']
        actor.static_mesh_component.set_static_mesh(asset);actor.static_mesh_component.set_collision_profile_name('BlockAll')
    assert levels.save_current_level()
    return {'region':r,'terrain_road_assets_updated':count,'restored_scenery':restored,'rebased_instances':rebased,'cliff_tiles':len(tiles),'blocked_edges':len(g['edges'])}


def tick(dt):
    global stage,region,region_step
    try:
        if stage=='busy':return
        if stage=='load':
            stage='busy';assert levels.load_level(w.REGIONS[region]['level']);stage='refresh';return
        stage='busy';report['regions'].append(refresh(region));write();region_step+=1
        if region_step<len(update_regions):region=update_regions[region_step];stage='load';return
        report['passed']=True;write();u.unregister_slate_post_tick_callback(handle)
    except Exception:
        report.update(passed=False,error=traceback.format_exc());write();u.unregister_slate_post_tick_callback(handle);u.log_error(report['error'])


handle=u.register_slate_post_tick_callback(tick)
