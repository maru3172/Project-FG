"""Run inside the GunFeel map's active standalone PIE session.

Integration coverage: trigger cancellation/cadence, automatic vs semi-auto,
reload commit/cancellation, disabled camera recoil, damage and target reset.
The result is written to Saved/Codex/GunFeelVerification.json.
"""
import json
import math
from pathlib import Path
import traceback
import unreal as ue

world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world()
assert world, 'Start standalone PIE in Lvl_GunFeel before running this script.'
pawn = ue.GameplayStatics.get_player_pawn(world,0)
pc = ue.GameplayStatics.get_player_controller(world,0)
assert pawn and hasattr(pawn,'get_current_weapon'), 'Expected the shooter pawn.'
output = Path(ue.Paths.project_saved_dir()) / 'Codex' / 'GunFeelVerification.json'
state = {'checks':[], 'details':{}}
origin = pawn.get_actor_location()
rotation = pc.get_control_rotation()
original_camera_recoil = pawn.get_editor_property('camera_recoil_scale')
performance = ue.get_default_object(ue.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
original_throttle = performance.get_editor_property('bThrottleCPUWhenNotForeground')
performance.set_editor_property('bThrottleCPUWhenNotForeground',False)
pawn.disable_input(pc)
pawn.do_stop_firing();pawn.do_stop_aiming();pawn.do_stop_sprinting();pawn.do_move(0,0)
pawn.get_movement_component().stop_movement_immediately();pawn.do_equip_weapon_slot(0)
state['initializing']=True


def check(condition,description):
    if not condition:
        raise AssertionError(description)
    state['checks'].append(description)


def weapon():
    return pawn.get_current_weapon()


def sight_in_camera():
    camera = pawn.get_component_by_class(ue.CameraComponent)
    mesh = weapon().get_first_person_mesh()
    point = ue.MathLibrary.transform_location(mesh.get_world_transform(),weapon().get_editor_property('sight_location'))
    return ue.MathLibrary.inverse_transform_location(camera.get_world_transform(),point)


def loadout_and_sprint():
    check(pawn.get_weapon_count() == 3, 'Loadout contains exactly three weapon slots')
    arms = next(c for c in pawn.get_components_by_class(ue.SkeletalMeshComponent) if c.get_name()=='First Person Mesh')
    state['rest_arms_z'] = arms.get_world_location().z
    check(1.2<=weapon().get_editor_property('reload_duration')<=1.4, 'Rifle reload uses the requested short duration')
    check(pawn.get_arms_presentation().get_skinned_asset() is not None, 'Paired arms use the same animated character rig')
    check(pawn.get_arms_presentation().get_attach_parent()==pawn.get_component_by_class(ue.CapsuleComponent) and not pawn.get_arms_presentation().get_editor_property('use_attach_parent_bound'), 'Displayed arms use a stable capsule parent and independent visibility bounds')
    pawn.do_equip_weapon_slot(2)
    check(pawn.is_switching_weapons(), 'Weapon selection begins the stow/draw transition')
    state['before_switch_ammo'] = weapon().get_bullet_count()


def stow_pose():
    check(pawn.get_equipped_weapon_slot() == 0, 'Old weapon remains equipped during the stow motion')
    arms = next(c for c in pawn.get_components_by_class(ue.SkeletalMeshComponent) if c.get_name()=='First Person Mesh')
    check(arms.get_world_location().z < state['rest_arms_z']-3, 'Stow lowers the complete hands-and-gun assembly')
    pawn.do_start_firing()
    pawn.do_stop_firing()
    check(weapon().get_bullet_count()==state['before_switch_ammo'], 'Stowed weapon cannot fire during a switch')


def select_pistol():
    check('GrenadeLauncher' in weapon().get_class().get_name(), 'Slot 3 selects the launcher')
    check(weapon().get_bullet_count()==weapon().get_magazine_size(), 'Released switch-time input does not fire the new weapon')
    pawn.do_equip_weapon_slot(1)


def select_rifle():
    check('Pistol' in weapon().get_class().get_name(), 'Slot 2 selects the pistol')
    pawn.do_equip_weapon_slot(2)
    pawn.do_equip_weapon_slot(0)


def start_sprint():
    check('Rifle' in weapon().get_class().get_name(), 'Slot 1 selects the rifle')
    check(not pawn.is_switching_weapons(), 'Rapid slot changes settle on the last requested weapon')
    pawn.do_equip_weapon_slot(3)
    check(pawn.get_equipped_weapon_slot() == 0, 'Out-of-range weapon slot input is ignored')
    state['walk_speed'] = pawn.get_movement_component().max_walk_speed
    grip=ue.MathLibrary.inverse_transform_location(weapon().get_first_person_mesh().get_world_transform(),pawn.get_arms_presentation().get_socket_location('hand_l'))
    state['sprint_grip']=[grip.x,grip.y,grip.z]
    grip=ue.MathLibrary.inverse_transform_location(weapon().get_first_person_mesh().get_world_transform(),pawn.get_arms_presentation().get_socket_location('hand_r'))
    state['sprint_right_grip']=[grip.x,grip.y,grip.z]
    pawn.do_start_sprinting()
    state['drive_forward'] = True
    pawn.do_move(0,1)


def sprinting():
    check(pawn.get_movement_component().max_walk_speed > state['walk_speed']*1.4, 'Held sprint increases forward movement speed')
    check(pawn.is_sprinting(), 'Sprint plays the weapon-holding arms animation')
    point=sight_in_camera()
    check(point.x>10 and abs(point.z)<point.x*0.65, 'Sprint keeps the carried weapon in view')
    grip=ue.MathLibrary.inverse_transform_location(weapon().get_first_person_mesh().get_world_transform(),pawn.get_arms_presentation().get_socket_location('hand_l'))
    check((grip-ue.Vector(*state['sprint_grip'])).length()<5, 'Sprint keeps the support hand on the weapon')
    grip=ue.MathLibrary.inverse_transform_location(weapon().get_first_person_mesh().get_world_transform(),pawn.get_arms_presentation().get_socket_location('hand_r'))
    check((grip-ue.Vector(*state['sprint_right_grip'])).length()<3, 'Sprint keeps the firing hand and fingers gripping the weapon')
    pawn.do_start_aiming()


def sprint_aim_transition():
    check(pawn.get_movement_component().max_walk_speed <= state['walk_speed'], 'Aiming takes priority over sprint speed')
    check(not pawn.is_sprinting(), 'Aiming blends out the sprint pose')
    check(pawn.get_component_by_class(ue.CameraComponent).field_of_view<75, 'Held aim input provides a clear zoom')
    # Allow the aim blend to settle before measuring the sight below.
    pawn.do_stop_aiming()
    pawn.do_stop_sprinting()
    state['drive_forward'] = False
    pawn.do_move(0,0)
    pawn.get_movement_component().stop_movement_immediately()
    pawn.set_actor_location(origin,False,True)


def first_shot():
    camera = pawn.get_component_by_class(ue.CameraComponent)
    check(camera.get_attach_parent()==pawn.get_component_by_class(ue.CapsuleComponent), 'Camera is isolated from animated head and hand movement')
    check(camera.field_of_view>87, 'Releasing aim restores the normal field of view')
    state['magazine'] = weapon().get_magazine_size()
    check(weapon().get_bullet_count() == state['magazine'], 'Starts with a loaded rifle')
    pawn.do_start_firing()
    check(weapon().get_bullet_count() == state['magazine']-1, 'First shot fires synchronously with input')
    pawn.do_start_firing()
    check(weapon().get_bullet_count() == state['magazine']-1, 'Duplicate trigger input cannot double-fire')
    pawn.do_stop_firing()
    pawn.do_start_firing()
    pawn.do_stop_firing()


def canceled_trigger():
    check(weapon().get_bullet_count() == state['magazine']-1, 'Released buffered input cannot fire later')
    state['before_burst'] = weapon().get_bullet_count()
    state['burst_time'] = ue.GameplayStatics.get_time_seconds(world)
    pawn.do_start_firing()


def stop_burst():
    pawn.do_stop_firing()
    fired = state['before_burst'] - weapon().get_bullet_count()
    elapsed = ue.GameplayStatics.get_time_seconds(world)-state['burst_time']
    state['details']['burst'] = {'shots':fired,'seconds':elapsed}
    check(2 <= fired <= math.floor(elapsed/0.105)+2, 'Held rifle trigger repeats within the configured cadence')
    state['stopped_ammo'] = weapon().get_bullet_count()


def start_reload():
    check(weapon().get_bullet_count() == state['stopped_ammo'], 'Trigger release stops the automatic-fire timer')
    pawn.do_reload()
    state['watch_reload_pose'] = True
    state['reload_pose_samples'] = 0
    state['reload_pose_visible'] = True
    state['reload_elbows_below_view'] = True
    state['forearm_length_error'] = 0.0
    state['magazine_hidden_seen'] = False
    state['reload_max_frame_turn']=0.0
    state['reload_quaternion']=None
    state['reload_camera'] = pawn.get_component_by_class(ue.CameraComponent).get_world_location().to_tuple()
    check(weapon().is_reloading(), 'Partial magazine starts a timed reload')


def during_reload():
    check(0 < weapon().get_reload_progress() < 1, 'Reload progress advances over time')
    check(weapon().get_bullet_count() == state['stopped_ammo'], 'Ammo is not granted before the reload finishes')
    location = pawn.get_component_by_class(ue.CameraComponent).get_world_location()
    check((location-ue.Vector(*state['reload_camera'])).length()<0.1, 'Reload animation does not bob the camera')
    pawn.do_start_firing()
    pawn.do_stop_firing()


def magazine_removed():
    check(weapon().is_magazine_detached(), 'Rifle magazine physically separates from the receiver')
    drops=ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Script/ProjectFG.ShooterDroppedMagazine'))
    check(len(drops)>0, 'Spent rifle magazine becomes a world physics object')
    state['dropped_magazine']=drops[-1]
    component=drops[-1].get_component_by_class(ue.StaticMeshComponent)
    check(component.is_simulating_physics(), 'Discarded magazine falls and collides with the floor')


def finish_reload():
    check(not weapon().is_reloading() and weapon().get_bullet_count() == state['magazine'], 'Reload seats one full magazine')
    check(weapon().get_bullet_count() == state['magazine'], 'Released reload-time trigger causes no phantom shot')
    state['watch_reload_pose'] = False
    check(state['reload_pose_samples']>10 and state['reload_pose_visible'], 'Rifle receiver remains in view throughout the complete reload')
    check(state['reload_elbows_below_view'], 'Both elbows stay below the viewpoint during reload')
    check(state['forearm_length_error']<0.1, 'Reload never stretches the visible forearms')
    check(state['magazine_hidden_seen'], 'Removed magazine is absent while the support hand retrieves a new one')
    check(state['reload_max_frame_turn']<3, 'Rifle reload settles without the full-body wrist rotation shaking the receiver')
    pickups = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Game/Variant_Shooter/Blueprints/Pickups/BP_ShooterPickup.BP_ShooterPickup_C'))
    pistol = next(a for a in pickups if 'Pistol' in str(a.get_editor_property('weapon_type').row_name))
    pawn.set_actor_location(pistol.get_actor_location()+ue.Vector(0,0,85),False,True)


def pistol_shot():
    check('Pistol' in weapon().get_class().get_name(), 'Existing pickup grants the pistol')
    check(weapon().get_editor_property('reload_duration')>=1.45, 'Pistol reload is slowed along with the rifle')
    pawn.set_actor_location(origin,False,True)
    state['pistol_before'] = weapon().get_bullet_count()
    pawn.do_start_firing()


def pistol_held():
    check(weapon().get_bullet_count() == state['pistol_before']-1, 'Held semi-auto trigger fires exactly once')
    pawn.do_stop_firing()
    pawn.do_start_firing()
    pawn.do_stop_firing()
    state['pistol_partial'] = weapon().get_bullet_count()
    pawn.do_reload()
    check(weapon().is_reloading(), 'Pistol can reload a partial magazine')
    pawn.do_equip_weapon_slot(0)
    check(pawn.is_switching_weapons(), 'Weapon switching remains available during reload')


def canceled_reload():
    pawn.do_equip_weapon_slot(1)


def inspect_canceled_reload():
    check(not weapon().is_reloading() and weapon().get_bullet_count() == state['pistol_partial'], 'Switching cancels reload without granting ammo offscreen')
    pawn.do_equip_weapon_slot(0)


def start_zero_camera():
    pawn.set_editor_property('camera_recoil_scale',0.0)
    state['camera_before'] = pc.get_control_rotation()
    pawn.do_start_firing()


def zero_camera():
    pawn.do_stop_firing()
    view = pc.get_control_rotation()
    check(abs(view.pitch-state['camera_before'].pitch)<0.001 and abs(view.yaw-state['camera_before'].yaw)<0.001, 'Camera recoil zero produces no shot-induced aim drift')
    check(abs(view.roll)<0.001, 'Firing never rolls the camera')
    pawn.do_reload()


def aim_target():
    targets = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Script/ProjectFG.ShooterTrainingTarget'))
    state['target'] = min(targets,key=lambda a:(a.get_actor_location()-origin).length())
    camera = pawn.get_component_by_class(ue.CameraComponent)
    pc.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),state['target'].get_actor_location()))
    pawn.do_start_aiming()


