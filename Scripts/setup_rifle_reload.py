"""Add a separate, visible charging handle to the existing prototype rifle."""
import sys
from pathlib import Path
import unreal as u

assert not u.get_editor_subsystem(u.LevelEditorSubsystem).is_in_play_in_editor()
sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import setup_reload_parts as parts

material=parts.simple_material('M_RifleChargingHandle',(.12,.14,.15),.72,.26)
mesh=u.DynamicMesh()
options=u.GeometryScriptPrimitiveOptions()
for center,size in [(u.Vector(2.2,0,0),(4.8,.55,.55)),(u.Vector(4.8,0,0),(.65,1.7,1.15))]:
    u.GeometryScript_Primitives.append_box(mesh,options,u.Transform(location=center),dimension_x=size[0],dimension_y=size[1],dimension_z=size[2],origin=u.GeometryScriptPrimitiveOriginMode.CENTER)
asset=parts.save_mesh(mesh,'SM_Rifle_ChargingHandle_V2',material)
path='/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_Rifle'
defaults=u.get_default_object(u.load_class(None,path+'.BP_ShooterWeapon_Rifle_C'))
defaults.set_editor_property('action_mesh_asset',asset)
defaults.set_editor_property('action_mount_location',u.Vector(3,5.8,7.8))
assert u.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
u.log('RIFLE_CHARGING_HANDLE_SAVED '+asset.get_path_name())
