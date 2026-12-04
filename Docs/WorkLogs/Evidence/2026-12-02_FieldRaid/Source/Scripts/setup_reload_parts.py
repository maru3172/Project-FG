"""Separate the existing weapon geometry into functioning reload parts in UE 5.8."""
import json
from pathlib import Path
import unreal as ue

BASE='/Game/Variant_Shooter/GunFeel'
PIVOTS={'Rifle':ue.Vector(0,14.5,1.1),'Pistol':ue.Vector(0,-1.25,0.8),'GrenadeLauncher':ue.Vector(0,14.3199,8.3295)}


def source_mesh(name):
    mesh=ue.DynamicMesh()
    _,result=ue.GeometryScript_AssetUtils.copy_mesh_from_skeletal_mesh(ue.load_asset('/Game/Weapons/'+name+'/Meshes/SKM_'+name),mesh,ue.GeometryScriptCopyMeshFromAssetOptions(request_tangents=True),ue.GeometryScriptMeshReadLOD())
    assert result==ue.GeometryScriptOutcomePins.SUCCESS
    return mesh


def save_mesh(mesh,name,material,collision=False):
    path=BASE+'/Meshes/'+name
    if ue.EditorAssetLibrary.does_asset_exist(path): return ue.load_asset(path)
    options=ue.GeometryScriptCreateNewStaticMeshAssetOptions(enable_collision=collision,enable_nanite=False,enable_recompute_normals=False,enable_recompute_tangents=False)
    asset,result=ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh,path,options)
    assert result==ue.GeometryScriptOutcomePins.SUCCESS
    asset.set_material(0,material)
    if collision:
        editor=ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
        editor.add_simple_collisions(asset,ue.ScriptCollisionShapeType.BOX)
    ue.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)
    return asset


def build_weapon(name):
    original=ue.load_asset('/Game/Weapons/'+name+'/Meshes/SKM_'+name)
    material=original.get_editor_property('materials')[0].material_interface
    mesh=source_mesh(name)
    vertex_part={}
    for i in range(mesh.get_num_vertex_i_ds()):
        point,valid=mesh.get_vertex_position(i)
        if not valid: continue
        _,weight,has_weights=mesh.get_largest_vertex_bone_weight(i)
        if name=='Rifle':
            part=1 if 9.5<=point.y<=19.2 and point.z<=1.41 and abs(point.x)<1.4 else 0
        elif name=='Pistol':
            part=1 if weight.bone_index==5 else 2 if weight.bone_index in (2,3) else 0
        else:
            part=1 if weight.bone_index==4 else 0
        vertex_part[i]=part
    groups={0:[],1:[],2:[]}
    for i in range(mesh.get_num_triangle_i_ds()):
        tri,valid=mesh.get_triangle_indices(i)
        if not valid: continue
        parts=[vertex_part[x] for x in (tri.x,tri.y,tri.z)]
        part=parts[0] if parts.count(parts[0])>=2 else parts[1]
        groups[part].append(i)
    all_ids=sum(groups.values(),[])
    assets={}
    for part,label in [(0,'Body'),(1,'Magazine' if name!='GrenadeLauncher' else 'Chamber'),(2,'Slide')]:
        if not groups[part]: continue
        path=BASE+'/Meshes/SM_'+name+'_'+label
        if ue.EditorAssetLibrary.does_asset_exist(path):
            assets[label]=path
            continue
        copy=source_mesh(name)
        keep=set(groups[part])
        remove=ue.GeometryScript_List.convert_array_to_index_list([i for i in all_ids if i not in keep],ue.GeometryScriptIndexType.TRIANGLE)
        ue.GeometryScript_MeshEdits.delete_triangles_from_mesh(copy,remove)
        if part:
            pivot=PIVOTS[name] if part==1 else ue.Vector(0,8.4587,9.6891)
            ue.GeometryScript_MeshTransforms.translate_mesh(copy,-pivot)
        save_mesh(copy,'SM_'+name+'_'+label,material,part==1 and name!='GrenadeLauncher')
        assets[label]=path
    return {'assets':assets,'triangles':{str(k):len(v) for k,v in groups.items()}}