def shoot_target():
    point = sight_in_camera()
    check(abs(point.y)<0.2 and abs(point.z)<0.2, 'ADS aligns the rear sight with the center of the camera')
    state['watch_target'] = True
    state['target_was_down'] = False
    pawn.do_start_firing()


def target_down():
    pawn.do_stop_firing()
    check(state['target_was_down'], 'Projectiles damage and knock down the aimed target')
    pawn.do_stop_aiming()


def target_reset():
    check(not state['target'].is_down(), 'Knocked-down targets reset for another burst')
    pawn.set_editor_property('camera_recoil_scale',original_camera_recoil)
    pc.set_control_rotation(rotation)
    pawn.do_reload()


def empty_magazine():
    check(weapon().get_bullet_count() == state['magazine'], 'Full magazine is ready for empty-reload test')
    state['watch_empty'] = True
    state['empty_seen'] = False
    pawn.do_start_firing()


def empty_reload_finished():
    check(state['empty_seen'], 'An empty magazine starts automatic reload with zero rounds')
    check(not weapon().is_reloading() and weapon().get_bullet_count() == state['magazine'], 'Empty reload finishes without resuming after trigger release')
    pawn.do_stop_firing()
    pc.set_control_rotation(rotation)


def prepare_headshots():
    drop=state.pop('dropped_magazine',None)
    check(not ue.SystemLibrary.is_valid(drop), 'Discarded magazines expire instead of accumulating on the floor')
    pawn.do_equip_weapon_slot(1)


