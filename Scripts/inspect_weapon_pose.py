"""Pause a reproducible PIE weapon pose for visual inspection with the editor capture tool.

Run through runpy with slot, pose ('aim', 'reload', 'switch', 'hit', 'headshot'), and fraction globals.
"""
import json
from pathlib import Path
import unreal as ue

slot = globals().get('slot',0)
pose = globals().get('pose','reload')
fraction = globals().get('fraction',0.5)
world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world()
pawn = ue.GameplayStatics.get_player_pawn(world,0)
ue.GameplayStatics.set_game_paused(world,False)
performance = ue.get_default_object(ue.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
performance.set_editor_property('bThrottleCPUWhenNotForeground',False)
pawn.do_stop_firing()
pawn.do_stop_aiming()
pawn.do_stop_sprinting()
pawn.do_move(0,0)
pawn.get_movement_component().stop_movement_immediately()
needs_reset=pawn.get_current_weapon().is_reloading() and pawn.get_equipped_weapon_slot()==slot
pawn.do_equip_weapon_slot((slot+1)%3 if needs_reset else slot)
stage = -1 if needs_reset else 0
deadline = ue.GameplayStatics.get_time_seconds(world)+1.05


def tick(dt):
    global stage,deadline,handle
    now = ue.GameplayStatics.get_time_seconds(world)
    if pose=='sprint' and stage==2: pawn.do_move(0,1)
    if now < deadline: return
    weapon = pawn.get_current_weapon()
    if stage==-1:
        pawn.do_equip_weapon_slot(slot)
        deadline=now+1.05
        stage=0
    elif stage==0:
        if pose=='sprint':
            pawn.do_start_sprinting()
            pawn.do_move(0,1)
            deadline=now+0.6
            stage=2
        elif pose=='decal':
            target_class=ue.load_class(None,'/Script/ProjectFG.ShooterTrainingTarget')
            target=min(ue.GameplayStatics.get_all_actors_of_class(world,target_class),key=lambda a:(a.get_actor_location()-pawn.get_actor_location()).length())
            location=target.get_actor_location()
            pawn.set_actor_location(ue.Vector(location.x-150,location.y,96),False,True)
            camera=pawn.get_component_by_class(ue.CameraComponent)
            ue.GameplayStatics.get_player_controller(world,0).set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),location))
            deadline=now+0.25
            stage=4
        elif pose in ('hit','headshot'):
            target_class = ue.load_class(None,'/Script/ProjectFG.ShooterTrainingTarget')
            target = min(ue.GameplayStatics.get_all_actors_of_class(world,target_class),key=lambda a:(a.get_actor_location()-pawn.get_actor_location()).length())
            location = target.get_head_location() if pose=='headshot' else target.get_actor_location()
            camera = pawn.get_component_by_class(ue.CameraComponent)
            controller = ue.GameplayStatics.get_player_controller(world,0)
            controller.set_control_rotation(ue.MathLibrary.find_look_at_rotation(camera.get_world_location(),location))
            pawn.do_start_aiming()
            globals()['flight_time'] = (location-camera.get_world_location()).length()/24000
            deadline = now+0.7
            stage = 3
        elif pose=='aim':
            pawn.do_start_aiming()
            deadline = now+0.8
            stage = 2
        elif pose=='switch':
            pawn.do_equip_weapon_slot(globals().get('target_slot',(slot+1)%3))
            deadline = now+fraction
            stage = 2
        else:
            pawn.do_start_firing()
            pawn.do_stop_firing()
            deadline = now+0.2
            stage = 1
    elif stage==1:
        pawn.do_reload()
        deadline = now+weapon.get_editor_property('reload_duration')*fraction
        stage = 2
    elif stage==3:
        pawn.do_start_firing()
        pawn.do_stop_firing()
        deadline = now+globals()['flight_time']+fraction
        stage = 2
    elif stage==4:
        pawn.do_start_firing()
        pawn.do_stop_firing()
        deadline=now+0.4
        stage=2
    else:
        camera = pawn.get_component_by_class(ue.CameraComponent)
        mesh = weapon.get_first_person_mesh()
        sight = ue.MathLibrary.transform_location(mesh.get_world_transform(),weapon.get_editor_property('sight_location'))
        local = ue.MathLibrary.inverse_transform_location(camera.get_world_transform(),sight)
        data = {'pose':pose,'slot':slot,'fraction':fraction,'sight_camera_cm':local.to_tuple(),'reload_progress':weapon.get_reload_progress()}
        (Path(ue.Paths.project_saved_dir())/'Codex'/'PoseInspection.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
        ue.GameplayStatics.set_game_paused(world,True)
        ue.unregister_slate_post_tick_callback(handle)
        ue.log('POSE_INSPECTION_READY '+json.dumps(data))


handle = ue.register_slate_post_tick_callback(tick)