def simple_material(name,color,metallic,roughness):
    path=BASE+'/Materials/'+name
    if ue.EditorAssetLibrary.does_asset_exist(path): return ue.load_asset(path)
    mat=ue.AssetToolsHelpers.get_asset_tools().create_asset(name,BASE+'/Materials',ue.Material,ue.MaterialFactoryNew())
    lib=ue.MaterialEditingLibrary
    value=lib.create_material_expression(mat,ue.MaterialExpressionConstant3Vector)
    value.set_editor_property('constant',ue.LinearColor(*color,1))
    lib.connect_material_property(value,'',ue.MaterialProperty.MP_BASE_COLOR)
    for prop,x in [(ue.MaterialProperty.MP_METALLIC,metallic),(ue.MaterialProperty.MP_ROUGHNESS,roughness)]:
        node=lib.create_material_expression(mat,ue.MaterialExpressionConstant)
        node.set_editor_property('r',x)
        lib.connect_material_property(node,'',prop)
    lib.recompile_material(mat)
    ue.EditorAssetLibrary.save_loaded_asset(mat,only_if_is_dirty=False)
    return mat


def build_grenade_round():
    path=BASE+'/Meshes/SM_GrenadeRound'
    if ue.EditorAssetLibrary.does_asset_exist(path): return
    brass=simple_material('M_GrenadeBrass',(0.36,0.21,0.065),0.78,0.32)
    nose=simple_material('M_GrenadeNose',(0.035,0.065,0.045),0.3,0.42)
    mesh=ue.DynamicMesh()
    opts=ue.GeometryScriptPrimitiveOptions()
    ue.GeometryScript_Primitives.append_cylinder(mesh,opts,ue.Transform(location=ue.Vector(0,0,-4.5)),radius=1.9,height=6.5,radial_steps=24)
    start=mesh.get_num_triangle_i_ds()
    ue.GeometryScript_Primitives.append_sphere_lat_long(mesh,opts,ue.Transform(location=ue.Vector(0,0,1.4),scale=ue.Vector(1,1,1.4)),radius=1.85,steps_phi=12,steps_theta=24)
    for i in range(start,mesh.get_num_triangle_i_ds()): mesh.set_triangle_material_id(i,1)
    asset=save_mesh(mesh,'SM_GrenadeRound',brass)
    asset.set_material(1,nose)
    ue.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)