def aim_body():
    check(not pawn.is_switching_weapons(), 'Draw animation finishes before the next shot')
    pawn.set_editor_property('camera_recoil_scale',0.0)
    targets = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Script/ProjectFG.ShooterTrainingTarget'))
    fresh=[a for a in targets if abs(a.get_remaining_health()-100)<0.01 and not a.is_down()]
    check(bool(fresh), 'An undamaged fixture is available for the headshot sequence')
    state['head_target'] = min(fresh,key=lambda a:a.get_actor_location().y)
    target = state['head_target']
    check(abs(target.get_remaining_health()-100)<0.01, 'Headshot test begins with a fresh target')
    camera = pawn.get_component_by_class(ue.CameraComponent)
    pc.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),target.get_actor_location()))
    pawn.do_start_aiming()


def single_shot():
    pawn.do_start_firing()
    pawn.do_stop_firing()


def body_impact():
    target = state['head_target']
    check(abs(target.get_remaining_health()-75)<0.1, 'Body shot applies ordinary point damage')
    check(not pawn.was_last_hit_headshot(), 'Body shot is never classified as a headshot')
    check(len(target.get_components_by_class(ue.DecalComponent))>0, 'A surface-attached bullet mark remains at the impact point')
    bullets = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Game/Variant_Shooter/Blueprints/Pickups/Projectiles/BP_ShooterProjectile_Bullet.BP_ShooterProjectile_Bullet_C'))
    check(len(bullets)==0, 'The spent bullet mesh does not remain embedded in the target')
    effects = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Script/ProjectFG.ShooterImpactEffect'))
    check(any(not e.is_critical_impact() for e in effects), 'Body shot spawns a compact local impact effect')
    camera = pawn.get_component_by_class(ue.CameraComponent)
    pc.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),target.get_head_location()))


