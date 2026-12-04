"""PIE sustained damage for normal/field/raid health, then real rifle rounds.

Two temporary editor NPCs tagged TrailNormalFixture/TrailBossFixture must be
placed before PIE without saving. record_only preserves the old freeze curve.
"""
import json
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
site=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite)[0];boss=site.active_boss;assert boss
normal=u.GameplayStatics.get_all_actors_with_tag(w,'TrailNormalFixture')[0]
field=u.GameplayStatics.get_all_actors_with_tag(w,'TrailBossFixture')[0]
folder=Path(u.Paths.project_saved_dir())/'Codex/FieldPolish';folder.mkdir(exist_ok=True)
output=folder/globals().get('output_name','ContinuousDamageAfter.json')
report={'passed':None,'record_only':globals().get('record_only',False),'cases':[],'checks':[]}
origin=p.get_actor_location();rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged');slot=p.get_equipped_weapon_slot()
perf=u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'));throttle=perf.get_editor_property('bThrottleCPUWhenNotForeground');perf.set_editor_property('bThrottleCPUWhenNotForeground',False)
p.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
c=site.get_actor_location();target=c+u.Vector(-3500,900,0)
hit=u.SystemLibrary.line_trace_single(w,target+u.Vector(0,0,4000),target-u.Vector(0,0,4000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p,boss,normal,field],u.DrawDebugTrace.NONE,True);assert hit
p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,100),False,True);p.get_movement_component().stop_movement_immediately();p.do_equip_weapon_slot(0)
targets=[normal,field,boss];index=-1;stage='setup';deadline=u.GameplayStatics.get_time_seconds(w)+1.2;handle=None;timeout=time.monotonic()+45;captured=False


def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg,'case':index})
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks']) if not report['record_only'] else None
    try:
        p.do_stop_firing();p.set_actor_location(origin,False,True);p.get_movement_component().stop_movement_immediately();pc.set_control_rotation(rotation)
        p.do_equip_weapon_slot(slot);p.set_editor_property('can_be_damaged',damage);p.enable_input(pc);perf.set_editor_property('bThrottleCPUWhenNotForeground',throttle)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


def begin(now):
    global index,stage,deadline,start,shots,next_hit
    index+=1
    if index==3:
        camera=p.get_component_by_class(u.CameraComponent);pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(camera.get_world_location(),boss.get_actor_location()))
        stage='rifle_ready';deadline=now+.4;return
    actor=targets[index];actor.set_editor_property('can_be_damaged',True)
    report['cases'].append({'type':['normal','field_boss','raid'][index],'initial_hp':actor.current_hp,'samples':[],'events':[]})
    start=now;shots=0;next_hit=now;stage='damage';deadline=now+1.01


def tick(dt):
    global stage,deadline,shots,next_hit,start,ammo_before,hp_before,captured
    try:
        assert time.monotonic()<timeout,'Continuous damage check timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        # Keep the real health presentation ticking while suppressing this
        # controlled test's unrelated raid attack/movement cycle.
        site.set_editor_property('engaged',False)
        if stage in ['damage','settle']:
            actor=targets[index];case=report['cases'][index]
            if stage=='damage' and shots<10 and now>=next_hit:
                before=actor.current_hp;applied=u.GameplayStatics.apply_damage(actor,10,pc,p,None)
                case['events'].append({'t':now-start,'before':before,'after':actor.current_hp,'applied':applied,'current_fraction':actor.get_health_fraction()})
                check(applied>0 and abs(before-actor.current_hp-applied)<.001,'Actual health changes in the damage call, without waiting for fire release')
                shots+=1;next_hit=now+.1
            case['samples'].append({'t':now-start,'stage':stage,'hp':actor.current_hp,'health':actor.get_health_fraction(),'tail':actor.get_damage_trail_fraction(),'tint':actor.get_damage_trail_tint()})
            if stage=='damage' and shots==10:
                active=[s for s in case['samples'] if .25<s['t']<.85]
                case['tail_drop_during_fire']=max((1-s['tail'] for s in active),default=0)
                if not report['record_only']:check(case['tail_drop_during_fire']>1e-5,'Pale segment drains while hits are still arriving')
                stage='settle';deadline=now+.95
        if stage in ['rifle_fire','rifle_settle']:
            report['rifle_samples'].append({'t':now-start,'stage':stage,'hp':boss.current_hp,'tail':boss.get_damage_trail_fraction(),'health':boss.get_health_fraction()})
            if stage=='rifle_fire' and now-start>.5 and not captured:
                captured=True;u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/(output.stem+'_Burst.png'))+' -nosuffix',pc)
        if now<deadline:return
        if stage=='setup':begin(now)
        elif stage=='settle':
            actor=targets[index];samples=report['cases'][index]['samples']
            check(all(b['tail']<=a['tail']+1e-6 for a,b in zip(samples,samples[1:])),'Damage tail never jumps upward on repeated hits')
            check(abs(actor.get_damage_trail_fraction()-actor.get_health_fraction())<1e-5,'Tail converges after the burst')
            begin(now)
        elif stage=='rifle_ready':
            ammo_before=p.get_current_weapon().get_bullet_count();hp_before=boss.current_hp;report['rifle_samples']=[]
            start=now;p.do_start_firing();stage='rifle_fire';deadline=now+.8
        elif stage=='rifle_fire':
            p.do_stop_firing();report['rifle_ammo_used']=ammo_before-p.get_current_weapon().get_bullet_count();stage='rifle_settle';deadline=now+.9
        elif stage=='rifle_settle':
            report['rifle_damage']=hp_before-boss.current_hp
            check(report['rifle_ammo_used']>=3 and report['rifle_damage']>0,'Real rifle projectiles damage the raid boss')
            finish()
    except Exception:finish(traceback.format_exc())


output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