def build_first_person_arms():
    path=BASE+'/Meshes/SKM_FirstPersonArms_Stable'
    if ue.EditorAssetLibrary.does_asset_exist(path): return
    source=ue.load_asset('/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple')
    mesh=ue.DynamicMesh()
    ue.GeometryScript_AssetUtils.copy_mesh_from_skeletal_mesh(source,mesh,ue.GeometryScriptCopyMeshFromAssetOptions(request_tangents=True),ue.GeometryScriptMeshReadLOD())
    bones=ue.GeometryScript_BoneWeights.get_all_bones_info(mesh)[1]
    names={b.index:str(b.name) for b in bones}
    indices={str(b.name):b.index for b in bones}
    keep_vertices=set()
    for i in range(mesh.get_num_vertex_i_ds()):
        _,weight,valid=mesh.get_largest_vertex_bone_weight(i)
        if valid:
            name=names[weight.bone_index]
            if name.startswith(('lowerarm','hand_','index_','middle_','ring_','pinky_','thumb_')): keep_vertices.add(i)
    remove=[]
    for i in range(mesh.get_num_triangle_i_ds()):
        tri,valid=mesh.get_triangle_indices(i)
        if valid and not all(v in keep_vertices for v in (tri.x,tri.y,tri.z)): remove.append(i)
    ue.GeometryScript_MeshEdits.delete_triangles_from_mesh(mesh,ue.GeometryScript_List.convert_array_to_index_list(remove,ue.GeometryScriptIndexType.TRIANGLE))
    # Manny's shoulder/corrective twist weights assume a full-body animation
    # pass. The detached FPS forearms use a rigid lower arm and retain the
    # hand/finger weights, so no vertices stretch back to an old shoulder pose.
    for i in range(mesh.get_num_vertex_i_ds()):
        _,weights,valid=mesh.get_vertex_bone_weights(i)
        if not valid or not weights: continue
        dominant=max(weights,key=lambda x:x.weight)
        side='_l' if names[dominant.bone_index].endswith('_l') else '_r'
        lower=indices['lowerarm'+side]
        combined={}
        for weight in weights:
            bone=names[weight.bone_index]
            index=weight.bone_index if bone.startswith(('hand_','index_','middle_','ring_','pinky_','thumb_')) and bone.endswith(side) else lower
            combined[index]=combined.get(index,0)+weight.weight
        total=sum(combined.values())
        result=[]
        for index,weight in combined.items():
            item=ue.GeometryScriptBoneWeight()
            item.set_editor_property('bone_index',index)
            item.set_editor_property('weight',weight/total)
            result.append(item)
        mesh.set_vertex_bone_weights(i,result)
    materials=source.get_editor_property('materials')
    options=ue.GeometryScriptCreateNewSkeletalMeshAssetOptions(use_mesh_bone_proportions=True,enable_recompute_normals=False,enable_recompute_tangents=False,materials={m.material_slot_name:m.material_interface for m in materials})
    asset,result=ue.GeometryScript_NewAssetUtils.create_new_skeletal_mesh_asset_from_mesh(mesh,source.get_editor_property('skeleton'),path,options)
    assert result==ue.GeometryScriptOutcomePins.SUCCESS
    asset.set_editor_property('materials',materials)
    ue.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)
    ue.log('FIRST_PERSON_ARMS_ASSET_OK '+str(mesh.get_triangle_count()))


def build_launcher_loading_port():
    door_path=BASE+'/Meshes/SM_Launcher_LoadingDoor'
    port_path=BASE+'/Meshes/SM_Launcher_LoadingMagazine'
    dark=simple_material('M_LoadingHatch',(0.028,0.032,0.038),0.65,0.4)
    if not ue.EditorAssetLibrary.does_asset_exist(door_path):
        door=ue.DynamicMesh()
        ue.GeometryScript_Primitives.append_box(door,ue.GeometryScriptPrimitiveOptions(),ue.Transform(location=ue.Vector(0,0,-2.5)),dimension_x=0.55,dimension_y=8,dimension_z=5,origin=ue.GeometryScriptPrimitiveOriginMode.CENTER)
        save_mesh(door,'SM_Launcher_LoadingDoor',dark)
    if ue.EditorAssetLibrary.does_asset_exist(port_path): return
    mesh=source_mesh('GrenadeLauncher')
    keep=set()
    for i in range(mesh.get_num_vertex_i_ds()):
        _,weight,valid=mesh.get_largest_vertex_bone_weight(i)
        if valid and weight.bone_index==4: keep.add(i)
    remove=[]
    for i in range(mesh.get_num_triangle_i_ds()):
        tri,valid=mesh.get_triangle_indices(i)
        if valid and not all(v in keep for v in (tri.x,tri.y,tri.z)): remove.append(i)
    ue.GeometryScript_MeshEdits.delete_triangles_from_mesh(mesh,ue.GeometryScript_List.convert_array_to_index_list(remove,ue.GeometryScriptIndexType.TRIANGLE))
    cutter=ue.DynamicMesh()
    ue.GeometryScript_Primitives.append_box(cutter,ue.GeometryScriptPrimitiveOptions(),ue.Transform(location=ue.Vector(4.8,15,6.5)),dimension_x=6,dimension_y=8,dimension_z=5,origin=ue.GeometryScriptPrimitiveOriginMode.CENTER)
    for i in range(cutter.get_num_triangle_i_ds()): cutter.set_triangle_material_id(i,1)
    ue.GeometryScript_MeshBooleans.apply_mesh_boolean(mesh,ue.Transform(),cutter,ue.Transform(),ue.GeometryScriptBooleanOperation.SUBTRACT,ue.GeometryScriptMeshBooleanOptions())
    ue.GeometryScript_MeshTransforms.translate_mesh(mesh,-PIVOTS['GrenadeLauncher'])
    source=ue.load_asset('/Game/Weapons/GrenadeLauncher/Meshes/SKM_GrenadeLauncher')
    asset=save_mesh(mesh,'SM_Launcher_LoadingMagazine',source.get_editor_property('materials')[0].material_interface)
    asset.set_material(1,dark)
    ue.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)


