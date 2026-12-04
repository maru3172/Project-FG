"""PIE: measure the actual grenade axis at the existing loading aperture.

Optional globals: rounds=1, repeats=3, output_name, record_only=False,
screenshot_prefix=None, dilation=1, cancel_mode=False (switch away mid-insertion).
Screenshots are a separate visual pass.
"""
import json
import math
from pathlib import Path
import time
import traceback
import unreal as u

w = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
assert w and 'Lvl_GunFeel' in w.get_path_name()
p = u.GameplayStatics.get_player_pawn(w, 0)
pc = u.GameplayStatics.get_player_controller(w, 0)
assert p and pc
origin = p.get_actor_location()
rotation = pc.get_control_rotation()
original_slot = p.get_equipped_weapon_slot()
original_damage = p.get_editor_property('can_be_damaged')
original_pause = u.GameplayStatics.is_game_paused(w)
original_dilation = u.GameplayStatics.get_global_time_dilation(w)
original_throttle = u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')
folder = Path(u.Paths.project_saved_dir()) / 'Codex'
output = folder / globals().get('output_name', 'LauncherLoading.json')
round_count = globals().get('rounds', 1)
repeat_count = globals().get('repeats', 3)
assert 1 <= round_count <= 4
report = {'passed': None, 'record_only': globals().get('record_only', False),
          'rounds': round_count, 'runs': [], 'checks': [], 'engine': u.SystemLibrary.get_engine_version()}
output.write_text(json.dumps(report), encoding='utf-8')
p.disable_input(pc)
p.set_editor_property('can_be_damaged', False)
p.do_stop_firing()
p.do_stop_sprinting()
p.do_stop_aiming()
p.do_move(0, 0)
p.get_movement_component().stop_movement_immediately()
p.set_actor_location(u.Vector(-350, -650, 110), False, True)
pc.set_control_rotation(u.Rotator(pitch=0, yaw=75, roll=0))
u.GameplayStatics.set_game_paused(w, False)
u.GameplayStatics.set_global_time_dilation(w, 1)
u.SystemLibrary.execute_console_command(w, 'Slate.bAllowThrottling 0', pc)
p.do_equip_weapon_slot(2)
stage = 'equip'
deadline = u.GameplayStatics.get_time_seconds(w) + 1.2
timeout = time.monotonic() + 120
handle = None
gun = None
shots = 0
captured = set()


def check(ok, message):
    report['checks'].append({'passed': bool(ok), 'message': message, 'run': len(report['runs']) - 1})


def finish(error=None):
    if handle is not None:
        u.unregister_slate_post_tick_callback(handle)
    if error:
        report['error'] = error
    report['passed'] = None if report['record_only'] and not error else not error and all(x['passed'] for x in report['checks'])
    try:
        u.GameplayStatics.set_global_time_dilation(w, original_dilation)
        u.GameplayStatics.set_game_paused(w, original_pause)
        p.do_stop_firing()
        p.do_stop_aiming()
        p.do_stop_sprinting()
        p.do_move(0, 0)
        p.get_movement_component().stop_movement_immediately()
        p.set_actor_location(origin, False, True)
        pc.set_control_rotation(rotation)
        p.set_editor_property('can_be_damaged', original_damage)
        p.do_equip_weapon_slot(original_slot)
        p.enable_input(pc)
        u.SystemLibrary.execute_console_command(w, 'Slate.bAllowThrottling ' + str(int(original_throttle)), pc)
    except Exception:
        report['cleanup_error'] = traceback.format_exc()
        report['passed'] = False
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
    u.log('LAUNCHER_LOADING_CAPTURED ' + str(output))


def capture(now):
    mesh = gun.get_first_person_mesh()
    frame = mesh.get_world_transform()
    round_mesh = gun.get_round_presentation()
    rt = u.MathLibrary.make_relative_transform(round_mesh.get_world_transform(), frame)
    bounds = round_mesh.get_editor_property('static_mesh').get_bounding_box()
    tip = u.MathLibrary.transform_location(rt, u.Vector(0, 0, bounds.max.z))
    tail = u.MathLibrary.transform_location(rt, u.Vector(0, 0, bounds.min.z))
    axis = u.MathLibrary.transform_direction(rt, u.Vector(0, 0, 1))
    wrist = p.get_arms_presentation().get_socket_location('hand_l')
    palm = wrist + (p.get_arms_presentation().get_socket_location('middle_01_l') - wrist) * .65
    palm = u.MathLibrary.inverse_transform_location(frame, palm)
    progress = gun.get_reload_progress()
    cycle = ((max(0, min(.99999, (progress - .26) / .52))) * round_count) % 1
    sample = {'t': now - start, 'p': progress, 'cycle': cycle,
              'cycle_index': min(round_count-1, int(max(0, min(.99999, (progress-.26)/.52))*round_count)),
              'visible': round_mesh.is_visible(), 'round_origin': rt.translation.to_tuple(),
              'round_tip': tip.to_tuple(), 'round_tail': tail.to_tuple(), 'round_axis': axis.to_tuple(), 'palm': palm.to_tuple(),
              'hatch_open': gun.get_action_travel(), 'ammo': gun.get_bullet_count()}
    report['runs'][-1]['samples'].append(sample)
    if globals().get('screenshot_prefix') and round_mesh.is_visible():
        for label, threshold in [('Approach', .28), ('Entry', .55), ('Seated', .82)]:
            if cycle >= threshold and label not in captured:
                captured.add(label)
                name = globals()['screenshot_prefix'] + label + '.png'
                u.SystemLibrary.execute_console_command(w, 'shot filename=' + str((folder / name).resolve()) + ' -nosuffix', pc)


