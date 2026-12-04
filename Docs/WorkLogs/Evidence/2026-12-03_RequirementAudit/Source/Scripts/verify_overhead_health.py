"""PIE integration: actual damage, repeated hits, tint, healing/reset and death.

Uses one temporary tagged NPC placed before PIE; restores view/input and editor
throttle settings. Run only after announcing the camera/damage checks to the user.
Place BP_RegionalPatrol with tag HealthBarVerification, CurrentHP=200 and
AutoPossessAI=Disabled, CanBeDamaged=False outside the initial firing line in the
unsaved editor world; do not save the fixture. Damage is enabled at the first hit.
"""
import json
from pathlib import Path
import time
import traceback
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert w, 'Start PIE before running the health-bar integration check'
p=u.GameplayStatics.get_player_pawn(w,0)
pc=u.GameplayStatics.get_player_controller(w,0)
assert p and pc
folder=Path(u.Paths.project_saved_dir())/'Codex'
folder.mkdir(parents=True,exist_ok=True)
output=folder/globals().get('output_name','OverheadHealthVerification.json')
report={'checks':[],'samples':[],'scenario':'200 HP temporary NPC: 50 + 50 damage, reset, lethal 200', 'new_game_tests':True}
rotation=pc.get_control_rotation()
perf=u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
throttle=perf.get_editor_property('bThrottleCPUWhenNotForeground')
perf.set_editor_property('bThrottleCPUWhenNotForeground',False)
pc.set_ignore_look_input(True)
pc.set_ignore_move_input(True)
p.disable_input(pc)
p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting()
p.get_movement_component().stop_movement_immediately()
enemy_class=u.load_class(None,'/Game/World/Prototype/Enemies/BP_RegionalPatrol.BP_RegionalPatrol_C')
npc=None;stage='spawn';deadline=0;start=0;second_hit=0;handle=None
timeout=time.monotonic()+35


def check(ok,message):
    assert ok,message
    report['checks'].append(message)


def capture(name):
    if globals().get('capture_screenshots',True):
        u.SystemLibrary.execute_console_command(w,'shot filename='+str((folder/name).resolve())+' -nosuffix',pc)


def damage(amount):
    return u.GameplayStatics.apply_damage(npc,amount,pc,p,u.DamageType)


def finish(passed,error=None):
    report['passed']=passed
    if error:report['error']=error
    u.unregister_slate_post_tick_callback(handle)
    try:
        if npc and u.SystemLibrary.is_valid(npc):npc.set_life_span(.01)
        pc.set_control_rotation(rotation)
        pc.set_ignore_look_input(False);pc.set_ignore_move_input(False)
        p.do_stop_firing();p.enable_input(pc)
        perf.set_editor_property('bThrottleCPUWhenNotForeground',throttle)
    except Exception:report['cleanup_error']=traceback.format_exc()
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
    u.log('OVERHEAD_HEALTH_'+('PASSED' if passed else 'FAILED')+' '+str(len(report['checks'])))


