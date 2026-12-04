"""Recompute only from preserved runtime samples; no new game execution."""
import json
from pathlib import Path
folder=Path(__file__).resolve().parent.parent/'Saved/Codex/RegionSession'
def read(name):return json.loads((folder/(name+'.json')).read_text(encoding='utf-8'))
before=read('RemoteHealthUI_Before');after=read('RemoteHealthUI');low_before=read('LowHealthBefore');low_after=read('LowHealthAfter')
def comparison(a,b):return {'before':a,'after':b,'change':b-a,'improvement_percent':(a-b)/a*100 if a else None,'independent_samples_each':1}
result={'method':'Offline recomputation of actual saved samples, not new play',
 'health_gauge_absolute_error_fraction':comparison(abs(before['widget_percent']-before['expected_percent']),abs(after['widget_percent']-after['expected_percent'])),
 'low_health_transfer_absolute_error_hp':comparison(abs(low_before['arrival_health']-low_before['expected_health']),abs(low_after['arrival_health']-low_after['expected_health'])),
 'low_health_before':{'source':low_before['expected_health'],'arrival':low_before['arrival_health']},
 'low_health_after':{'source':low_after['expected_health'],'arrival':low_after['arrival_health']},
 'limits':['N=1 each: no spread/population or subjective quality inference','Health gauge after sample follows respawn; before sample was fresh spawn','Both low-HP cases use standalone OpenLevel; service configured before and explicitly disabled after']}
(folder/'Metrics.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))
