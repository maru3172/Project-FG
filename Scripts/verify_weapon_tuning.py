"""Run with FG_TUNING_PROBE_DIR and FG_TUNING_PROBE_ROLE set.

Use Lvl_GunFeel standalone, or dedicated server/owner/observer processes sharing
a fresh report directory. Use Lvl_Region01 for the regional input regression.
"""
import json
import os
from pathlib import Path
import time
import traceback

import unreal as u


folder = Path(os.environ['FG_TUNING_PROBE_DIR'])
role = os.environ['FG_TUNING_PROBE_ROLE']
map_path = ('/Game/World/Prototype/Levels/Lvl_Region01.Lvl_Region01' if role == 'regional'
            else '/Game/Variant_Shooter/GunFeel/Lvl_GunFeel.Lvl_GunFeel')
report = {'passed': None, 'role': role, 'pid': os.getpid(), 'checks': []}
world = None
flow = None
ready_deadline = time.monotonic() + 100
next_step = 0.0


def write(name, value):
    target = folder / (name + '.json')
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(target)


def read(name):
    target = folder / (name + '.json')
    return json.loads(target.read_text(encoding='utf-8')) if target.exists() else None


def check(ok, description):
    report['checks'].append({'passed': bool(ok), 'description': description})
    assert ok, description


def wait_for(predicate, description, timeout=16):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        yield .08
    raise TimeoutError(description)


def command(pc, value):
    u.SystemLibrary.execute_console_command(world, value, pc)


def press(pc, key):
    # Forced keys send IE_Pressed each frame, so release on the next tick.
    command(pc, 'Input.+key ' + key)
    yield 0.0
    command(pc, 'Input.-key ' + key)
    yield .22


def weapon_state(weapon):
    state = weapon.get_tuning_state()
    return {'traits': [column.trait for column in state.columns],
            'masks': [column.excluded_mask for column in state.columns],
            'items': state.items, 'locked': state.locked_column, 'revision': state.revision}


def players():
    return [player for player in u.GameplayStatics.get_all_actors_of_class(world, u.ShooterCharacter)
            if player.get_editor_property('player_state') and player.get_current_weapon()]


def player_id(player):
    return player.get_editor_property('player_state').get_editor_property('player_id')


def server_flow():
    check(u.SystemLibrary.is_dedicated_server(world), 'Server is an independent dedicated world')
    write('ServerReady', {'pid': os.getpid()})
    pair = yield from wait_for(lambda: players() if len(players()) == 2 else None,
                               'Two remote GunFeel players did not connect', 110)
    for player in pair:
        player.set_editor_property('can_be_damaged', False)
    pair[1].set_actor_location(pair[0].get_actor_location() + u.Vector(0, 180, 0), False, True)
    write('PairReady', {'players': len(pair)})
    changes = yield from wait_for(lambda: read('OwnerApplied'), 'Owner did not exercise the tuning UI', 90)
    yield from wait_for(lambda: read('observer'), 'Observer did not complete validation', 35)
    check(read('observer')['passed'], 'Observer finished ownership checks')
    owner = next(player for player in pair if player_id(player) == changes['player_id'])
    other = next(player for player in pair if player != owner)
    check(weapon_state(owner.get_current_weapon()) == changes['state'], 'Owner results match the authoritative weapon')
    check(weapon_state(other.get_current_weapon())['items'] == 24, 'The other player kept their separate material balance')