def first_headshot():
    target = state['head_target']
    check(pawn.was_last_hit_headshot(), 'Head collider produces a headshot confirmation')
    check(abs(target.get_remaining_health()-12.5)<0.1, 'Headshot multiplier is applied exactly once')
    check(abs(pawn.get_last_confirmed_damage()-62.5)<0.1, 'Headshot HUD uses server-confirmed damage')
    effects = ue.GameplayStatics.get_all_actors_of_class(world,ue.load_class(None,'/Script/ProjectFG.ShooterImpactEffect'))
    check(any(e.is_critical_impact() for e in effects), 'Headshot spawns the distinct critical burst')


def lethal_headshot():
    check(state['head_target'].is_down() and pawn.was_last_hit_headshot(), 'Lethal headshot preserves critical feedback and knocks the target down')
    pawn.do_stop_aiming()


def finish_headshot_checks():
    target = state['head_target']
    check(not target.is_down() and abs(target.get_remaining_health()-100)<0.01, 'Head and body restore together after a critical kill')
    pawn.set_editor_property('camera_recoil_scale',original_camera_recoil)
    pc.set_control_rotation(rotation)
    pawn.do_reload()


def spawn_npc_check():
    npc_class = ue.load_class(None,'/Game/Variant_Shooter/Blueprints/AI/BP_ShooterNPC.BP_ShooterNPC_C')
    ue.SystemLibrary.execute_console_command(world,'EnableCheats',pc)
    ue.SystemLibrary.execute_console_command(world,'Summon /Game/Variant_Shooter/Blueprints/AI/BP_ShooterNPC.BP_ShooterNPC_C',pc)
    npcs = ue.GameplayStatics.get_all_actors_of_class(world,npc_class)
    check(len(npcs)==1, 'Real character fixture spawns for capsule/bone hit validation')
    npc = npcs[0]
    controller = npc.get_controller()
    if controller:
        brain = controller.get_editor_property('brain_component')
        if brain: brain.stop_logic('GunFeel validation')
        controller.un_possess()
    npc.get_movement_component().disable_movement()
    npc.set_actor_location(ue.Vector(1100,-700,96),False,True)
    state['npc_fixture'] = npc
    pawn.set_editor_property('camera_recoil_scale',0.0)


