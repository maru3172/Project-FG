"""Reuse actual combat regression; optionally apply engine packet emulation.

This tests local NetDrivers, not external WAN or measured Internet RTT.
"""
from pathlib import Path
lag=bool(globals().get('emulate',False));name='CombatLagLoss' if lag else 'CombatNormal'
root=Path(__file__).resolve().parent.parent if '__file__' in globals() else Path('C:/ProjectFG/ProjectFG')
code=(root/'Scripts/verify_network_combat.py').read_text(encoding='utf-8-sig')
code=code.replace("'Codex/NetworkFoundation'","'Codex/RegionSession'").replace("'Combat.json'",repr(name+'.json'))
marker="            stage='initial';deadline=time.monotonic()+1;return"
assert marker in code
setup="            report['conditions']={'loopback_only':True,'configured_send_lag_ms':"+str(80 if lag else 0)+",'configured_loss_percent':"+str(1 if lag else 0)+",'rtt_measured':False}\n"
if lag:
    setup+="            for emu_world in worlds:\n                u.SystemLibrary.execute_console_command(emu_world,'log LogNet Log')\n                u.SystemLibrary.execute_console_command(emu_world,'NetEmulation.PktLag 80')\n                u.SystemLibrary.execute_console_command(emu_world,'NetEmulation.PktLoss 1')\n"
code=code.replace(marker,setup+marker)
if lag:
    marker="        if time.monotonic()<deadline:return\n        target=targets[server]"
    assert marker in code
    gate="""        if time.monotonic()<deadline:return
        if stage in ['pistol_equip','queue']:
            wanted=1 if stage=='pistol_equip' else 0
            settled=actor.get_equipped_weapon_slot()==wanted and authoritative.get_equipped_weapon_slot()==wanted and not actor.is_switching_weapons() and not authoritative.is_switching_weapons()
            waiting=report.setdefault('transition_wait_seconds',{})
            if not settled:
                started_wait=report.setdefault('transition_wait_start',{}).setdefault(stage,time.monotonic())
                waiting[stage]=time.monotonic()-started_wait
                assert waiting[stage]<5,'Remote switch did not converge within the additional five-second network bound'
                return
        target=targets[server]"""
    code=code.replace(marker,gate)
marker='    try:\n        for p,pc in controls:'
assert marker in code
cleanup="    try:\n        for emu_world in u.EditorLevelLibrary.get_pie_worlds(True):\n            u.SystemLibrary.execute_console_command(emu_world,'NetEmulation.Off')\n            u.SystemLibrary.execute_console_command(emu_world,'log LogNet Warning')\n        report['emulation_reset_commands_issued']=True\n        for p,pc in controls:"
code=code.replace(marker,cleanup)
exec(code,{})
