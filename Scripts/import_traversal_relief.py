"""Import the recessed terrain maps and link all regional/atlas preview data."""
from pathlib import Path
import unreal as u

levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
textures=[]
import json
metadata=json.loads((Path(u.Paths.project_dir())/'Saved/Codex/RegionalTraversalRelief.json').read_text(encoding='utf-8'))['regions']
for region in range(3):
    name=f'T_Region_{region+1}_TraversalRelief';source=Path(u.Paths.project_dir())/'SourceArt/World'/(name+'.png')
    assert source.exists(),source
    task=u.AssetImportTask();task.filename=str(source);task.destination_path='/Game/World/Prototype/Maps';task.destination_name=name;task.automated=True;task.replace_existing=True;task.save=True
    u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    texture=u.load_asset('/Game/World/Prototype/Maps/'+name)
    for key,value in {'lod_group':u.TextureGroup.TEXTUREGROUP_UI,'mip_gen_settings':u.TextureMipGenSettings.TMGS_NO_MIPMAPS,
                      'compression_settings':u.TextureCompressionSettings.TC_EDITOR_ICON,'filter':u.TextureFilter.TF_TRILINEAR,
                      'max_texture_size':4096,'srgb':True}.items():texture.set_editor_property(key,value)
    assert u.EditorAssetLibrary.save_loaded_asset(texture,False);textures.append(texture)
for path in [f'/Game/World/Prototype/Levels/Lvl_Region{r+1:02d}' for r in range(3)]+['/Game/World/Prototype/Lvl_Regions_Prototype']:
    assert levels.load_level(path)
    d=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector));regions=list(d.regions)
    for index,texture in enumerate(textures):
        item=regions[index];item.set_editor_property('map_texture',texture)
        item.set_editor_property('map_minimum',u.Vector2D(*metadata[index]['map_minimum']))
        item.set_editor_property('map_maximum',u.Vector2D(*metadata[index]['map_maximum']));regions[index]=item
    d.set_editor_property('regions',regions);assert levels.save_current_level()
u.log('TRAVERSAL_RELIEF_INSTALLED_IN_ALL_FOUR_LEVELS')