def pistol_slide_check():
    check(weapon().is_reloading() and weapon().get_action_travel()>3.0, 'Pistol slide physically racks backward after the magazine is seated')
    check(not weapon().is_magazine_detached() and weapon().get_magazine_presentation().is_visible(), 'Pistol magazine is attached before the slide action')


def aim_npc_body():
    npc = state['npc_fixture']
    mesh = npc.get_component_by_class(ue.SkeletalMeshComponent)
    camera = pawn.get_component_by_class(ue.CameraComponent)
    pc.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),mesh.get_socket_location('spine_03')))
    pawn.do_start_aiming()


def npc_body_hit():
    npc = state['npc_fixture']
    check(abs(npc.get_editor_property('current_hp')-75)<0.1 and not pawn.was_last_hit_headshot(), 'Character torso hit remains a body hit despite capsule collision')
    mesh = npc.get_component_by_class(ue.SkeletalMeshComponent)
    camera = pawn.get_component_by_class(ue.CameraComponent)
    pc.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),mesh.get_socket_location('head')+ue.Vector(0,0,7)))


def npc_head_hit():
    npc = state['npc_fixture']
    check(abs(npc.get_editor_property('current_hp')-12.5)<0.1 and pawn.was_last_hit_headshot(), 'Character head shot resolves the head bone behind the capsule')
    pawn.do_stop_aiming()
    pawn.set_editor_property('camera_recoil_scale',original_camera_recoil)
    pc.set_control_rotation(rotation)
    npc.destroy_actor()
    pawn.do_reload()


