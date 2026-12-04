"""Recompute sprint/jump comparisons from the archived raw PIE captures."""
import hashlib
import json
from pathlib import Path
import statistics as stats

folder = Path(__file__).resolve().parent


def distribution(values):
    return {'mean': stats.mean(values), 'population_sd': stats.pstdev(values),
            'min': min(values), 'max': max(values), 'n': len(values)}


result = {'scope': '3 weapons x 3 independent jumps per version; no screenshots in comparison runs',
          'units': {'speed': 'cm/s', 'displacement': 'cm', 'frame_gap': 's'}, 'versions': {}}
for label, name in [('before', 'SprintJumpBefore.json'), ('after', 'SprintJumpAfter.json')]:
    path = folder / name
    data = json.loads(path.read_text(encoding='utf-8'))
    cases = [c for c in data['cases'] if c['mode'] == 'sprint']
    result['versions'][label] = {
        'raw_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'passed_checks': sum(x['passed'] for x in data['checks']),
        'total_checks': len(data['checks']),
        'sprint_cancelled_jumps': sum(not all(s['sprinting'] for s in c['samples'] if s['falling']) for c in cases),
        'air_frames': sum(c['metrics']['air_samples'] for c in cases),
        'active_sprint_air_frames': sum(c['metrics']['air_sprint_frames'] for c in cases),
        'minimum_air_speed': distribution([c['metrics']['air_speed_min'] for c in cases]),
        'air_gun_y_range': distribution([c['metrics']['air_gun_y_range_cm'] for c in cases]),
        'air_gun_z_range': distribution([c['metrics']['air_gun_z_range_cm'] for c in cases]),
        'max_frame_gap': max(c['metrics']['max_frame_gap_s'] for c in data['cases']),
        'weapons': {str(slot): {
            key: distribution([c['metrics'][key] for c in cases if c['slot'] == slot])
            for key in ['air_gun_y_range_cm', 'air_gun_z_range_cm', 'air_left_hand_y_range_cm',
                        'air_muzzle_pitch_min', 'air_muzzle_pitch_max']
        } for slot in range(3)}}

before, after = (result['versions'][label] for label in ['before', 'after'])
result['comparisons'] = {}
for key, direction in [('sprint_cancelled_jumps', 'lower'), ('minimum_air_speed', 'higher'), ('air_gun_y_range', 'lower')]:
    a = before[key]['mean'] if isinstance(before[key], dict) else before[key]
    b = after[key]['mean'] if isinstance(after[key], dict) else after[key]
    result['comparisons'][key] = {'before': a, 'after': b, 'delta': b - a,
                                 'improvement_percent': (a - b if direction == 'lower' else b - a) / a * 100 if a else None,
                                 'direction': direction}

(folder / 'SprintJumpMetrics.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps(result['comparisons'], indent=2))
