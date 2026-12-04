"""Terrain-conforming farm rows clipped from the actual saved ground triangles.

Called by both the world builder and later terrain refreshes. Decorative rows
remain non-colliding, retain their labels/materials, and cannot bridge slopes.
"""
import math


def clip_rectangle(polygon,bounds):
    for axis,edge,sign in [(0,bounds[0],1),(0,bounds[2],-1),(1,bounds[1],1),(1,bounds[3],-1)]:
        result=[]
        if not polygon:return []
        previous=polygon[-1];before=(previous[axis]-edge)*sign>=-1e-7
        for point in polygon:
            inside=(point[axis]-edge)*sign>=-1e-7
            if inside!=before:
                t=(edge-previous[axis])/(point[axis]-previous[axis])
                result.append(tuple(a+(b-a)*t for a,b in zip(previous,point)))
            if inside:result.append(point)
            previous=point;before=inside
        polygon=[]
        for point in result:
            if not polygon or math.dist(point,polygon[-1])>1e-6:polygon.append(point)
        if len(polygon)>1 and math.dist(polygon[0],polygon[-1])<1e-6:polygon.pop()
    return polygon


def terrain_triangles(region,actors):
    import unreal as u
    result=[]
    for actor in actors:
        label=actor.get_actor_label()
        if not label.startswith(f'FG_R{region+1}_Terrain_'):continue
        mesh=u.DynamicMesh();asset=actor.static_mesh_component.get_editor_property('static_mesh')
        _,status=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(asset,mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD())
        assert status==u.GeometryScriptOutcomePins.SUCCESS
        transform=actor.get_actor_transform();vertices={}
        for i in range(mesh.get_num_vertex_i_ds()):
            point,valid=mesh.get_vertex_position(i)
            if valid:vertices[i]=u.MathLibrary.transform_location(transform,point).to_tuple()
        for i in range(mesh.get_num_triangle_i_ds()):
            indices,valid=mesh.get_triangle_indices(i)
            if valid:result.append([vertices[k] for k in [indices.x,indices.y,indices.z]])
    assert result,'No saved terrain triangles'
    return result


def conform_fields(region=0):
    import unreal as u
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    fields=[a for a in actors if a.get_actor_label().startswith(f'FG_R{region+1}_Field_')]
    if not fields:return []
    ground=terrain_triangles(region,actors);report=[]
    for actor in fields:
        center=actor.get_actor_location();bounds=(center.x-3500,center.y-45,center.x+3500,center.y+45)
        vertices=[];triangles=[];uv=[]
        for source in ground:
            if max(p[0] for p in source)<bounds[0] or min(p[0] for p in source)>bounds[2] or max(p[1] for p in source)<bounds[1] or min(p[1] for p in source)>bounds[3]:continue
            polygon=clip_rectangle(source,bounds)
            if len(polygon)<3:continue
            for i in range(1,len(polygon)-1):
                tri=[polygon[0],polygon[i],polygon[i+1]]
                area=(tri[1][0]-tri[0][0])*(tri[2][1]-tri[0][1])-(tri[1][1]-tri[0][1])*(tri[2][0]-tri[0][0])
                if abs(area)<1e-5:continue
                if area<0:tri.reverse()
                start=len(vertices)
                for x,y,z in tri:
                    vertices.append(u.Vector(x-center.x,y-center.y,z+2-center.z));uv.append(u.Vector2D((x-bounds[0])/100,(y-bounds[1])/100))
                triangles.append(u.IntVector(start,start+1,start+2))
        assert triangles,actor.get_actor_label()
        buffers=u.GeometryScriptSimpleMeshBuffers();buffers.set_editor_property('vertices',vertices);buffers.set_editor_property('triangles',triangles);buffers.set_editor_property('uv0',uv)
        mesh=u.DynamicMesh();u.GeometryScript_MeshEdits.append_buffers_to_mesh(mesh,buffers)
        u.GeometryScript_Normals.set_per_vertex_normals(mesh)
        name='SM_Conformed_'+actor.get_actor_label();path='/Game/World/Prototype/Meshes/'+name
        material=actor.static_mesh_component.get_material(0)
        if u.EditorAssetLibrary.does_asset_exist(path):
            asset=u.load_asset(path)
            _,status=u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh,asset,u.GeometryScriptCopyMeshToAssetOptions(enable_recompute_tangents=True),u.GeometryScriptMeshWriteLOD())
        else:
            asset,status=u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh,path,u.GeometryScriptCreateNewStaticMeshAssetOptions(enable_collision=False,enable_nanite=False))
        assert status==u.GeometryScriptOutcomePins.SUCCESS
        asset.set_material(0,material)
        editor=u.get_editor_subsystem(u.StaticMeshEditorSubsystem);settings=editor.get_lod_build_settings(asset,0)
        settings.set_editor_property('distance_field_resolution_scale',0);editor.set_lod_build_settings(asset,0,settings)
        assert u.EditorAssetLibrary.save_loaded_asset(asset,False)
        actor.set_actor_scale3d(u.Vector(1,1,1));actor.set_actor_rotation(u.Rotator(),False)
        actor.static_mesh_component.set_static_mesh(asset);actor.static_mesh_component.set_collision_profile_name('NoCollision');actor.static_mesh_component.set_cast_shadow(False)
        tags=[str(t) for t in actor.tags]
        if 'TerrainConformedField' not in tags:actor.tags=list(actor.tags)+['TerrainConformedField']
        report.append({'actor':actor.get_actor_label(),'asset':path,'triangles':len(triangles),'ground_offset_cm':2})
    return report
