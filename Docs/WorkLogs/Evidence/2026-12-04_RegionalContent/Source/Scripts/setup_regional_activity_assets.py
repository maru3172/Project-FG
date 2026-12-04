"""Create only the new shared activity material; never resave regional maps."""
import json
from pathlib import Path
import unreal as u

assets=u.EditorAssetLibrary;tools=u.AssetToolsHelpers.get_asset_tools();editor=u.MaterialEditingLibrary
path='/Game/World/Prototype/Materials/M_Activity'
mat=u.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset('M_Activity','/Game/World/Prototype/Materials',u.Material,u.MaterialFactoryNew())
# This script owns this new material only, and is safe to re-run.
editor.delete_all_material_expressions(mat)
color=editor.create_material_expression(mat,u.MaterialExpressionVectorParameter)
color.set_editor_property('parameter_name','Color');color.set_editor_property('default_value',u.LinearColor(.3,.8,.7,1))
assert editor.connect_material_property(color,'',u.MaterialProperty.MP_BASE_COLOR)
rough=editor.create_material_expression(mat,u.MaterialExpressionConstant);rough.set_editor_property('r',.55)
editor.connect_material_property(rough,'',u.MaterialProperty.MP_ROUGHNESS)
editor.recompile_material(mat);assert assets.save_loaded_asset(mat,only_if_is_dirty=False)
out=Path(u.Paths.project_saved_dir())/'Codex/RegionalContent/Assets.json'
out.write_text(json.dumps({'passed':True,'created_material':path,'maps_saved':False},indent=2)+'\n',encoding='utf-8')
