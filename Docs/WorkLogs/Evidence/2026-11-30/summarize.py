"""Offline summaries of saved PIE runs; does not launch or control Unreal."""
import json
import math
import statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf-8-sig'))


def distribution(values):
    return {'mean':statistics.mean(values),'population_stddev':statistics.pstdev(values),'max':max(values),'count':len(values)}


def sprint(name):
    full=read(name)['samples'];s=[x for x in full if x['t']>=.7]
    result={'independent_runs':1,'samples':len(full),'settled_samples':len(s),'end_seconds':full[-1]['t'],
            'speed_cm_s':distribution([x['speed_cm_s'] for x in s]),
            'frame_interval_seconds':distribution([b['t']-a['t'] for a,b in zip(s,s[1:])]),
            'camera_height_span_cm':max(x['camera_height'] for x in s)-min(x['camera_height'] for x in s),'hands':{}}
    for hand in ['hand_l','hand_r']:
        ps=[x['bones'][hand]['p'] for x in s]
        result['hands'][hand]={'lateral_span_cm':max(p[1] for p in ps)-min(p[1] for p in ps),
            'vertical_span_cm':max(p[2] for p in ps)-min(p[2] for p in ps),
            'frame_distance_cm':distribution([math.dist(a,b) for a,b in zip(ps,ps[1:])]),
            'grip_drift_cm':max(math.dist(x['grips'][hand],s[0]['grips'][hand]) for x in s)}
    if 'camera_offset_z' in s[0]:result['camera_relative_z_span_cm']=max(x['camera_offset_z'] for x in s)-min(x['camera_offset_z'] for x in s)
    if 'muzzle_pitch_degrees' in s[0]:result['muzzle_pitch_degrees']={'min':min(x['muzzle_pitch_degrees'] for x in s),'max':max(x['muzzle_pitch_degrees'] for x in s)}
    return result


def health(name):
    data=read(name);s=data['samples']
    intervals=[b['t']-a['t'] for a,b in zip(s,s[1:]) if b['t']>a['t'] and a['stage']==b['stage']]
    return {'passed':data.get('passed'),'checks':len(data['checks']),'samples':len(s),
            'error':data.get('error'),'cleanup_error':data.get('cleanup_error'),
            'frame_interval_seconds':distribution(intervals) if intervals else None,
            'max_adjacent_tint_change':data.get('max_adjacent_tint_change')}


result={'method':'Historical/saved-run offline analysis; no new runtime tests; frame distribution is not run-to-run variation',
        'sprint':{n:sprint(n) for n in ['SprintCadenceBefore.json','SprintCadenceAfter.json','SprintCadenceFinal.json','PistolSprintFinal.json'] if (ROOT/n).exists()},
        'health':{n:health(n) for n in ['OverheadHealthVerification.json','OverheadHealthVerification_NormalFPS.json']}}
for name in ['RifleReloadSequence.json','PistolSprintTransition.json','AimReloadVerification.json']:
    if (ROOT/name).exists():
        d=read(name);result.setdefault('integration',{})[name]={'passed':d.get('passed'),'checks':len(d.get('checks',[])),'metrics':d.get('metrics'),'error':d.get('error'),'charging_gun_drift_cm':d.get('charging_gun_drift_cm'),'charging_gun_turn_degrees':d.get('charging_gun_turn_degrees')}
(ROOT/'metrics.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(result,indent=2))
