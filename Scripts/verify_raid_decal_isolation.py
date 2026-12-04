"""PIE hold a real ground telegraph; compare first-person decal reception."""
import json
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0];boss=site.active_boss
origin=p.get_actor_location();rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged');throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','RaidDecalIsolation.json')
report={'passed':None,'native_flags':[]};components=[];stage='wait';deadline=0;handle=None;timeout=time.monotonic()+20
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
c=site.get_actor_location();p.set_actor_location(c+u.Vector(-800,0,100),False,True)
pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(p.get_component_by_class(u.CameraComponent).get_world_location(),boss.get_actor_location()))


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    report['native_isolated']=bool(report['native_flags']) and all(not a['receives_decals'] for a in report['native_flags'])
    report['passed']=not error and report['native_isolated'] if globals().get('expect_native',True) else None
    if error:report['error']=error;report['passed']=False
    try:
        for mesh,value in components:mesh.set_receives_decals(value)
        boss.set_actor_tick_enabled(True);p.set_actor_location(origin,False,True);p.get_movement_component().stop_movement_immediately()
        pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def shot(suffix):u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/(output.stem+'_'+suffix+'.png'))+' -nosuffix',pc)
def tick(dt):
    global stage,deadline
    try:
        assert time.monotonic()<timeout,'Decal isolation check timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='wait':
            if 'windup' not in str(boss.combat.stage).lower():return
            boss.set_actor_tick_enabled(False)
            meshes=[p.get_arms_presentation()]+[m for m in p.get_components_by_class(u.SkeletalMeshComponent) if 'First' in m.get_name()]+list(p.get_current_weapon().get_components_by_class(u.MeshComponent))
            for mesh in meshes:
                value=mesh.get_editor_property('receives_decals');components.append((mesh,value));report['native_flags'].append({'component':mesh.get_name(),'receives_decals':value})
            shot('Original');stage='isolate';deadline=now+.25;return
        if stage=='isolate':
            for mesh,_ in components:mesh.set_receives_decals(False)
            stage='capture';deadline=now+.25;return
        if stage=='capture':shot('Isolated');stage='finish';deadline=now+.25;return
        finish()
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
