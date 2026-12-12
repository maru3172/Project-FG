from pathlib import Path
import json
root=Path.cwd();path=root/'Docs/WorkLogs/Evidence/2026-12-12_EngineUpgrade/run_final_network.py'
changes={'Network02':'Network03','LateJoinFinal':'LateJoinVerified','FinalNetworkPipeline.json':'FinalNetworkRetryPipeline.json','FinalClusterStart':'FinalRetryClusterStart','FinalClusterStop':'FinalRetryClusterStop','FinalCaptureRunner':'FinalRetryCaptureRunner'}
code=path.read_text(encoding='utf-8')
for old,new in changes.items():
    assert old in code,old
    code=code.replace(old,new)
(path.parent/'FinalRetrySettings.json').write_text(json.dumps({'base_script':path.name,'substitutions':changes,'reason':'Preserve failed snapshot attempt; rerun same acceptance criteria with missing-snapshot polling'},indent=2),encoding='utf-8')
exec(compile(code,str(path),'exec'),{'__file__':str(path)})