def apply_defaults():
    for name in PIVOTS:
        path='/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_'+name
        obj=ue.get_default_object(ue.load_class(None,path+'.BP_ShooterWeapon_'+name+'_C'))
        label='Chamber' if name=='GrenadeLauncher' else 'Magazine'
        obj.set_editor_property('body_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_'+name+'_Body'))
        obj.set_editor_property('magazine_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_'+name+'_'+label))
        obj.set_editor_property('magazine_mount_location',PIVOTS[name])
        if name=='Pistol':
            obj.set_editor_property('action_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_Pistol_Slide'))
            obj.set_editor_property('action_mount_location',ue.Vector(0,8.4587,9.6891))
        if name=='GrenadeLauncher':
            obj.set_editor_property('reload_animation',ue.load_asset('/Game/Characters/Mannequins/Anims/Rifle/MM_Rifle_Reload'))
            obj.set_editor_property('reload_round_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_GrenadeRound'))
            obj.set_editor_property('magazine_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_Launcher_LoadingMagazine'))
            obj.set_editor_property('action_mesh_asset',ue.load_asset(BASE+'/Meshes/SM_Launcher_LoadingDoor'))
            obj.set_editor_property('action_mount_location',ue.Vector(5,15,9))
            # Preserve the aligned port generated by setup_launcher_loading_port.
            loading_body=BASE+'/Meshes/SM_Launcher_LoadingBody'
            loading_chamber=BASE+'/Meshes/SM_Launcher_LoadingChamber'
            if ue.EditorAssetLibrary.does_asset_exist(loading_body) and ue.EditorAssetLibrary.does_asset_exist(loading_chamber):
                obj.set_editor_property('body_mesh_asset',ue.load_asset(loading_body))
                obj.set_editor_property('magazine_mesh_asset',ue.load_asset(loading_chamber))
                obj.set_editor_property('action_mount_location',ue.Vector(9,15,11))
        obj.set_editor_property('reload_duration',2.4 if name=='Pistol' else 1.3 if name=='Rifle' else 2.5)
        obj.set_editor_property('empty_reload_extra_time',0.25 if name=='Pistol' else 0.0)
        ue.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
    path='/Game/Variant_Shooter/Blueprints/BP_ShooterCharacter'
    obj=ue.get_default_object(ue.load_class(None,path+'.BP_ShooterCharacter_C'))
    obj.set_editor_property('arms_mesh_asset',ue.load_asset(BASE+'/Meshes/SKM_FirstPersonArms_Stable'))
    obj.get_arms_presentation().set_editor_property('use_attach_parent_bound',True)
    obj.set_editor_property('weapon_stow_duration',0.36)
    obj.set_editor_property('weapon_draw_duration',0.48)
    ue.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)


def main():
    result={name:build_weapon(name) for name in PIVOTS}
    build_grenade_round()
    build_first_person_arms()
    build_launcher_loading_port()
    (Path(ue.Paths.project_saved_dir())/'Codex'/'ReloadPartAssets.json').write_text(json.dumps(result,indent=2))
    ue.log('RELOAD_PART_ASSETS_OK '+json.dumps(result))
    if globals().get('configure_defaults',False): apply_defaults()


if __name__=='__main__': main()
