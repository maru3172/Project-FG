from pathlib import Path
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);assert not levels.is_in_play_in_editor()
assets=u.AssetToolsHelpers.get_asset_tools();lib=u.MaterialEditingLibrary
for name,color,metal,rough,glow in [('M_HoverBikeBody',(.07,.24,.28),.65,.32,0),('M_HoverBikeTrim',(.025,.035,.045),.5,.5,0),('M_HoverBikeGlow',(.1,.8,.68),.1,.2,2.5)]:
 path='/Game/World/Transport/Materials/'+name
 mat=u.load_asset(path) if u.EditorAssetLibrary.does_asset_exist(path) else assets.create_asset(name,'/Game/World/Transport/Materials',u.Material,u.MaterialFactoryNew())
 lib.delete_all_material_expressions(mat)
 node=lib.create_material_expression(mat,u.MaterialExpressionVectorParameter);node.set_editor_property('parameter_name','Tint');node.set_editor_property('default_value',u.LinearColor(*color,1));lib.connect_material_property(node,'',u.MaterialProperty.MP_BASE_COLOR)
 for label,value,prop in [('Metallic',metal,u.MaterialProperty.MP_METALLIC),('Roughness',rough,u.MaterialProperty.MP_ROUGHNESS)]:
  n=lib.create_material_expression(mat,u.MaterialExpressionScalarParameter);n.set_editor_property('parameter_name',label);n.set_editor_property('default_value',value);lib.connect_material_property(n,'',prop)
 if glow:
  n=lib.create_material_expression(mat,u.MaterialExpressionMultiply);v=lib.create_material_expression(mat,u.MaterialExpressionScalarParameter);v.set_editor_property('parameter_name','Glow');v.set_editor_property('default_value',glow);lib.connect_material_expressions(node,'',n,'A');lib.connect_material_expressions(v,'',n,'B');lib.connect_material_property(n,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
 lib.recompile_material(mat);assert u.EditorAssetLibrary.save_loaded_asset(mat,False)
u.log('HOVER_BIKE_MATERIALS_READY')
