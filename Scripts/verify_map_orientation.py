"""Capture four actual headings and a known enemy for independent pixel checks."""
import json,math,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);r=d.active_region_index
target=u.GameplayStatics.get_all_actors_with_tag(w,'TrailNormalFixture')[0]
output=Path(u.Paths.project_saved_dir())/'Codex/FieldPolish/MapOrientation.json';report={'passed':None,'cases':[],'region':r,'viewport':pc.get_viewport_size()}
origin=p.get_actor_location();rotation=pc.get_control_rotation();old_open=pc.is_world_map_open();old_damage=p.get_editor_property('can_be_damaged')
npcs=u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC);hidden=[(a,a.get_editor_property('hidden')) for a in npcs]
target_origin=target.get_actor_location();old_collision=target.get_actor_enable_collision()
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0)
for a,_ in hidden:a.set_actor_hidden_in_game(True)
target.set_actor_hidden_in_game(False);target.set_actor_enable_collision(False);target.get_movement_component().disable_movement()
if pc.is_world_map_open():pc.toggle_world_map()
target.set_actor_location(origin+u.Vector(2000,1000,0),False,True)
index=0;stage='place';deadline=0;handle=None;timeout=time.monotonic()+40

def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        if pc.is_world_map_open():pc.toggle_world_map()
        pc.set_control_rotation(rotation);target.set_actor_location(target_origin,False,True);target.set_actor_enable_collision(old_collision)
        for a,value in hidden:
            if u.SystemLibrary.is_valid(a):a.set_actor_hidden_in_game(value)
        p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        if old_open:pc.toggle_world_map()
    except Exception:report['passed']=False;report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

def tick(dt):
    global index,stage,deadline
    try:
        assert time.monotonic()<timeout,'Map heading capture timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='place':
            if pc.is_world_map_open():pc.toggle_world_map()
            pc.set_control_rotation(u.Rotator(yaw=index*90));deadline=now+.4;stage='mini';return
        if stage=='mini':
            name=f'MinimapHeading_{index*90}.png';u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/name)+' -nosuffix',pc)
            report['cases'].append({'yaw':pc.get_control_rotation().yaw,'player':p.get_actor_location().to_tuple(),'target':target.get_actor_location().to_tuple(),'minimap':name})
            stage='open';deadline=now+.15;return
        if stage=='open':pc.toggle_world_map();pc.select_map_region(r);pc.fit_world_map();stage='full';deadline=now+.3;return
        if stage=='full':
            name=f'MapHeading_{index*90}.png';u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/name)+' -nosuffix',pc)
            region=d.regions[r];report['cases'][-1].update(fullmap=name,zoom=pc.get_map_zoom(),pan=pc.get_map_pan().to_tuple(),map_minimum=region.map_minimum.to_tuple(),map_maximum=region.map_maximum.to_tuple())
            stage='next';deadline=now+.2;return
        index+=1
        if index==4:finish();return
        stage='place'
    except Exception:finish(traceback.format_exc())
output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
