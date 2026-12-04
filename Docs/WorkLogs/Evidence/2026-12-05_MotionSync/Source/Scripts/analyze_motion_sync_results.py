"""Recompute the before/after setting mismatch; no new gameplay measurements."""
import json
from pathlib import Path

folder=Path(__file__).resolve().parent.parent/'Saved/Codex/MotionSync'
before=json.loads((folder/'Before_Field.json').read_text(encoding='utf-8'))
after=json.loads((folder/'After_Field_Attempt3.json').read_text(encoding='utf-8'))
def sample(report,label):return next(s for s in report['samples'] if s['label']==label)['views']
metrics=[]
for label in ['running','sprint_jump','ads']:
    a=sample(before,label);b=sample(after,label)
    values=lambda rows:{v['role']:v['max_walk_speed'] for v in rows}
    av,bv=values(a),values(b)
    old,new=max(av.values())-min(av.values()),max(bv.values())-min(bv.values())
    metrics.append({'label':label,'metric':'Across-role MaxWalkSpeed setting spread','unit':'cm/s','better':'lower',
                    'before_by_role':av,'after_by_role':bv,'before':old,'after':new,'difference':new-old,
                    'relative_improvement_percent':(old-new)/old*100 if old else None,'samples_before':1,'samples_after':1})
report={'passed':all(m['after']==0 for m in metrics),'metrics':metrics,
        'before':'Before_Field.json, content Editor07 checkpoint',
        'after':'After_Field_Attempt3.json, motion Editor05; movement code unchanged in final Editor06',
        'conditions':'Same machine, UE5.8.2, real Region01 listen server+two owning clients, native timer inputs; local NoSound one-process PIE',
        'limits':['Single snapshot per action, no sample variance or mean to estimate',
                  'Setting spread is not measured network correction frequency, RTT or perceived smoothness',
                  'Final Editor06 additionally checked in Runtime_Attempt1/dedicated/lag-loss reports',
                  'Pose CPU/GPU, bandwidth overhead and human naturalness: quantitative validation incomplete']}
(folder/'Comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
assert report['passed'];print(json.dumps({'passed':report['passed'],'metrics':metrics}))
