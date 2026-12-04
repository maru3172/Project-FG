"""PIE black-box sprint/jump capture. Run with editor_command.py after StartPIE.

Optional globals: output_name, repeats (default 3), include_controls (default True),
slots (default [0, 1, 2]), screenshot_prefix (optional visual pass, affects timing).
Uses actual jump input and falling/landing, with no runtime instrumentation.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

w = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert w and 'Lvl_GunFeel' in w.get_path_name(), 'Start PIE in Lvl_GunFeel first'
p = u.GameplayStatics.get_player_pawn(w, 0)
pc = u.GameplayStatics.get_player_controller(w, 0)
assert p and pc
movement = p.get_movement_component()
camera = p.get_component_by_class(u.CameraComponent)
origin = p.get_actor_location()
rotation = pc.get_control_rotation()
original_damage = p.get_editor_property('can_be_damaged')
original_pause = u.GameplayStatics.is_game_paused(w)
original_dilation = u.GameplayStatics.get_global_time_dilation(w)
original_slate_throttle = u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
original_slot = p.get_equipped_weapon_slot()
output = Path(u.Paths.project_saved_dir()) / 'Codex' / globals().get('output_name', 'SprintJump.json')
cases = [{'slot': slot, 'mode': 'sprint', 'repeat': repeat + 1}
         for slot in globals().get('slots', range(3)) for repeat in range(globals().get('repeats', 3))]
if globals().get('include_controls', True):
    cases += [{'slot': 0, 'mode': 'release', 'repeat': 1},
              {'slot': 0, 'mode': 'walk', 'repeat': 1}]
report = {'passed': None, 'map': '/Game/Variant_Shooter/GunFeel/Lvl_GunFeel',
          'engine': u.SystemLibrary.get_engine_version(), 'cases': [], 'checks': []}
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(report), encoding='utf-8')
p.disable_input(pc)
p.set_editor_property('can_be_damaged', False)
u.GameplayStatics.set_game_paused(w, False)
u.GameplayStatics.set_global_time_dilation(w, 1)
u.SystemLibrary.execute_console_command(w, 'Slate.bAllowThrottling 0', pc)
stage = 'setup'
index = -1
deadline = 0
timeout = time.monotonic() + 120
handle = None


def check(ok, message):
    report['checks'].append({'passed': bool(ok), 'case': index, 'message': message})


def finish(error=None):
    if handle is not None:
        u.unregister_slate_post_tick_callback(handle)
    if error:
        report['error'] = error
    report['passed'] = not error and all(x['passed'] for x in report['checks'])
    try:
        p.do_jump_end()
        p.do_stop_sprinting()
        p.do_stop_firing()
        p.do_move(0, 0)
        movement.stop_movement_immediately()
        p.set_actor_location(origin, False, True)
        movement.set_movement_mode(u.MovementMode.MOVE_WALKING)
        pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged', original_damage)
        p.do_equip_weapon_slot(original_slot)
        p.enable_input(pc)
        u.GameplayStatics.set_global_time_dilation(w, original_dilation)
        u.GameplayStatics.set_game_paused(w, original_pause)
        u.SystemLibrary.execute_console_command(w, 'Slate.bAllowThrottling ' + str(int(original_slate_throttle)), pc)
    except Exception:
        report['cleanup_error'] = traceback.format_exc()
        report['passed'] = False
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
    u.log('SPRINT_JUMP_CAPTURED ' + str(output) + ' passed=' + str(report['passed']))


def sample(now):
    gun = p.get_current_weapon().get_first_person_mesh()
    eye = camera.get_world_transform()
    relative = u.MathLibrary.make_relative_transform(gun.get_world_transform(), eye)
    arms = p.get_arms_presentation()
    hands = {name: u.MathLibrary.inverse_transform_location(eye, arms.get_socket_location(name)).to_tuple()
             for name in ['hand_l', 'hand_r']}
    grips = {name: u.MathLibrary.inverse_transform_location(gun.get_world_transform(), arms.get_socket_location(name)).to_tuple()
             for name in ['hand_l', 'hand_r']}
    velocity = p.get_velocity()
    muzzle = gun.get_socket_transform(p.get_current_weapon().get_editor_property('muzzle_socket_name'))
    direction = u.MathLibrary.inverse_transform_direction(eye, u.MathLibrary.get_forward_vector(muzzle.rotation.rotator()))
    return {'t': now - start, 'air_t': now - takeoff if takeoff is not None else None,
            'falling': movement.is_falling(), 'sprinting': p.is_sprinting(),
            'speed_xy': math.hypot(velocity.x, velocity.y), 'velocity_z': velocity.z,
            'max_walk_speed': movement.get_editor_property('max_walk_speed'),
            'gun_p': relative.translation.to_tuple(), 'gun_q': relative.rotation.to_tuple(),
            'hands': hands, 'grips': grips,
            'camera_relative': camera.get_editor_property('relative_location').to_tuple(),
            'muzzle_pitch': math.degrees(math.atan2(direction.z, math.hypot(direction.x, direction.y)))}


def spread(samples, key, axis):
    values = [x[key][axis] for x in samples]
    return max(values) - min(values)


def assess(case):
    samples = case['samples']
    air = [s for s in samples if s['falling']]
    ground = [s for s in samples if s['air_t'] is None and s['t'] > .75]
    settled_air = [s for s in air if s['air_t'] > .2]
    landing = [s for s in samples if s['air_t'] is not None and not s['falling'] and s['air_t'] > .1]
    check(len(air) >= 5 and len(settled_air) >= 3, 'Actual jump has airborne samples')
    check(len(landing) >= 5, 'Actual jump returns to the ground')
    if not air or not settled_air or not ground:
        return
    metrics = {'air_samples': len(air), 'ground_samples': len(ground),
               'settled_air_samples': len(settled_air),
               'air_sprint_frames': sum(s['sprinting'] for s in air),
               'air_speed_min': min(s['speed_xy'] for s in air),
               'air_speed_max': max(s['speed_xy'] for s in air),
               'ground_gun_y_range_cm': spread(ground, 'gun_p', 1),
               'air_gun_y_range_cm': spread(settled_air, 'gun_p', 1),
               'air_gun_z_range_cm': spread(settled_air, 'gun_p', 2),
               'ground_left_hand_y_range_cm': max(s['hands']['hand_l'][1] for s in ground) - min(s['hands']['hand_l'][1] for s in ground),
               'air_left_hand_y_range_cm': max(s['hands']['hand_l'][1] for s in settled_air) - min(s['hands']['hand_l'][1] for s in settled_air),
               'air_muzzle_pitch_min': min(s['muzzle_pitch'] for s in settled_air),
               'air_muzzle_pitch_max': max(s['muzzle_pitch'] for s in settled_air),
               'max_frame_gap_s': max(b['t'] - a['t'] for a, b in zip(samples, samples[1:]))}
    case['metrics'] = metrics
    check(all(math.dist(samples[0]['camera_relative'], s['camera_relative']) < .001 for s in samples), 'No added camera-relative bob')
    if case['mode'] == 'sprint':
        check(all(s['sprinting'] for s in ground + air + landing), 'Sprint carry stays active from ground through air and landing')
        check(all(abs(s['max_walk_speed'] - 900) < .1 for s in air), 'Sprint speed setting stays 900 cm/s in air')
        check(metrics['air_speed_min'] > 880, 'Sprint jump preserves horizontal movement speed')
        check(metrics['air_gun_y_range_cm'] < .5, 'Airborne lateral gun swing settles below 0.5 cm')
        check(.25 < metrics['air_gun_z_range_cm'] < 4, 'Airborne gravity carry stays visible and bounded')
        z=[s['gun_p'][2] for s in settled_air];gravity=[-s['velocity_z'] for s in settled_air]
        mz=sum(z)/len(z);mg=sum(gravity)/len(gravity)
        covariance=sum((a-mz)*(b-mg) for a,b in zip(z,gravity))
        denominator=math.sqrt(sum((a-mz)**2 for a in z)*sum((b-mg)**2 for b in gravity))
        metrics['air_height_gravity_correlation']=covariance/max(denominator,1e-9)
        check(metrics['air_height_gravity_correlation']>.7, 'Air carry follows vertical velocity instead of a footfall cycle')
        check(ground[-1]['sprinting'] and metrics['ground_gun_y_range_cm'] > 1.5, 'Ground run still has lateral stride')
        check(spread(landing[-min(len(landing), 25):], 'gun_p', 1) > 1, 'Lateral stride resumes after landing')
        for hand in (['hand_r'] if case['slot'] == 1 else ['hand_l', 'hand_r']):
            reference = ground[-1]['grips'][hand]
            check(max(math.dist(reference, s['grips'][hand]) for s in air) < .1, hand + ' keeps its weapon grip in flight')
        if case['slot'] == 1:
            check(metrics['air_left_hand_y_range_cm'] < .5, 'Pistol free hand also stops lateral stride in flight')
            check(metrics['air_muzzle_pitch_min'] > 50, 'Pistol keeps its raised one-handed carry')
    elif case['mode'] == 'release':
        check(any(s['sprinting'] for s in air if s['air_t'] < .2), 'Sprint is active before airborne Shift release')
        check(all(not s['sprinting'] for s in air if s['air_t'] > .35), 'Airborne Shift release exits sprint')
        check(all(not s['sprinting'] for s in landing), 'Released sprint stays off on landing')
    else:
        check(all(not s['sprinting'] for s in samples), 'Walking jump never starts sprint')


def begin_case(now):
    global index, stage, deadline, start, takeoff, released, captured
    index += 1
    if index == len(cases):
        finish()
        return
    p.do_jump_end()
    p.do_stop_sprinting()
    p.do_stop_aiming()
    p.do_stop_firing()
    p.do_move(0, 0)
    movement.stop_movement_immediately()
    p.set_actor_location(u.Vector(-350, -650, 110), False, True)
    movement.set_movement_mode(u.MovementMode.MOVE_WALKING)
    pc.set_control_rotation(u.Rotator())
    p.do_equip_weapon_slot(cases[index]['slot'])
    report['cases'].append(dict(cases[index], samples=[]))
    stage = 'equip'
    deadline = now + 1.2
    takeoff = None
    released = False
    captured = set()


def tick(dt):
    global stage, deadline, start, takeoff, released
    try:
        assert time.monotonic() < timeout, 'Sprint jump capture timed out'
        now = u.GameplayStatics.get_time_seconds(w)
        if stage == 'setup':
            begin_case(now)
            return
        case = report['cases'][-1]
        if stage in ['run', 'flight']:
            p.do_move(0, 1)
            if stage == 'flight':
                if movement.is_falling() and takeoff is None:
                    takeoff = now
                if takeoff is not None and now - takeoff > .2:
                    p.do_jump_end()
                    if case['mode'] == 'release' and not released:
                        p.do_stop_sprinting()
                        released = True
            case['samples'].append(sample(now))
            if globals().get('screenshot_prefix'):
                state = None
                if stage == 'run' and now - start > 1.1:
                    state = 'Ground'
                elif takeoff is not None and movement.is_falling() and now - takeoff > .35:
                    state = 'Air'
                elif takeoff is not None and not movement.is_falling() and now - takeoff > 1.05:
                    state = 'Landed'
                if state and state not in captured:
                    captured.add(state)
                    name = globals()['screenshot_prefix'] + str(case['slot']) + state + '.png'
                    path = (Path(u.Paths.project_saved_dir()) / 'Codex' / name).resolve()
                    u.SystemLibrary.execute_console_command(w, 'shot filename=' + str(path) + ' -nosuffix', pc)
        if now < deadline:
            return
        if stage == 'equip':
            assert not p.is_switching_weapons(), 'Weapon switch did not finish'
            if case['mode'] != 'walk':
                p.do_start_sprinting()
            p.do_move(0, 1)
            start = now
            deadline = now + 1.4
            stage = 'run'
        elif stage == 'run':
            p.do_jump_start()
            deadline = now + 1.8
            stage = 'flight'
        else:
            assess(case)
            begin_case(now)
    except Exception:
        finish(traceback.format_exc())


handle = u.register_slate_post_tick_callback(tick)
