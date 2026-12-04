"""Recompute observed loading alignment; does not run the editor or gameplay."""
import json
from pathlib import Path
import statistics as stats

folder = Path(__file__).resolve().parent
result = {'units': 'centimeters unless named otherwise',
          'limits': ['Before is one slow-motion visual run; after normal-speed runs are three repetitions.',
                     'Port position changed. Axis error alone did not detect the old occluding receiver.',
                     'Triangle-axis scans are geometric evidence, not collision/physics or complete skin-intersection tests.'],
          'versions': {}}


def summary(values):
    return {'n': len(values), 'mean': stats.mean(values), 'population_sd': stats.pstdev(values),
            'min': min(values), 'max': max(values)}


for label, name in [('before', 'LauncherLoadingBefore.json'), ('after_one', 'LauncherLoadingAfter.json'),
                    ('after_three', 'LauncherLoadingThree.json')]:
    data = json.loads((folder / name).read_text(encoding='utf-8'))
    final_tail = []
    all_frames = []
    for run in data['runs']:
        port = run.get('port', [5, 15, 6.5])
        visible = [s for s in run['samples'] if s['visible']]
        cycles = sorted({s.get('cycle_index', 0) for s in visible})
        for cycle in cycles:
            s = [s for s in visible if s.get('cycle_index', 0) == cycle][-1]
            # Original raw capture predates tail field. Bounds.min.z = -4.5,
            # so the original tail is derived from origin and measured Z axis.
            tail_x = s.get('round_tail', [s['round_origin'][0]-4.5*s['round_axis'][0]])[0]
            final_tail.append(tail_x-port[0])
        all_frames += [b['t']-a['t'] for a, b in zip(run['samples'], run['samples'][1:])]
    result['versions'][label] = {
        'runs': len(data['runs']), 'checks': len(data['checks']),
        'passed_checks': sum(x['passed'] for x in data['checks']),
        'max_axis_y_error': max(r['metrics']['max_axis_y_error_cm'] for r in data['runs']),
        'max_axis_z_error': max(r['metrics']['max_axis_z_error_cm'] for r in data['runs']),
        'final_visible_tail_outside_port': summary(final_tail),
        'max_game_time_frame_gap_s': max(all_frames),
        'max_palm_grip_error': max((r['max_palm_grip_error_cm'] for r in data['runs'] if r.get('max_palm_grip_error_cm') is not None), default=None)}

result['geometry'] = json.loads((folder / 'LauncherPortSetup.json').read_text(encoding='utf-8'))['geometry']
(folder / 'LauncherLoadingMetrics.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8', newline='\n')
for label, data in result['versions'].items():
    print(label, 'runs=', data['runs'], 'tail_outside=', data['final_visible_tail_outside_port']['mean'],
          'max_grip_error=', data['max_palm_grip_error'])
