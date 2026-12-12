"""Preserve the server's one-second map-travel rate limit during setup."""
from pathlib import Path

original = Path(__file__).with_name('verify_late_join.py')
code = original.read_text(encoding='utf-8')
assert code.count("'LateJoin.json'") == 1
code = code.replace("'LateJoin.json'", "'LateJoinRetry.json'")
reset_anchor = "    first_session = owner()['session_id']"
assert code.count(reset_anchor) == 1
code = code.replace(reset_anchor, """    cmd('client1', 'travel', zone=0)
    cmd('client2', 'travel', zone=0)
    wait(lambda: all(status(r).get('region') == 0 and owner(r) and owner(r)['inventory'] == 3 and owner(r)['zone'] == 0 for r in ['client1', 'client2']), 50)
    time.sleep(1.1)
""" + reset_anchor)
observe_anchor = "    wait(lambda: (p := peer('client2', existing_id))"
assert code.count(observe_anchor) == 1
code = code.replace(observe_anchor, """    cmd('region2', 'prepare')
    wait(lambda: len(status('region2').get('pawns', [])) == 2 and math.dist(*[p['location'] for p in status('region2')['pawns']]) < 1000)
    report['co_located_authority_pawns'] = status('region2')['pawns']
    check(True, 'Both players are within 10m before testing initial actor relevance')
""" + observe_anchor)
invalid_anchor = "    cmd('client1', 'travel', zone=999)"
assert code.count(invalid_anchor) == 1
code = code.replace(invalid_anchor, '    time.sleep(1.1)\n' + invalid_anchor)
exec(compile(code, str(original), 'exec'), {'__file__': str(original)})
