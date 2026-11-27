"""Recompute historical motion summaries; does not launch Unreal or change assets.

Python 3 stdlib only. Run from any cwd: python <this file>.
One capture is one run; frames are correlated samples, not independent repeats.
"""
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(name):
    return json.loads((ROOT / (name + '.json')).read_text(encoding='utf-8-sig'))


def distribution(values):
    return {'count': len(values), 'mean': statistics.mean(values),
            'population_stddev': statistics.pstdev(values),
            'median': statistics.median(values), 'max': max(values)}


def sprint(name):
    full = load(name)['samples']
    samples = [s for s in full if s['t'] >= 0.5]
    out = {'runs': 1, 'full_samples': len(full), 'settled_samples': len(samples),
           'capture_end_seconds': full[-1]['t'], 'settle_seconds': 0.5,
           'frame_interval_seconds': distribution([b['t']-a['t'] for a,b in zip(samples,samples[1:])]),
           'bones': {}}
    for name in ['hand_l','hand_r','lowerarm_l','lowerarm_r']:
        points = [s['bones'][name]['p'] for s in samples]
        turns = []
        for a,b in zip(samples,samples[1:]):
            qa,qb = a['bones'][name]['q'],b['bones'][name]['q']
            dot = abs(sum(x*y for x,y in zip(qa,qb)))
            dot /= math.sqrt(sum(x*x for x in qa)*sum(x*x for x in qb))
            turns.append(math.degrees(2*math.acos(min(1.0,dot))))
        out['bones'][name] = {
            'frame_distance_cm': distribution([math.dist(a,b) for a,b in zip(points,points[1:])]),
            'frame_turn_degrees': distribution(turns),
            'lateral_span_cm': max(p[1] for p in points)-min(p[1] for p in points)}
        if 'grips' in samples[0] and name in samples[0]['grips']:
            out['bones'][name]['grip_drift_cm'] = max(math.dist(s['grips'][name],samples[0]['grips'][name]) for s in samples)
    if 'camera_height' in samples[0]:
        out['camera_height_span_cm'] = max(s['camera_height'] for s in samples)-min(s['camera_height'] for s in samples)
    return out


def shot(name):
    samples = load(name)['samples']
    out = {'runs': 1, 'samples':len(samples),'capture_end_seconds':samples[-1]['t'],'poses':{}}
    for name in ['gun','hand_l','hand_r']:
        all_x = [s['poses'][name]['p'][0] for s in samples]
        late_x = [s['poses'][name]['p'][0] for s in samples if s['t'] >= 1]
        out['poses'][name] = {'forward_overshoot_cm':max(0,max(all_x)-all_x[-1]),
                             'depth_range_after_one_second_cm':max(late_x)-min(late_x)}
    return out


result = {
    'method': {'kind':'offline historical data recalculation','new_unreal_tests':False,
               'units':'camera-space cm and degrees', 'independent_runs_per_capture':1,
               'warning':'Historical source revisions and identical render/frame conditions are not recoverable; frame distributions are not repeat-run statistics.'},
    'sprint':{n:sprint(n) for n in ['ArmsSprintBefore','ArmsSprintAfter','ArmsSprintFinal','RunWeightFinal']},
    'shot':{n:shot(n) for n in ['ShotSettleBefore','ShotSettleRifleAfter','ShotSettlePistolAfter']},
    'verification':{}
}
for name in ['GunFeelVerification','AimReloadVerification','WorldVerification','RegionalTravelVerification','WorldPatrolVerification']:
    data = load(name)
    result['verification'][name] = {'passed':data.get('passed'), 'checks':len(data.get('checks',[])),
                                     'error_present':bool(data.get('error') or data.get('cleanup_error'))}
output=ROOT/'metrics.json'
output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(output.name+': historical summaries recalculated (no game tests run)')