def observer_flow():
    pawn = yield from wait_for(lambda: u.GameplayStatics.get_player_pawn(world, 0), 'Observer has no pawn', 80)
    yield from wait_for(lambda: read('PairReady'), 'Server pair did not become ready', 60)
    peer = yield from wait_for(lambda: next((p for p in players() if p != pawn), None), 'Remote weapon is not relevant', 35)
    peer_weapon = peer.get_current_weapon()
    check(weapon_state(peer_weapon)['traits'] == [], 'Other players do not receive the private trait pool')
    write('ObserverReady', {'ready': True})
    owner = yield from wait_for(lambda: read('OwnerApplied'), 'Owner did not finish the UI actions', 70)
    pc = u.GameplayStatics.get_player_controller(world, 0)
    pc.call_method('ServerApplyWeaponTuning', args=(peer_weapon, u.ShooterWeaponTuningAction.ROLL, -1, -1, -1, owner['state']['revision']))
    yield .65
    check(weapon_state(peer_weapon)['traits'] == [], 'The private roll stays hidden after the owner changes it')


def owner_flow():
    pc = yield from wait_for(lambda: u.GameplayStatics.get_player_controller(world, 0), 'Local controller missing', 75)
    pawn = yield from wait_for(lambda: u.GameplayStatics.get_player_pawn(world, 0), 'Local pawn missing', 30)
    weapon = yield from wait_for(pawn.get_current_weapon, 'Equipped weapon missing', 30)
    yield from wait_for(lambda: weapon_state(weapon)['revision'] > 0, 'Initial weapon state missing')
    if role == 'owner':
        check(not pawn.has_authority() and pawn.is_locally_controlled(), 'Rendered owner is a remote client')
        yield from wait_for(lambda: read('ObserverReady'), 'Observer did not see the owner', 45)
    else:
        check(pawn.has_authority() and pawn.is_locally_controlled(), 'Standalone owner is authoritative')
        pawn.set_editor_property('can_be_damaged', False)
    initial = weapon_state(weapon)
    check(initial['masks'] == [0, 0] and initial['items'] == 24 and all(0 <= n < 5 for n in initial['traits']),
          'A newly equipped weapon has two initial rolls and all 5 × 5 candidates')
    yield from press(pc, 'T')
    check(pc.is_weapon_tuning_panel_open() and pc.is_look_input_ignored() and pc.is_move_input_ignored(),
          'The T binding opens the panel and pauses look/movement input')
    hud = u.GameplayStatics.get_actor_of_class(world, u.ShooterFeedbackHUD)
    width, height = pc.get_viewport_size()
    check(hud and width >= 960 and height >= 540, 'The real rendered HUD has a usable viewport')
    scale = min(width / 920, height / 620, 1.25)
    origin = ((width - 852 * scale) / 2, (height - 568 * scale) / 2)

    def click(x, y):
        pc.set_mouse_location(round(origin[0] + scale * x), round(origin[1] + scale * y))
        hud.select_weapon_tuning_at_cursor()

    def shot(suffix):
        command(pc, 'shot filename=' + str(folder / (role + suffix + '.png')) + ' -nosuffix')

    def revision(number):
        current = weapon_state(weapon)
        return current if current['revision'] == number else None

    shot('_initial')
    yield .35
    removed = initial['traits'][0]
    click(105, 174 + removed * 46)
    yield .12
    click(110, 456)
    first = yield from wait_for(lambda: revision(2), 'Exclude and reroll click was not processed')
    check(first['masks'] == [1 << removed, 0] and first['traits'][0] != removed and first['items'] == 22,
          'The real candidate click and reroll change 5 × 5 to 4 × 5 and spend two items')
    yield .3
    click(746, 125)
    locked = yield from wait_for(lambda: revision(3), 'Lock click was not processed')
    check(locked['locked'] == 1 and locked['items'] == 22, 'The right-hand lock is selected without spending materials')
    yield .3
    click(530, 456)
    rolled = yield from wait_for(lambda: revision(4), 'Locked reroll click was not processed')
    check(rolled['traits'][1] == locked['traits'][1] and rolled['items'] == 19, 'Locked reroll retains the right trait and spends three items')
    yield .3
    replacement = rolled['traits'][0]
    click(98, 174 + removed * 46)
    yield .12
    click(98, 174 + replacement * 46)
    yield .12
    shot('_replacement')
    yield .25
    click(110, 456)
    last = yield from wait_for(lambda: revision(5), 'Replacement click was not processed')
    check(last['masks'] == [1 << replacement, 0] and last['items'] == 18 and last['traits'] == rolled['traits'],
          'Replacement restores the old candidate, excludes the new one, and spends one item without rolling')
    yield .35
    shot('_locked')
    if role == 'owner':
        write('OwnerApplied', {'player_id': player_id(pawn), 'state': last})
        yield from wait_for(lambda: read('server'), 'Dedicated authority comparison did not finish', 45)
        check(read('server')['passed'], 'The dedicated server confirmed the same roll and balance')
    yield from press(pc, 'T')
    check(not pc.is_weapon_tuning_panel_open() and not pc.is_move_input_ignored() and not pc.is_look_input_ignored(),
          'Closing via T restores look and movement')
    yield from press(pc, 'T')
    yield from press(pc, 'Down')
    yield from press(pc, 'Enter')
    check(not pc.is_weapon_tuning_panel_open(), 'Down and Enter reach and activate the close button')
    yield from press(pc, 'T')
    yield from press(pc, 'Gamepad_DPad_Down')
    yield from press(pc, 'Gamepad_FaceButton_Bottom')
    check(not pc.is_weapon_tuning_panel_open(), 'D-pad and gamepad confirm activate the focused control')
    u.SystemLibrary.set_timer(pawn, 'SelectSecondWeapon', .01, False)
    yield from wait_for(lambda: pawn.get_equipped_weapon_slot() == 1 and pawn.get_current_weapon() != weapon,
                        'Normal weapon switching failed after closing the panel')
    check(weapon_state(pawn.get_current_weapon())['items'] == 24 and weapon_state(weapon) == last,
          'Switching to a different weapon preserves the original roll and keeps its balance separate')
    report['initial'] = initial
    report['last'] = last
    report['viewport'] = [width, height]


