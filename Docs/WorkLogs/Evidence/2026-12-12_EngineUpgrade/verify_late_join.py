"""Fresh late-arrival/invalid-travel checks using existing dedicated probes only."""
import json
import math
from pathlib import Path
import sys
import time
import traceback

project = Path(__file__).resolve().parents[4]
helper = project / 'Scripts/verify_dedicated_server.py'
code = helper.read_text(encoding='utf-8-sig')
anchor = 'save()\ntry:'
assert code.count(anchor) == 1
sys.argv = [str(helper), 'LateJoin.json']
__file__ = str(helper)
exec(compile(code.split(anchor, 1)[0], str(helper), 'exec'), globals())
report['fixture'] = ('Same three dedicated servers/two remote clients; rendering mode recorded by the runner; '
                     'actual regional ClientTravel late arrival, initial presentation '
                     'and later shot delta; existing development file probes only')
save()
try:
    first_session = owner()['session_id']
    second_session = owner('client2')['session_id']
    cmd('client1', 'travel', zone=6)
    wait(lambda: status('client1').get('region') == 1 and owner() and owner()['inventory'] == 3, 50)
    wait(lambda: len(status('region2').get('pawns', [])) == 1)
    check(owner()['session_id'] == first_session, 'First client enters the existing snow server with its session identity')
    cmd('region2', 'prepare')
    press('SelectSecondWeapon')
    wait(lambda: owner()['motion']['WeaponProfile'] == 1 and not owner()['motion']['bSwitching'])
    if owner()['clip'] == 0:
        press('DoReload')
        wait(lambda: owner()['clip'] > 0)
    press('DoStartAiming')
    wait(lambda: owner()['motion']['bAiming'])
    existing_id = owner()['player_id']
    report['before_late_arrival'] = owner()
    save()
    cmd('client2', 'travel', zone=6)
    wait(lambda: status('client2').get('region') == 1 and owner('client2') and owner('client2')['inventory'] == 3, 50)
    wait(lambda: len(status('region2').get('pawns', [])) == 2)
    check(owner('client2')['session_id'] == second_session, 'Later client joins that live server with a separate preserved identity')
    wait(lambda: (p := peer('client2', existing_id)) and p['motion']['bInitialized'] and p['motion']['bAiming'] and p['motion']['WeaponProfile'] == 1 and p['presentation_visible'])
    report['late_observer'] = peer('client2', existing_id)
    check(True, 'Late observer receives the existing pistol ADS state and visible presentation at initial replication')
    check(status('region2')['dedicated'] and status('region2')['local_controllers'] == 0, 'Late arrival still uses a dedicated authority without a listen player')
    press('DoStopAiming')
    wait(lambda: not peer('client2', existing_id)['motion']['bAiming'])
    check(True, 'Later updates clear ADS on the late observer')
    shot = owner()['motion']['LastShotTime']
    press('DoStartFiring')
    time.sleep(.2)
    press('DoStopFiring')
    wait(lambda: peer('client2', existing_id)['motion']['LastShotTime'] > shot and peer('region2', existing_id)['motion']['LastShotTime'] > shot)
    check(True, 'A subsequent accepted shot reaches the authority and late observer')
    cmd('client1', 'travel', zone=0)
    cmd('client2', 'travel', zone=0)
    wait(lambda: all(status(r).get('region') == 0 and owner(r) and owner(r)['inventory'] == 3 for r in ['client1', 'client2']), 50)
    check(owner()['session_id'] == first_session and owner('client2')['session_id'] == second_session, 'Both independent travel requests return without swapping identities')
    cmd('region1', 'prepare')
    time.sleep(.3)
    before = owner()
    cmd('client1', 'travel', zone=999)
    time.sleep(1)
    after = owner()
    check(status('client1')['region'] == 0 and before['zone'] == after['zone'] and math.dist(before['location'], after['location']) < 10 and before['session_id'] == after['session_id'], 'An invalid map-travel request leaves connection, zone, position and identity intact')
    report['passed'] = True
except Exception:
    report.update(passed=False, error=traceback.format_exc())
finally:
    try:
        if owner():
            cmd('client1', 'move', value=[0, 0])
            press('DoStopFiring')
            press('DoStopAiming')
            press('DoStopSprinting')
            cmd('client1', 'travel', zone=0)
    except Exception:
        report.update(passed=False, cleanup_error=traceback.format_exc())
    save()
    print(json.dumps({'passed': report['passed'], 'checks': len(report['checks']), 'error': report.get('error'), 'cleanup_error': report.get('cleanup_error')}))
