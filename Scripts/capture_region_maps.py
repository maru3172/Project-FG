"""Bake actual regional terrain/scenery into a static, north-up UI texture."""
import json
from pathlib import Path
import sys
import time
import traceback
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout as layout
from terrain_map_image import geographic_map

levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
root=Path(u.Paths.project_dir());folder=root/'SourceArt/World';folder.mkdir(parents=True,exist_ok=True)
output=root/'Saved/Codex/RegionalTerrainCapture.json'
report={'regions':[],'method':'Actual saved regional world orthographic render; north-up; non-playable outer context from shared raw geography'}
targets=globals().get('regions_to_capture',[0,1,2]);index=0;stage='load';deadline=0;camera=None;target=None


def cleanup():
    if camera and u.SystemLibrary.is_valid(camera):actors.destroy_actor(camera)


def tick(dt):
    global stage,index,deadline,camera,target,source,texture_name
    try:
        if stage=='busy' or time.monotonic()<deadline:return
        if stage=='load':
            stage='busy';r=targets[index];region=layout.REGIONS[r]
            assert levels.load_level(region['level'])
            world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
            spanx=region['max'][0]-region['min'][0];spany=region['max'][1]-region['min'][1]
            width=round(2048*spanx/max(spanx,spany));height=round(2048*spany/max(spanx,spany))
            target=u.RenderingLibrary.create_render_target2d(world,width,height,u.TextureRenderTargetFormat.RTF_RGBA8,u.LinearColor(0,0,0,1))
            camera=actors.spawn_actor_from_class(u.SceneCapture2D,u.Vector((region['min'][0]+region['max'][0])/2,(region['min'][1]+region['max'][1])/2,180000),u.Rotator(pitch=-90,yaw=-90))
            camera.set_actor_label('FG_TemporaryMapCapture')
            c=camera.capture_component2d
            for key,value in {'capture_every_frame':False,'capture_on_movement':False,'texture_target':target,
                              'projection_type':u.CameraProjectionMode.ORTHOGRAPHIC,'ortho_width':float(spanx),
                              'capture_source':u.SceneCaptureSource.SCS_FINAL_COLOR_LDR,'lod_distance_factor':.1,
                              'max_view_distance_override':500000.0,'auto_calculate_ortho_planes':True}.items():c.set_editor_property(key,value)
            c.set_editor_property('show_flag_settings',[u.EngineShowFlagsSetting(show_flag_name=n,enabled=False) for n in ['Fog','Atmosphere','Bloom','MotionBlur','DepthOfField','Vignette']])
            pp=c.get_editor_property('post_process_settings')
            for key,value in {'override_auto_exposure_min_brightness':True,'override_auto_exposure_max_brightness':True,
                              'auto_exposure_min_brightness':1.0,'auto_exposure_max_brightness':1.0}.items():pp.set_editor_property(key,value)
            c.set_editor_property('post_process_settings',pp)
            source=root/'Saved/Codex'/f'Region{r+1}_TopDownRaw.png';texture_name=f'T_Region_{r+1}_TerrainCapture'
            c.capture_scene();deadline=time.monotonic()+3;stage='capture';return
        if stage=='capture':
            camera.capture_component2d.capture_scene();deadline=time.monotonic()+1;stage='export';return
        if stage=='export':
            stage='busy';r=targets[index];world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
            u.RenderingLibrary.export_render_target(world,target,str(source.parent),source.name)
            assert source.exists()
            texture_source=folder/(texture_name+'.png');metrics=geographic_map(source,texture_source,r)
            metrics.update(region=r,source_level=layout.REGIONS[r]['level'],texture=texture_name,ortho_width=camera.capture_component2d.ortho_width)
            cleanup();camera=None
            task=u.AssetImportTask();task.filename=str(texture_source);task.destination_path='/Game/World/Prototype/Maps';task.destination_name=texture_name;task.automated=True;task.replace_existing=True;task.save=True
            u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
            texture=u.load_asset('/Game/World/Prototype/Maps/'+texture_name)
            texture.set_editor_property('lod_group',u.TextureGroup.TEXTUREGROUP_UI)
            texture.set_editor_property('mip_gen_settings',u.TextureMipGenSettings.TMGS_NO_MIPMAPS)
            texture.set_editor_property('compression_settings',u.TextureCompressionSettings.TC_EDITOR_ICON)
            texture.set_editor_property('srgb',True)
            assert u.EditorAssetLibrary.save_loaded_asset(texture,False)
            report['regions'].append(metrics);index+=1
            if index<len(targets):stage='load';deadline=0;return
            # Every level needs every texture for Q/E preview without loading terrain.
            for path in [x['level'] for x in layout.REGIONS]+['/Game/World/Prototype/Lvl_Regions_Prototype']:
                assert levels.load_level(path)
                d=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector));definitions=list(d.regions)
                for region in targets:
                    item=definitions[region]
                    if not item.map_texture or 'TraversalRelief' not in item.map_texture.get_name():
                        item.set_editor_property('map_texture',u.load_asset(f'/Game/World/Prototype/Maps/T_Region_{region+1}_TerrainCapture'));definitions[region]=item
                d.set_editor_property('regions',definitions);assert levels.save_current_level()
            report['passed']=True;output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
            u.unregister_slate_post_tick_callback(handle)
    except Exception:
        cleanup();report.update(passed=False,error=traceback.format_exc());output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        u.unregister_slate_post_tick_callback(handle);u.log_error(report['error'])


handle=u.register_slate_post_tick_callback(tick)
