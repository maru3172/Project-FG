"""Compare the same three repeated short-stow scenarios before and after."""
import hashlib
import json
from pathlib import Path
import statistics as stats

folder=Path(__file__).resolve().parent
result={'scope':'Three scenario repetitions per version in one PIE session each; stow temporarily 0.1 s.',
        'limits':'Angles are relative to each run setup reference, not an absolute target axis. No user-feel or FPS claim.',
        'versions':{},'comparisons':{}}
keys=['idle_angle_error','idle_position_error','fire_angle_max_after_160ms']
for label,name in [('before','RifleReadyStressBefore.json'),('after','RifleReadyStressAfter.json')]:
    path=folder/name;data=json.loads(path.read_text(encoding='utf-8'))
    result['versions'][label]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'metrics':{}}
    for key in keys:
        values=[x[key] for x in data['metrics']]
        result['versions'][label]['metrics'][key]={'n':len(values),'mean':stats.mean(values),'population_sd':stats.pstdev(values),'min':min(values),'max':max(values)}
for key in keys:
    a=result['versions']['before']['metrics'][key]['mean'];b=result['versions']['after']['metrics'][key]['mean']
    result['comparisons'][key]={'before_mean':a,'after_mean':b,'delta':b-a,'improvement_percent':(a-b)/a*100 if a else None}
(folder/'RifleReadyMetrics.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(result['comparisons'],indent=2))
