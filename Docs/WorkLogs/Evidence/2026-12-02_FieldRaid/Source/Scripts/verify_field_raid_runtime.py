"""PIE natural pattern outcomes, normal damage and dedicated-zone/minimap capture.

Run separately in each regional level. Test positions/attack sequence are
controlled; this is not a difficulty, fun, network or solo-playthrough result.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
all_actors=u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidSite);assert len(all_actors)==1
site=all_actors[0];r=site.region_index;boss=site.active_boss;assert boss
out=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name',f'FieldRaidRuntime_R{r+1}.json')
negative_control=globals().get('negative_control',False)
assert not negative_control or r==1,'Wave damage control runs in the snow region'
report={'passed':None,'region':r,'checks':[],'samples':[],'method':'Standalone PIE controlled positioning; natural attack state/damage/counter execution','network_test':False}
origin=p.get_actor_location();rotation=pc.get_control_rotation();old_damage=p.get_editor_property('can_be_damaged')
old_throttle=u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
p.disable_input(pc);p.do_stop_firing();p.do_stop_sprinting();p.do_stop_aiming();p.do_move(0,0)
p.get_movement_component().stop_movement_immediately();p.set_editor_property('can_be_damaged',True)
u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling 0',pc)
center=site.get_actor_location();h=p.get_component_by_class(u.CapsuleComponent).get_scaled_capsule_half_height()
boss_h=boss.get_component_by_class(u.CapsuleComponent).get_scaled_capsule_half_height()
stage='setup';deadline=0;timeout=time.monotonic()+100;handle=None;tested=False;jumped=False
mode=0;previous_serial=-1;windup_hp=0;start_health=p.get_current_health();normal_damage=None;counter_before=0;shot=None


def check(ok,message):report['checks'].append({'passed':bool(ok),'message':message,'mode':mode})
def at(x,y,z=None):
    if z is None:
        hit=u.SystemLibrary.line_trace_single(w,u.Vector(x,y,center.z+5000),u.Vector(x,y,center.z-4000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p,boss],u.DrawDebugTrace.NONE,True)
        assert hit,'Position must have a real ground hit';z=hit.to_tuple()[4].z
    p.set_actor_location(u.Vector(x,y,z+h+3),False,True);p.get_movement_component().stop_movement_immediately()
def face():
    camera=p.get_component_by_class(u.CameraComponent)
    pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(camera.get_world_location(),boss.get_actor_location()+u.Vector(0,0,60)))
def screenshot(name):
    if not negative_control:u.SystemLibrary.execute_console_command(w,'shot filename='+str(out.parent/f'Raid_R{r+1}_{name}.png')+' -nosuffix',pc)


def finish(error=None):
    u.unregister_slate_post_tick_callback(handle)
    if error:report['error']=error
    report['passed']=not error and all(c['passed'] for c in report['checks'])
    try:
        p.do_jump_end();p.do_stop_firing();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
        p.set_actor_location(origin,False,True);pc.set_control_rotation(rotation);p.set_editor_property('can_be_damaged',old_damage);p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w,'Slate.bAllowThrottling '+str(int(old_throttle)),pc)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def prepare(now):
    global stage,deadline,previous_serial,tested,jumped,counter_before
    # Reset only position and next pattern index; timing and collision remain
    # the real encounter implementation, with no call to the counter function.
    boss.set_actor_location(center+u.Vector(0,0,boss_h+8),False,True)
    boss.get_movement_component().stop_movement_immediately()
    index=1 if r==0 else (1 if mode==0 else 2) if r==1 else 1
    boss.set_editor_property('attack_count',index)
    cover=site.terrain_covers[0];c=cover.get_world_location();direction=u.Vector(c.x-center.x,c.y-center.y,0).normal()
    if r==0:at(center.x+direction.x*4300,center.y+direction.y*4300)
    elif r==1:at(center.x+2200,center.y+100)
    else:at(c.x,c.y,c.z+70)
    face();previous_serial=boss.combat.serial;tested=False;jumped=False;counter_before=boss.countered_patterns
    # First damage starts a public encounter even outside proximity trigger.
    damage=u.GameplayStatics.apply_damage(boss,10,pc,p,None)
    check(damage>0,'Boss is damageable without a disable condition')
    check(boss.countered_patterns==counter_before,'Ordinary weapon damage does not accumulate a disable gauge')
    stage='wait';deadline=now+25


def tick(dt):
    global stage,deadline,mode,windup_hp,previous_serial,tested,jumped,shot,normal_damage
    try:
        assert time.monotonic()<timeout,'Raid runtime check timed out'
        now=u.GameplayStatics.get_time_seconds(w);combat=boss.combat;state=str(combat.stage).lower();attack=str(combat.attack).lower()
        report['samples'].append({'time':now,'stage':state,'attack':attack,'serial':combat.serial,'hp':p.get_current_health(),'boss_hp':boss.current_hp,'counters':boss.countered_patterns,'falling':p.get_movement_component().is_falling(),'velocity_z':p.get_velocity().z})
        if stage=='setup':
            check(site.zone_index==12+r,'Runtime site has its separate fifth zone')
            d=u.GameplayStatics.get_all_actors_of_class(w,u.FGWorldDirector)[0]
            check(not d.travel_to_spawn(pc,12+r),'Dedicated raid cannot be bypassed with spawn fast travel')
            prepare(now);return
        if stage=='wait':
            assert now<deadline,'Expected attack did not start'
            if 'windup' not in state or combat.serial==previous_serial:return
            expected='charge' if r==0 else ('wave' if mode==0 else 'storm') if r==1 else 'roots'
            check(expected in attack,'Requested representative pattern enters its real telegraph')
            if expected not in attack:finish('Unexpected pattern selection');return
            windup_hp=p.get_current_health();previous_serial=combat.serial
            if r==1 and mode==1:
                c=site.terrain_covers[0].get_world_location();direction=(u.Vector(c.x,c.y,0)-u.Vector(combat.origin.x,combat.origin.y,0)).normal()
                at(c.x+direction.x*850,c.y+direction.y*850)
            face();screenshot('Telegraph_'+str(mode));stage='attack';deadline=now+combat.windup+combat.active_seconds+5;return
        if stage=='attack':
            assert now<deadline,'Pattern outcome timed out'
            if 'windup' in state:
                check(abs(p.get_current_health()-windup_hp)<.01,'Attack telegraph itself causes no damage');return
            if 'active' in state and r==0 and not tested:
                # Move off the locked lane, leaving the pillar in front of boss.
                c=site.terrain_covers[0].get_world_location();direction=(u.Vector(c.x-center.x,c.y-center.y,0)).normal()
                at(p.get_actor_location().x-direction.y*1700,p.get_actor_location().y+direction.x*1700);tested=True
            if 'active' in state and r==1 and mode==0 and not jumped and not negative_control:
                distance=math.dist(p.get_actor_location().to_tuple()[:2],combat.origin.to_tuple()[:2])
                jump_age=distance/combat.radius*combat.active_seconds-.38
                if now-combat.start_time>=jump_age:p.do_jump_start();jumped=True
            if 'disabled' in state:
                check(boss.countered_patterns==counter_before+1,'Pattern success alone triggers disable')
                check(p.get_current_health()>=windup_hp-.01,'Successful defensive pattern avoids damage')
                if r==0:check(site.broken_cover_mask!=0,'Real charge collision breaks its terrain pillar')
                exposed=u.GameplayStatics.apply_damage(boss,10,pc,p,None)
                check(abs(exposed-16)<.1,'Disabled boss takes enhanced 1.6x damage')
                report['disabled_damage_for_10']=exposed;screenshot('Disabled');stage='done';deadline=now+.5;return
            if 'recovery' in state:
                if r==1 and mode==0:
                    if negative_control:
                        check(not jumped,'Negative control does not jump')
                        check(abs(windup_hp-p.get_current_health()-180)<1,'Standing in the real moving wave takes 180 HP damage')
                        report['wave_damage']=windup_hp-p.get_current_health();finish();return
                    check(jumped,'Wave avoided with actual jump input')
                    check(p.get_current_health()>=windup_hp-.01,'Jump clears the moving damaging wave')
                    mode=1;stage='prepare_storm';deadline=now+combat.recovery+.1;return
                finish('Pattern ended without its expected counter');return
        elif stage=='prepare_storm' and now>=deadline:prepare(now)
        elif stage=='done' and now>=deadline:finish()
    except Exception:finish(traceback.format_exc())


out.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
