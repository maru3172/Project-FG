"""PIE real wipe reset, solo no-hit kill and cooldown respawn."""
import json
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0];boss=site.active_boss
origin=p.get_actor_location();rotation=pc.get_control_rotation();old_damage=p.get_editor_property('can_be_damaged');old_respawn=site.respawn_seconds
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
output=Path(u.Paths.project_saved_dir())/'Codex/FieldRaidLifecycle.json'
report={'passed':None,'checks':[],'region':site.region_index,'method':'Actual standalone damage/death/wipe; shortened PIE-only respawn cooldown'}
initial_clears=site.clear_count;stage='enter';deadline=0;handle=None;timeout=time.monotonic()+40
p.disable_input(pc);p.do_stop_firing();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately();p.set_editor_property('can_be_damaged',False)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)


def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg})
def enter():
    c=site.get_actor_location();target=c+u.Vector(1500,700,0)
    hit=u.SystemLibrary.line_trace_single(w,target+u.Vector(0,0,4000),target-u.Vector(0,0,4000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p,boss],u.DrawDebugTrace.NONE,True)
    assert hit;p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,100),False,True);p.get_movement_component().stop_movement_immediately()


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    try:
        site.set_editor_property('respawn_seconds',old_respawn);p.set_actor_location(origin,False,True);pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global stage,deadline,boss,old_boss,death_time
    try:
        assert time.monotonic()<timeout,'Lifecycle check timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='enter':
            enter();u.GameplayStatics.apply_damage(boss,100,pc,p,None);old_boss=boss
            check(site.engaged and boss.current_hp<site.boss_health,'Real damage engages encounter')
            p.set_actor_location(origin,False,True);stage='wipe';deadline=now+10.5;return
        if stage=='wipe':
            boss=site.active_boss
            check(boss and boss!=old_boss and abs(boss.current_hp-site.boss_health)<.01,'Empty encounter resets and spawns a fresh full-health boss')
            check(not site.engaged and site.clear_count==initial_clears,'Wipe grants no clear')
            check(site.broken_cover_mask==0,'Reset restores destructible terrain cover')
            enter();site.set_editor_property('respawn_seconds',3.0)
            u.GameplayStatics.apply_damage(boss,1,pc,p,None)
            u.GameplayStatics.apply_damage(boss,1000000,pc,p,None);death_time=now
            check(boss.current_hp<=0 and site.clear_count==initial_clears+1,'Real damage/death produces exactly one clear')
            check(site.last_clear_kind==2,'Single participant without health-damage events earns no-hit solo clear')
            check(not site.engaged and abs(site.next_spawn_server_time-now-3)<.2,'Clear ends combat and starts configured cooldown')
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/'Raid_SoloClear.png')+' -nosuffix',pc)
            p.set_actor_location(origin,False,True);old_boss=boss;stage='respawn';deadline=now+8;return
        boss=site.active_boss
        check(boss and boss!=old_boss and boss.current_hp==site.boss_health,'Cooldown and corpse cleanup allow a fresh raid attempt')
        report['respawn_observation_seconds']=now-death_time;finish()
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