def assess():
    run = report['runs'][-1]
    s = run['samples']
    # Check the actual grenade centerline, not the helper's desired hand path.
    port = gun.get_editor_property('action_mount_location') - u.Vector(0, 0, 2.5)
    run['port'] = port.to_tuple()
    entry = [x for x in s if x['visible'] and x['round_tip'][0] <= port.x and x['round_origin'][0] >= port.x - 5.1]
    check(bool(entry), 'A visible grenade actually crosses the open aperture')
    check(len({x['cycle_index'] for x in entry}) == round_count, 'Every missing grenade has its own visible insertion')
    if entry:
        run['metrics'] = {
            'entry_samples': len(entry),
            'max_axis_y_error_cm': max(abs(x['round_tip'][1] - port.y) for x in entry),
            'max_axis_z_error_cm': max(abs(x['round_tip'][2] - port.z) for x in entry),
            'min_z_cm': min(x['round_tip'][2] for x in entry),
            'max_z_cm': max(x['round_tip'][2] for x in entry),
            'max_axis_degrees': max(math.degrees(math.acos(max(-1, min(1, -x['round_axis'][0])))) for x in entry)}
        m = run['metrics']
        check(m['max_axis_y_error_cm'] < .1 and m['max_axis_z_error_cm'] < .1, 'Insertion centerline is within 0.1 cm of the actual port center')
        check(m['max_axis_degrees'] < 1, 'Grenade points along the port insertion axis')
        check(all(x['hatch_open'] > .99 for x in entry), 'Hatch stays fully open while the grenade passes through')
    seated = [x for x in s if x['visible'] and .85 <= x['cycle'] < .90]
    check(bool(seated) and all(x['round_tail'][0] < port.x for x in seated), 'Whole grenade passes the port face before the hand releases it')
    held = [x for x in s if x['visible'] and .28 <= x['cycle'] < .85]
    grip_errors = [math.dist(x['palm'], (x['round_origin'][0]+.4, x['round_origin'][1], x['round_origin'][2]-2)) for x in held]
    run['max_palm_grip_error_cm'] = max(grip_errors) if grip_errors else None
    check(bool(grip_errors) and max(grip_errors) < .25, 'Visible hand stays within 0.25 cm of its grenade grip during insertion')
    check(gun.get_bullet_count() == gun.get_magazine_size(), 'Reload restores the missing grenade count')
    check(not gun.get_round_presentation().is_visible() and gun.get_action_travel() < .01, 'Reload hides the inserted round and closes the hatch')


def tick(dt):
    global stage, deadline, gun, shots, start, captured
    try:
        assert time.monotonic() < timeout, 'Launcher loading capture timed out'
        now = u.GameplayStatics.get_time_seconds(w)
        if stage == 'reload' and gun.is_reloading():
            capture(now)
            if globals().get('cancel_mode') and gun.get_reload_progress() > .55:
                report['ammo_at_cancel'] = gun.get_bullet_count()
                check(gun.get_round_presentation().is_visible(), 'Cancel is exercised during visible insertion')
                p.do_equip_weapon_slot(0)
                stage = 'cancel_wait'
                deadline = now + 3
                return
        if now < deadline:
            return
        if stage == 'equip':
            assert not p.is_switching_weapons()
            gun = p.get_current_weapon()
            assert 'GrenadeLauncher' in gun.get_class().get_name()
            if gun.get_bullet_count() < gun.get_magazine_size():
                p.do_reload()
                deadline = now + 2.5 + .85 * (gun.get_magazine_size() - gun.get_bullet_count() - 1) + .3
                return
            report['runs'].append({'samples': []})
            shots = 0
            stage = 'shoot'
        if stage == 'shoot':
            p.do_start_firing()
            p.do_stop_firing()
            shots += 1
            deadline = now + .85
            stage = 'shoot' if shots < round_count else 'start_reload'
        elif stage == 'start_reload':
            assert gun.get_bullet_count() == gun.get_magazine_size() - round_count, 'Expected shots were not fired'
            u.GameplayStatics.set_global_time_dilation(w, globals().get('dilation', 1))
            p.do_reload()
            start = now
            deadline = now + 2.5 + .85 * (round_count - 1) + .3
            stage = 'reload'
            captured = set()
        elif stage == 'cancel_wait':
            check(p.get_equipped_weapon_slot() == 0 and not p.is_switching_weapons(), 'Weapon switch finishes after cancel')
            check(not gun.is_reloading() and gun.get_bullet_count() == report['ammo_at_cancel'], 'Canceled reload does not grant ammo later')
            check(not gun.get_round_presentation().is_visible() and gun.get_action_travel() < .01, 'Cancel hides the loose grenade and resets the hatch')
            finish()
        elif stage == 'reload':
            assert not gun.is_reloading(), 'Reload did not finish'
            assess()
            u.GameplayStatics.set_global_time_dilation(w, 1)
            if len(report['runs']) == repeat_count:
                finish()
            else:
                report['runs'].append({'samples': []})
                shots = 0
                stage = 'shoot'
                deadline = now + .2
    except Exception:
        finish(traceback.format_exc())


handle = u.register_slate_post_tick_callback(tick)