def select_launcher_for_reload():
    pawn.do_equip_weapon_slot(2)


def launcher_shot():
    state['launcher_before']=weapon().get_bullet_count()
    pawn.do_start_firing()
    pawn.do_stop_firing()


def launcher_reload():
    pawn.do_reload()


def launcher_open():
    check(weapon().is_reloading() and weapon().get_action_travel()>0.8, 'Launcher opens its loading assembly before inserting a grenade')
    check(weapon().get_round_presentation().get_editor_property('static_mesh') is not None, 'Launcher uses a visible physical grenade round')
    check(weapon().get_round_presentation().is_visible(), 'Grenade is visibly held while loading through the open port')


def launcher_closed():
    check(not weapon().is_reloading() and weapon().get_bullet_count()==weapon().get_magazine_size(), 'Direct grenade loading closes the chamber and commits ammunition')
    check(weapon().get_action_travel()<0.01 and not weapon().get_round_presentation().is_visible(), 'Loaded round disappears inside the closed launcher')
    pawn.do_equip_weapon_slot(0)


steps = [(0.0,loadout_and_sprint),(0.15,stow_pose),(0.9,select_pistol),(1.0,select_rifle),(1.0,start_sprint),(0.4,sprinting),(0.3,sprint_aim_transition),(0.6,first_shot),(0.3,canceled_trigger),(0.48,stop_burst),(0.3,start_reload),
         (0.15,during_reload),(0.45,magazine_removed),(1.2,finish_reload),(1.1,pistol_shot),(0.65,pistol_held),
         (2.5,canceled_reload),(1.0,inspect_canceled_reload),(1.0,start_zero_camera),(0.35,zero_camera),(3.0,aim_target),(0.5,shoot_target),
         (1.5,target_down),(1.9,target_reset),(3.0,empty_magazine),(6.6,empty_reload_finished),
         (0.2,prepare_headshots),(1.0,aim_body),(0.25,single_shot),(0.18,body_impact),
         (0.2,single_shot),(0.18,first_headshot),(0.2,single_shot),(0.18,lethal_headshot),(1.9,finish_headshot_checks),
         (1.8,pistol_slide_check),(0.95,spawn_npc_check),(0.3,aim_npc_body),(0.25,single_shot),(0.18,npc_body_hit),(0.2,single_shot),(0.18,npc_head_hit),
         (2.6,select_launcher_for_reload),(1.0,launcher_shot),(0.35,launcher_reload),(1.0,launcher_open),(1.9,launcher_closed)]
step_index = 0
elapsed = 0.0
last_game_time = ue.GameplayStatics.get_time_seconds(world)