def tick(dt):
    global npc,stage,deadline,start,second_hit
    try:
        assert time.monotonic()<timeout,'Health-bar integration timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        if stage=='spawn':
            # Keep the actor in the player's actual view and above the same floor.
            location=p.get_actor_location()+u.MathLibrary.get_forward_vector(pc.get_control_rotation())*650
            location.z=p.get_actor_location().z
            npc=next(n for n in u.GameplayStatics.get_all_actors_of_class(w,enemy_class) if n.actor_has_tag('HealthBarVerification'))
            npc.set_actor_location(location,False,True)
            npc.set_actor_rotation(u.Rotator(yaw=180),False)
            npc.get_movement_component().disable_movement()
            eye=p.get_component_by_class(u.CameraComponent).get_world_location()
            pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,location+u.Vector(0,0,45)))
            deadline=now+.8;stage='initial';return
        if stage in ['first','second','dead']:
            report['samples'].append({'t':now-start,'stage':stage,'health':npc.get_health_fraction(),'tail':npc.get_damage_trail_fraction(),'tint':npc.get_damage_trail_tint(),'opacity':npc.get_health_bar_opacity()})
        if now<deadline:return
        if stage=='initial':
            report['initial']={'current_hp':npc.get_editor_property('current_hp'),'fraction':npc.get_health_fraction(),'trail':npc.get_damage_trail_fraction()}
            check(abs(npc.get_health_fraction()-1)<1e-5,'Configured 200 HP initializes a full bar')
            check(abs(npc.get_damage_trail_fraction()-1)<1e-5,'Full health has no false damage segment')
            capture('OverheadHealthFull.png');deadline=now+.25;stage='hit';return
        if stage=='hit':
            npc.set_editor_property('can_be_damaged',True)
            check(abs(damage(50)-50)<1e-5,'Real TakeDamage applies 50 HP')
            check(abs(npc.get_health_fraction()-.75)<1e-5,'Actual health immediately updates to 75 percent')
            check(abs(npc.get_damage_trail_fraction()-1)<1e-5,'Pre-hit health remains in the delayed segment')
            check(npc.get_damage_trail_tint()<.01,'Tint does not instantly jump to full brightness')
            start=now;deadline=now+.24;stage='first';return
        if stage=='first':
            check(.75<npc.get_damage_trail_fraction()<1,'Damage segment smoothly drains after its hold')
            check(.1<npc.get_damage_trail_tint()<1,'Same-hue damage tint eases in rather than switching instantly')
            capture('OverheadHealthDamage.png')
            old_tail=npc.get_damage_trail_fraction();old_tint=npc.get_damage_trail_tint()
            damage(50)
            check(abs(npc.get_health_fraction()-.5)<1e-5,'Second actual hit updates health to 50 percent')
            check(abs(npc.get_damage_trail_fraction()-old_tail)<1e-5,'Repeated hit never jumps the visible tail upward')
            check(abs(npc.get_damage_trail_tint()-old_tint)<1e-5,'Repeated hit keeps color continuous at the damage event')
            second_hit=now-start;deadline=now+.85;stage='second';return
        if stage=='second':
            second=[s for s in report['samples'] if s['stage']=='second']
            check(all(b['tail']<=a['tail']+1e-6 for a,b in zip(second,second[1:])),'Repeated-hit trail is monotonically decreasing')
            check(abs(npc.get_damage_trail_fraction()-.5)<1e-5,'Delayed segment converges to actual health')
            check(npc.get_damage_trail_tint()<.03,'Tint fades back as the damage segment finishes')
            report['second_hit_time']=second_hit
            report['max_adjacent_tint_change']=max(abs(b['tint']-a['tint']) for a,b in zip(second,second[1:]))
            npc.set_editor_property('current_hp',200.0)
            deadline=now+.15;stage='reset';return
        if stage=='reset':
            check(abs(npc.get_health_fraction()-1)<1e-5 and abs(npc.get_damage_trail_fraction()-1)<1e-5,'Health reset heals both layers without a false gap')
            damage(0)
            check(abs(npc.get_health_fraction()-1)<1e-5,'Zero damage leaves health unchanged')
            damage(200)
            check(npc.get_health_fraction()==0 and npc.get_damage_trail_fraction()>.99,'Lethal damage preserves the final loss before hiding')
            check(npc.get_health_bar_opacity()>0,'Death does not abruptly cut off the final damage feedback')
            deadline=now+1.15;stage='dead';return
        if stage=='dead':
            check(npc.get_damage_trail_fraction()<1e-5,'Lethal damage tail reaches zero')
            check(npc.get_health_bar_opacity()==0,'Dead character bar fades out and hides')
            finish(True)
    except Exception:finish(False,traceback.format_exc())


handle=u.register_slate_post_tick_callback(tick)
