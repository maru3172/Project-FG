"""Refine existing terrain into patrol basins and passes without recreating assets."""
import importlib
from pathlib import Path
import runpy
import sys
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout
importlib.reload(world_layout)
h=runpy.run_path(str(Path(u.Paths.project_dir())/'Scripts'/'setup_world.py'))
layout=h['layout'];surface=h['surface'];levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()


def old_surface(r,x,y):
    step=1250;ox,oy=layout.REGIONS[r]['min'];ax=ox+int((x-ox)//step)*step;ay=oy+int((y-oy)//step)*step
    tx=(x-ax)/step;ty=(y-ay)/step
    sample=(lambda r,x,y:layout.patrol_height(r,x,y,1600,3600)) if has_v2 else (lambda r,x,y:layout.patrol_height(r,x,y,800,2100)) if has_v1 else layout.base_height
    a=sample(r,ax,ay);b=sample(r,ax+step,ay);c=sample(r,ax,ay+step);d=sample(r,ax+step,ay+step)
    return a+(b-a)*tx+(d-b)*ty if tx>ty else a+(d-c)*tx+(c-a)*ty


for r in range(3):
    assert levels.load_level(layout.REGIONS[r]['level'])
    director=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='FG_WorldDirector')
    tags=[str(tag) for tag in director.tags]
    if 'PatrolBasinsV3' in tags:continue
    has_v2='PatrolBasinsV2' in tags
    has_v1='PatrolBasinsV1' in tags
    for actor in actors.get_all_level_actors():
        label=actor.get_actor_label()
        if not label.startswith(f'FG_R{r+1}_'):continue
        if '_Terrain_' in label or '_Road_' in label:
            mesh_asset=actor.static_mesh_component.get_editor_property('static_mesh');mesh=u.DynamicMesh()
            _,result=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(mesh_asset,mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD())
            assert result==u.GeometryScriptOutcomePins.SUCCESS
            origin=actor.get_actor_location()
            for i in range(mesh.get_num_vertex_i_ds()):
                p,valid=mesh.get_vertex_position(i)
                if valid:
                    x=p.x+origin.x;y=p.y+origin.y
                    z=surface(r,x,y)+8 if '_Road_' in label else layout.height(r,x,y)
                    mesh.set_vertex_position(i,u.Vector(p.x,p.y,z),True)
            u.GeometryScript_Normals.set_per_vertex_normals(mesh)
            _,result=u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh,mesh_asset,u.GeometryScriptCopyMeshToAssetOptions(enable_recompute_tangents=True),u.GeometryScriptMeshWriteLOD())
            assert result==u.GeometryScriptOutcomePins.SUCCESS
            assert u.EditorAssetLibrary.save_loaded_asset(mesh_asset,only_if_is_dirty=False)
        elif label.endswith(('_Trees','_Rocks')):
            component=actor.get_editor_property('instances')
            for i in range(component.get_instance_count()):
                t=component.get_instance_transform(i,world_space=True);p=t.translation
                t.translation=u.Vector(p.x,p.y,surface(r,p.x,p.y)-35)
                slope=max(abs(layout.height(r,p.x+625,p.y)-layout.height(r,p.x-625,p.y)),abs(layout.height(r,p.x,p.y+625)-layout.height(r,p.x,p.y-625)))/1250
                if slope>1:t.scale3d=u.Vector()
                component.update_instance_transform(i,t,world_space=True,mark_render_state_dirty=True,teleport=True)
                if label.endswith('_Trees') and t.scale3d.x>0:h['MAP_DETAILS'][r]['trees'].append((p.x,p.y,350*t.scale3d.x))
        elif '_Perimeter_' not in label:
            p=actor.get_actor_location();p.z+=surface(r,p.x,p.y)-old_surface(r,p.x,p.y)
            actor.set_actor_location(p,False,False)
            if any(kind in label for kind in ['Homestead','Roof','Base','Tower','Observation','Ruin','Fallen','Cover','Field']):
                s=actor.get_actor_scale3d();h['MAP_DETAILS'][r]['structures'].append((p.x,p.y,s.x*100,s.y*100,actor.get_actor_rotation().yaw))
    h['map_texture'](r,force=True)
    d=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='FG_WorldDirector')
    regions,zones,roads=h['definitions']()
    d.set_editor_property('regions',regions);d.set_editor_property('zones',zones);d.set_editor_property('roads',roads)
    d.tags=list(d.tags)+['PatrolBasinsV3']
    assert levels.save_current_level()
    u.log(f'PATROL_BASINS_UPDATED region={r+1}')
for path in [r['level'] for r in layout.REGIONS]+['/Game/World/Prototype/Lvl_Regions_Prototype']:
    assert levels.load_level(path)
    d=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='FG_WorldDirector')
    regions,zones,roads=h['definitions']()
    d.set_editor_property('regions',regions);d.set_editor_property('zones',zones);d.set_editor_property('roads',roads)
    assert levels.save_current_level()
u.log('PATROL_TERRAIN_REFRESH_OK')
