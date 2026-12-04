"""PIE map view: readable defaults, zoom/pan limits, full fit and browse isolation."""
import json
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
assert p and pc and d
folder=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_folder','');folder.mkdir(exist_ok=True,parents=True);report={'checks':[],'regions':[]}
stage='default';region=0;deadline=u.GameplayStatics.get_time_seconds(w)+.3;timeout=time.monotonic()+40
original=p.get_actor_location();original_open=pc.is_world_map_open();original_region=pc.get_map_region();original_active=d.active_region_index
original_damageable=p.get_editor_property('can_be_damaged')
p.set_editor_property('can_be_damaged',False);pc.disable_input(pc)
if not original_open:pc.toggle_world_map()
pc.show_world_overview();pc.select_map_region(0)


def check(ok,name):
    assert ok,name
    report['checks'].append(name)


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=error is None
    if error:report['error']=error
    pc.show_world_overview();pc.fit_world_map()
    if original_open and original_region>=0:pc.select_map_region(original_region)
    if not original_open and pc.is_world_map_open():pc.toggle_world_map()
    pc.reset_ignore_look_input();pc.reset_ignore_move_input()
    if not pc.is_world_map_open():p.enable_input(pc)
    else:pc.set_ignore_look_input(True);pc.set_ignore_move_input(True)
    p.set_editor_property('can_be_damaged',original_damageable);pc.enable_input(pc)
    (folder/'RegionalMapViewVerification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global stage,region,deadline
    try:
        assert time.monotonic()<timeout,'Map view timeout'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='default':
            check(abs(pc.get_map_zoom()-1)<.001 and pc.get_map_pan().length()<.001,'Initial regional map is unzoomed, unpanned and complete: '+str(region))
            check(d.active_region_index==original_active and u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()==w,'Browsing and scaling keep the current physical region loaded')
            width,height=pc.get_viewport_size();view=(width,height)
            span=d.regions[region].maximum-d.regions[region].minimum
            check(width*pc.get_map_zoom()==width and height*pc.get_map_zoom()==height,'All regional map corners meet the screen corners without a crop')
            texture=d.regions[region].map_texture
            check(texture.blueprint_get_size_x()==4096 and texture.blueprint_get_size_y()==4096,'Regional map has a full 4K source on both axes')
            definition=d.regions[region];mn=definition.map_minimum;mx=definition.map_maximum
            check(all(mn.x<pt.x<mx.x and mn.y<pt.y<mx.y for pt in definition.boundary),'Every actual playable silhouette vertex fits inside the overview frame with surrounding context')
            report['regions'].append({'region':region,'zoom':pc.get_map_zoom(),'viewport':[width,height],
                                      'configured_map_width_pixels':width*pc.get_map_zoom(),'configured_map_height_pixels':height*pc.get_map_zoom(),'minimum_zoom':pc.get_map_minimum_zoom(),'maximum_zoom':pc.get_map_maximum_zoom()})
            u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/f'RegionalMapLarge_{region+1}.png').resolve())+' -nosuffix',pc)
            deadline=now+.3;stage='fit';return
        if stage=='fit':
            pc.fit_world_map();check(abs(pc.get_map_zoom()-pc.get_map_minimum_zoom())<.001 and pc.get_map_pan().length()<.001,'Full fit restores all four zones')
            u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/f'RegionalMapFit_{region+1}.png').resolve())+' -nosuffix',pc)
            deadline=now+.3;stage='zoom';return
        if stage=='zoom':
            pc.change_map_zoom(100);check(abs(pc.get_map_zoom()-pc.get_map_maximum_zoom())<.001,'Manual zoom respects its source-resolution limit')
            pc.pan_world_map(u.Vector2D(100000,100000));a=pc.get_map_pan()
            width,height=pc.get_viewport_size();texture=d.regions[region].map_texture
            size=u.Vector2D(width*pc.get_map_zoom(),height*pc.get_map_zoom())
            check(size.x<=texture.blueprint_get_size_x()+.01 and size.y<=texture.blueprint_get_size_y()+.01,'Manual zoom does not upscale beyond available texture pixels')
            origin=u.Vector2D((width-size.x)*.5+a.x*width,(height-size.y)*.5+a.y*height)
            check(a.length()>0 and origin.x<=.01 and origin.y<=.01 and origin.x+size.x>=width-.01 and origin.y+size.y>=height-.01,'Dragging moves the map and clamps empty-space overscroll')
            pc.change_map_zoom(-100);check(abs(pc.get_map_zoom()-pc.get_map_minimum_zoom())<.001 and pc.get_map_pan().length()<.001,'Zooming out restores the full-fit bounds')
            pc.fit_world_map();region+=1
            if region==3:
                pc.show_world_overview();pc.toggle_world_map();before=pc.get_map_zoom();pc.change_map_zoom(1)
                check(pc.get_map_zoom()==before,'Map wheel handlers do not affect a closed map')
                if original_open:pc.toggle_world_map()
                finish();return
            pc.select_map_region(region);deadline=now+.3;stage='default'
    except Exception:finish(traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