def regional_flow():
    pc = yield from wait_for(lambda: u.GameplayStatics.get_player_controller(world, 0), 'Regional controller missing', 55)
    pawn = yield from wait_for(lambda: u.GameplayStatics.get_player_pawn(world, 0), 'Regional pawn missing', 30)
    weapon = yield from wait_for(pawn.get_current_weapon, 'Regional loadout missing', 30)
    pawn.set_editor_property('can_be_damaged', False)
    check(weapon_state(weapon)['revision'] == 0, 'An ordinary field weapon has no practice tuning state')
    yield from press(pc, 'T')
    check(not pc.is_weapon_tuning_panel_open() and not pc.is_move_input_ignored(), 'T leaves ordinary field input active')
    yield from press(pc, 'M')
    check(pc.is_world_map_open() and pc.is_move_input_ignored(), 'M still opens the regional map')
    yield from press(pc, 'P')
    check(pc.is_party_panel_open() and not pc.is_world_map_open(), 'P still switches from the map to the party panel')
    yield from press(pc, 'P')
    check(not pc.is_party_panel_open() and not pc.is_look_input_ignored() and not pc.is_move_input_ignored(),
          'Closing the party panel restores field input')


def tick(_):
    global world, flow, next_step
    if (folder / 'Stop').exists() and world:
        command(None, 'quit')
        return False
    if report['passed'] is not None or time.monotonic() < next_step:
        return True
    try:
        if flow is None:
            world = u.find_object(None, map_path)
            assert time.monotonic() < ready_deadline, 'GunFeel world did not start'
            if not world or not u.GameplayStatics.get_game_state(world):
                return True
            flow = {'server': server_flow, 'observer': observer_flow, 'regional': regional_flow}.get(role, owner_flow)()
        next_step = time.monotonic() + next(flow)
    except StopIteration:
        report['passed'] = True
        write(role, report)
    except Exception:
        report.update(passed=False, error=traceback.format_exc())
        write(role, report)
    return True


u._fg_weapon_tuning_probe = u.register_ticker_callback(tick, 0.0)
