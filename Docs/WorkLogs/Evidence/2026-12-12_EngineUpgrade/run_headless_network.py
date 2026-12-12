from pathlib import Path
import json
root=Path.cwd();path=root/'Docs/WorkLogs/Evidence/2026-12-12_EngineUpgrade/run_final_network.py'
code=path.read_text(encoding='utf-8')
changes={'Network02':'Network04','LateJoinFinal':'LateJoinHeadless','FinalNetworkPipeline.json':'HeadlessNetworkPipeline.json','FinalClusterStart':'HeadlessClusterStart','FinalClusterStop':'HeadlessClusterStop'}
for old,new in changes.items():
    assert old in code,old
    code=code.replace(old,new)
assert code.count(", '--render-clients'")==1
code=code.replace(", '--render-clients'",'')
capture="    run(['Scripts/capture_dedicated_server.py'], 'FinalCaptureRunner')"
assert code.count(capture)==1
code=code.replace(capture,"    report['render_mode']='Two nullrhi clients; rendering checked separately with one client'\n    report['visual_capture']='Deferred to single rendered client'")
(path.parent/'HeadlessNetworkSettings.json').write_text(json.dumps({'base_script':path.name,'substitutions':changes,'render_clients':False,'capture':'separate single rendered client','reason':'Stay above predefined 4GiB free-RAM bound; preserve all earlier runs'},indent=2),encoding='utf-8')
exec(compile(code,str(path),'exec'),{'__file__':str(path)})