def tick(dt):
    global elapsed,step_index,handle,last_game_time
    try:
        now = ue.GameplayStatics.get_time_seconds(world)
        if state.get('initializing'):
            last_game_time=now
            if pawn.is_switching_weapons():return
            if weapon().get_bullet_count()!=weapon().get_magazine_size():
                if not weapon().is_reloading():pawn.do_reload()
                return
            state['initializing']=False
        elapsed += now-last_game_time
        last_game_time = now
        if state.get('drive_forward'):
            pawn.do_move(0,1)
        if state.get('watch_reload_pose') and (not weapon().is_reloading() or weapon().get_reload_progress()>.65):
            camera=pawn.get_component_by_class(ue.CameraComponent)
            q=ue.MathLibrary.make_relative_transform(weapon().get_first_person_mesh().get_world_transform(),camera.get_world_transform()).rotation
            current=[q.x,q.y,q.z,q.w]
            previous=state['reload_quaternion']
            if previous:
                angle=math.degrees(2*math.acos(min(1,abs(sum(a*b for a,b in zip(current,previous))))))
                state['reload_max_frame_turn']=max(state['reload_max_frame_turn'],angle)
            state['reload_quaternion']=current
        if state.get('watch_reload_pose') and weapon().is_reloading():
            point = sight_in_camera()
            state['reload_pose_samples'] += 1
            state['magazine_hidden_seen'] |= not weapon().get_magazine_presentation().is_visible()
            state['reload_pose_visible'] &= point.x>10 and abs(point.y)<point.x*0.7 and abs(point.z)<point.x*0.5
            arms=pawn.get_arms_presentation()
            source=next(c for c in pawn.get_components_by_class(ue.SkeletalMeshComponent) if c.get_name()=='First Person Mesh')
            camera=pawn.get_component_by_class(ue.CameraComponent)
            for side in ['l','r']:
                elbow=arms.get_socket_location('lowerarm_'+side)
                wrist=arms.get_socket_location('hand_'+side)
                state['reload_elbows_below_view'] &= ue.MathLibrary.inverse_transform_location(camera.get_world_transform(),elbow).z<0
                expected=(source.get_socket_location('lowerarm_'+side)-source.get_socket_location('hand_'+side)).length()
                state['forearm_length_error']=max(state['forearm_length_error'],abs((elbow-wrist).length()-expected))
        if state.get('watch_target') and state['target'].is_down():
            state['target_was_down'] = True
            state['watch_target'] = False
            pawn.do_stop_firing()
        if state.get('watch_empty') and weapon().is_reloading():
            check(weapon().get_bullet_count() == 0, 'Empty reload does not refill the magazine immediately')
            state['watch_empty'] = False
            state['empty_seen'] = True
            pawn.do_stop_firing()
        delay,action = steps[step_index]
        if action==pistol_slide_check and elapsed<4 and (not weapon().is_reloading() or weapon().get_reload_progress()<.86):return
        if elapsed >= delay:
            action()
            elapsed = 0.0
            step_index += 1
            if step_index == len(steps):
                state['passed'] = True
                state.pop('target',None)
                state.pop('head_target',None)
                state.pop('npc_fixture',None)
                state.pop('camera_before',None)
                output.write_text(json.dumps(state,indent=2),encoding='utf-8')
                ue.log('GUNFEEL_VERIFICATION_OK '+str(len(state['checks']))+' checks')
                performance.set_editor_property('bThrottleCPUWhenNotForeground',original_throttle)
                pawn.enable_input(pc)
                ue.unregister_slate_post_tick_callback(handle)
    except Exception:
        pawn.do_stop_firing()
        pawn.do_stop_aiming()
        pawn.do_stop_sprinting()
        state['drive_forward'] = False
        pawn.do_move(0,0)
        pawn.get_movement_component().stop_movement_immediately()
        pawn.set_editor_property('camera_recoil_scale',original_camera_recoil)
        state['passed'] = False
        state['error'] = traceback.format_exc()
        state.pop('target',None)
        state.pop('head_target',None)
        state.pop('dropped_magazine',None)
        npc = state.pop('npc_fixture',None)
        if npc: npc.destroy_actor()
        state.pop('camera_before',None)
        output.write_text(json.dumps(state,indent=2),encoding='utf-8')
        ue.log_error('GUNFEEL_VERIFICATION_FAILED '+state['error'])
        performance.set_editor_property('bThrottleCPUWhenNotForeground',original_throttle)
        pawn.enable_input(pc)
        ue.unregister_slate_post_tick_callback(handle)


handle = ue.register_slate_post_tick_callback(tick)
ue.log('GUNFEEL_VERIFICATION_STARTED')
