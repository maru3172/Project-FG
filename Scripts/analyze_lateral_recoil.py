"""Offline analysis of retained runtime samples; does not rerun PIE."""
import json
from pathlib import Path
folder=Path(__file__).resolve().parent.parent/'Saved/Codex/NetworkFoundation'
report={'passed':True,'kind':'Offline recomputation from saved actual-shot samples, not a new runtime test','cases':[]}
for name in ['LateralRecoilBefore','LateralRecoilAfter','LateralRecoilADS']:
    data=json.loads((folder/(name+'.json')).read_text(encoding='utf-8'))
    assert data['passed']
    for case in data['cases']:
        samples=[case['rest']]+case['samples']
        steps=[(b['control_yaw']-a['control_yaw']+180)%360-180 for a,b in zip(samples,samples[1:])]
        positive=sum(v>1e-5 for v in steps);negative=sum(v< -1e-5 for v in steps)
        report['cases'].append({'source':name,'slot':case['slot'],'rounds':case['rounds_fired'],
            'left_steps':negative,'right_steps':positive,'max_absolute_step_degrees':max(map(abs,steps)),
            'stationary_yaw_drift_degrees':case['metrics']['settled_yaw_drift_degrees']})
        assert positive and negative and case['metrics']['settled_yaw_drift_degrees']==0
(folder/'LateralRecoilAnalysis.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report))
