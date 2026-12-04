"""Actual server + two remote PIE worlds, not split-screen local controllers."""
import json,math,time,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/NetworkFoundation'
report={'passed':None,'checks':[],'network_worlds':[],'cases':[],'samples':[]}
stage='ready';deadline=0;timeout=time.monotonic()+100;handle=None;controls=[];snapshot_time=0
def save():(folder/'Combat.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'message':msg});save();assert ok,msg
def press(p,name,delay=.01):
    # Python's editor guard forces RPCs local. Execute the public input in the
    # next native gameplay timer tick, where normal NetDriver callspace applies.
    return u.SystemLibrary.set_timer(p,name,delay,False)
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        for p,pc in controls:
            if u.SystemLibrary.is_valid(p):press(p,'DoStopFiring');press(p,'DoStopAiming');p.enable_input(pc)
            if u.SystemLibrary.is_valid(pc):pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'Combat.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def aim(p,pc,target):
    eye=p.get_component_by_class(u.CameraComponent).get_world_location();point=target.get_actor_location()+u.Vector(0,0,35)
    pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,point))
def tick(dt):
    global stage,deadline,server,clients,targets,spawns,remote,other,actor,controller,authoritative,initial_hp,ammo,initial_pitch,start,first_ammo,snapshot_time
    try:
        assert time.monotonic()<timeout,'Network combat checks timed out'
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True))
            if time.monotonic()>snapshot_time:
                report['ready_worlds']=[{'map':w.get_path_name(),'server':bool(u.GameplayStatics.get_game_mode(w)),'inventory':u.GameplayStatics.get_player_pawn(w,0).get_weapon_count() if u.GameplayStatics.get_player_pawn(w,0) else None} for w in worlds];save();snapshot_time=time.monotonic()+1
            servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            client_worlds=[w for w in worlds if not u.GameplayStatics.get_game_mode(w)]
            if len(servers)!=1 or len(client_worlds)!=2:return
            server=servers[0];clients=[(w,u.GameplayStatics.get_player_pawn(w,0),u.GameplayStatics.get_player_controller(w,0)) for w in client_worlds]
            spawns=list(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            if len(spawns)!=3 or any(not p or not pc or p.get_weapon_count()!=3 or not p.get_current_weapon() for _,p,pc in clients):return
            targets={w:u.GameplayStatics.get_all_actors_with_tag(w,'NetworkCombatTarget')[0] for w in worlds}
            check(all(not p.has_authority() and p.is_locally_controlled() for _,p,_ in clients),'Inputs originate on two genuinely remote autonomous player pawns')
            check(all(p.has_authority() and p.get_weapon_count()==3 for p in spawns),'Server owns all three authoritative three-weapon inventories')
            check(all(p.get_arms_presentation().get_skinned_asset() for _,p,_ in clients),'Remote owners initialize their visible paired arms after possession')
            report['network_worlds']=[{'package':w.get_path_name(),'authority':bool(u.GameplayStatics.get_game_mode(w))} for w in worlds]
            for p in spawns:
                p.set_editor_property('can_be_damaged',False);i=spawns.index(p);p.set_actor_location(u.Vector(-350,-700+i*300,110),False,True);p.get_movement_component().stop_movement_immediately()
            for _,p,pc in clients:p.disable_input(pc);pc.disable_input(pc);controls.append((p,pc))
            remote=clients[0];other=clients[1];actor=remote[1];controller=remote[2];authoritative=next(p for p in spawns if pid(p)==pid(actor))
            stage='initial';deadline=time.monotonic()+1;return
        if time.monotonic()<deadline:return
        target=targets[server]
        if stage=='initial':
            aim(actor,controller,targets[remote[0]]);ammo=authoritative.get_current_weapon().get_bullet_count();initial_hp=target.current_hp;initial_pitch=controller.get_control_rotation().pitch
            check(ammo==actor.get_current_weapon().get_bullet_count() and ammo>0,'Owner ammo is replicated from the authoritative clip')
            press(actor,'DoStartFiring');stage='rifle';deadline=time.monotonic()+.55;return
        if stage=='rifle':press(actor,'DoStopFiring');stage='rifle_result';deadline=time.monotonic()+.4;return
        if stage=='rifle_result':
            gun=authoritative.get_current_weapon();used=ammo-gun.get_bullet_count();damage=initial_hp-target.current_hp
            check(used>=3 and damage>0,'Remote automatic fire consumes server ammo and real projectiles damage the shared NPC')
            check(actor.get_current_weapon().get_bullet_count()==gun.get_bullet_count(),'Owner clip converges to server clip after the burst')
            check(all(abs(t.current_hp-target.current_hp)<.01 for t in targets.values()),'NPC health agrees in server and both remote worlds')
            check(actor.get_last_confirmed_damage()>0 and other[1].get_last_confirmed_damage()==0,'Only the shooter receives server-confirmed hit feedback')
            check(controller.get_control_rotation().pitch>initial_pitch+.1,'Remote owner receives the firing recoil presentation')
            report['cases'].append({'kind':'remote_rifle','player_id':pid(actor),'ammo_used':used,'server_damage':damage})
            press(actor,'SelectSecondWeapon');stage='pistol_equip';deadline=time.monotonic()+1.2;return
        if stage=='pistol_equip':
            check(actor.get_equipped_weapon_slot()==1 and authoritative.get_equipped_weapon_slot()==1 and not actor.is_switching_weapons(),'Remote slot selection completes the server stow/draw and owner current-weapon update')
            aim(actor,controller,targets[remote[0]]);ammo=authoritative.get_current_weapon().get_bullet_count();press(actor,'DoStartFiring');stage='semi';deadline=time.monotonic()+.7;return
        if stage=='semi':
            press(actor,'DoStopFiring');stage='semi_result';deadline=time.monotonic()+.25;return
        if stage=='semi_result':
            check(ammo-authoritative.get_current_weapon().get_bullet_count()==1,'Holding the remote semi-auto trigger fires exactly one server round')
            press(actor,'DoStartAiming');stage='aim';deadline=time.monotonic()+.5;return
        if stage=='aim':
            check(actor.get_component_by_class(u.CameraComponent).field_of_view<70,'Remote owner can enter ADS')
            press(actor,'DoReload');stage='reload';deadline=time.monotonic()+.5;return
        if stage=='reload':
            check(authoritative.get_current_weapon().is_reloading() and actor.get_current_weapon().is_reloading(),'Reload state is server-owned and visible to the remote owner')
            check(actor.get_component_by_class(u.CameraComponent).field_of_view>89,'Remote ADS exits before the visible reload')
            stage='reloaded';deadline=time.monotonic()+2.8;return
        if stage=='reloaded':
            a=authoritative.get_current_weapon();b=actor.get_current_weapon()
            check(not a.is_reloading() and not b.is_reloading() and a.get_bullet_count()==a.get_magazine_size()==b.get_bullet_count(),'Server reload completion replicates a full magazine')
            press(actor,'SelectThirdWeapon');press(actor,'SelectFirstWeapon',.04);stage='queue';deadline=time.monotonic()+1.3;return
        if stage=='queue':
            check(actor.get_equipped_weapon_slot()==0 and authoritative.get_equipped_weapon_slot()==0,'Rapid remote slot requests settle on the last server-valid selection')
            actor.do_equip_weapon_slot(99);first_ammo=authoritative.get_current_weapon().get_bullet_count();stage='invalid';deadline=time.monotonic()+.3;return
        if stage=='invalid':
            check(authoritative.get_equipped_weapon_slot()==0 and authoritative.get_current_weapon().get_bullet_count()==first_ammo,'Invalid slot input cannot alter server inventory or ammo')
            actor=other[1];controller=other[2];authoritative=next(p for p in spawns if pid(p)==pid(actor));aim(actor,controller,targets[other[0]])
            ammo=authoritative.get_current_weapon().get_bullet_count();initial_hp=target.current_hp;press(actor,'DoStartFiring');stage='second';deadline=time.monotonic()+.45;return
        if stage=='second':press(actor,'DoStopFiring');stage='second_result';deadline=time.monotonic()+.35;return
        check(ammo>authoritative.get_current_weapon().get_bullet_count() and target.current_hp<initial_hp and actor.get_last_confirmed_damage()>0,'Second remote client independently fires, damages and receives its own confirmation')
        check(all(len(u.GameplayStatics.get_all_actors_of_class(w,u.ShooterWeapon))>=9 for w in targets),'Replicated weapons exist across all three network worlds')
        finish()
    except Exception:finish(traceback.format_exc())
(folder/'Combat.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
