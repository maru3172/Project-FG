"""Rebuild the western pass's two chunks, road surface and nearby scenery."""
import importlib
from pathlib import Path
import runpy
import sys
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout
importlib.reload(world_layout)
helpers=runpy.run_path(str(Path(u.Paths.project_dir())/'Scripts'/'setup_world.py'))
layout=helpers['layout'];surface=helpers['surface']
levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
assert not levels.is_in_play_in_editor()
assert levels.load_level(layout.REGIONS[1]['level'])


def rewrite(path,location):
    asset=u.load_asset(path);mesh=u.DynamicMesh()
    _,outcome=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(asset,mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD())
    assert outcome==u.GeometryScriptOutcomePins.SUCCESS
    for i in range(mesh.get_num_vertex_i_ds()):
        p,valid=mesh.get_vertex_position(i)
        if not valid:continue
        x=p.x+location[0];y=p.y+location[1]
        z=surface(1,x,y)+8 if 'Road' in path else layout.height(1,x,y)
        mesh.set_vertex_position(i,u.Vector(p.x,p.y,z),True)
    u.GeometryScript_Normals.set_per_vertex_normals(mesh)
    _,outcome=u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh,asset,u.GeometryScriptCopyMeshToAssetOptions(enable_recompute_tangents=True),u.GeometryScriptMeshWriteLOD())
    assert outcome==u.GeometryScriptOutcomePins.SUCCESS
    assert u.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)


base='/Game/World/Prototype/Meshes/'
for iy in [8,9]:rewrite(base+f'SM_Ground_{layout.VERSION}_R2_1_{iy}',(-47500,-107500+iy*20000+10000))
road=next(r for r in layout.ROADS if r['region']==1)
rewrite(base+f'SM_Road_{layout.VERSION}_R2_1',road['xy'][0])
actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
for actor in actors:
    label=actor.get_actor_label()
    if label in ['FG_R2_Trees','FG_R2_Rocks']:
        component=actor.get_editor_property('instances')
        for i in range(component.get_instance_count()):
            transform=component.get_instance_transform(i,world_space=True)
            point=transform.translation
            if abs(point.x+48825)<7500 and abs(point.y-67725)<7500:
                transform.translation=u.Vector(point.x,point.y,surface(1,point.x,point.y)-35)
                component.update_instance_transform(i,transform,world_space=True,mark_render_state_dirty=True,teleport=True)
            if label=='FG_R2_Trees':helpers['MAP_DETAILS'][1]['trees'].append((point.x,point.y,350*transform.scale3d.x))
    if label.startswith('FG_R2_') and any(kind in label for kind in ['Base','Tower','Observation','Cover']):
        p=actor.get_actor_location();s=actor.get_actor_scale3d()
        helpers['MAP_DETAILS'][1]['structures'].append((p.x,p.y,s.x*100,s.y*100,actor.get_actor_rotation().yaw))
helpers['map_texture'](1,force=True)
assert levels.save_current_level()
levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype')
u.log('SNOW_PASS_REFINEMENT_OK')
