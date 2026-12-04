"""Three actual local PlayerControllers/characters join and shoot one raid.

This tests same-process local cooperation, not remote-client replication.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();first=u.GameplayStatics.get_player_controller(w,0)
site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0]
controllers=[first];extra=[];snapshots=[];players=[]
output=Path(u.Paths.project_saved_dir())/'Codex/FieldRaidLocalGroup.json'
report={'passed':None,'checks':[],'network_test':False,'mode':'Three local players in standalone PIE','samples':[]}
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',first)
for _ in range(2):
    controller=u.GameplayStatics.create_player(w,-1,True);assert controller;controllers.append(controller);extra.append(controller)
stage='setup';deadline=u.GameplayStatics.get_time_seconds(w)+2;timeout=time.monotonic()+25;handle=None


def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg})
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    try:
        for pc,p,snapshot in zip(controllers,players,snapshots):
            p.do_stop_firing();p.get_movement_component().stop_movement_immediately();p.set_actor_location(snapshot[0],False,True)
            pc.set_control_rotation(snapshot[1]);p.set_editor_property('can_be_damaged',snapshot[2]);p.enable_input(pc)
        for pc in reversed(extra):u.GameplayStatics.remove_player(pc,True)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),first)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def tick(dt):
    global stage,deadline,boss,health,ammo
    try:
        assert time.monotonic()<timeout,'Local group check timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage=='setup':
            boss=site.active_boss;assert boss
            center=site.get_actor_location()
            for i,pc in enumerate(controllers):
                p=u.GameplayStatics.get_player_pawn(w,i);assert p;players.append(p)
                snapshots.append((p.get_actor_location(),pc.get_control_rotation(),p.get_editor_property('can_be_damaged')))
                p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_equip_weapon_slot(0)
                angle=i*math.tau/3+1.0;x=center.x+math.cos(angle)*2100;y=center.y+math.sin(angle)*2100
                ground=u.SystemLibrary.line_trace_single(w,u.Vector(x,y,center.z+5000),u.Vector(x,y,center.z-5000),u.TraceTypeQuery.ECC_VISIBILITY,True,players+[boss],u.DrawDebugTrace.NONE,True)
                assert ground;p.set_actor_location(ground.to_tuple()[4]+u.Vector(0,0,100),False,True);p.get_movement_component().stop_movement_immediately()
            stage='ready';deadline=now+1.5;return
        if stage=='ready':
            check(site.participant_count==3 and site.peak_participants==3,'Three distinct local controllers counted as public participants')
            health=boss.current_hp;report['boss_health_before']=health;report['configured_health']=site.boss_health
            check(abs(boss.get_health_fraction()*site.boss_health-boss.current_hp)<1,'Boss health does not inflate with additional participants')
            ammo=[]
            for p,pc in zip(players,controllers):
                camera=p.get_component_by_class(u.CameraComponent);pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(camera.get_world_location(),boss.get_actor_location()))
                ammo.append(p.get_current_weapon().get_bullet_count())
            stage='fire';deadline=now+.5;return
        if stage=='fire':
            for p in players:p.do_start_firing()
            stage='stop';deadline=now+.42;return
        if stage=='stop':
            for p in players:p.do_stop_firing()
            stage='confirm';deadline=now+.4;return
        if stage=='capture':finish();return
        report['boss_health_after']=boss.current_hp;report['rounds_fired']=[a-p.get_current_weapon().get_bullet_count() for a,p in zip(ammo,players)]
        check(all(n>=2 for n in report['rounds_fired']),'All three local characters fire real weapons')
        check(boss.current_hp<health,'Real group projectiles damage the shared raid boss')
        u.SystemLibrary.execute_console_command(w,'shot filename='+str(output.parent/'Minimap_LocalGroup.png')+' -nosuffix',first)
        stage='capture';deadline=now+.25
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
