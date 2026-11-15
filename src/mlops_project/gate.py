import hashlib
import json
import math
from pathlib import Path

import yaml


INPUTS = ('params.yaml', 'metrics/metrics.json', 'metrics/slices.json',
          'metrics/baseline.json', 'models/model.joblib', 'models/run.json')


def file_hashes():
    return {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() if Path(name).is_file() else None for name in INPUTS}


def evaluate_gate(metrics, slices, baseline, criteria, definitions=None):
    checks = []

    def add(name, status, detail):
        checks.append({'name': name, 'status': status, 'detail': detail})

    scores = {'r2': metrics.get('r2'), 'neg_mae': -metrics['mae'] if isinstance(metrics.get('mae'), (int, float)) else None}
    for name, minimum in criteria['minimum_scores'].items():
        value = scores.get(name)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            add(f'minimum_{name}', 'skipped', 'score missing or invalid')
        else:
            add(f'minimum_{name}', 'pass' if value >= minimum else 'fail', {'value': value, 'minimum': minimum})

    primary = criteria['regression']['primary_metric']
    current = metrics.get(primary)
    previous = (baseline or {}).get('metrics', {}).get(primary)
    if not isinstance(previous, (int, float)) or not math.isfinite(previous) or previous <= 0 or not isinstance(current, (int, float)) or not math.isfinite(current):
        add('baseline_regression', 'skipped', 'baseline or current primary metric missing or invalid')
    else:
        ceiling = previous * (1 + criteria['regression']['max_increase_fraction'])
        add('baseline_regression', 'pass' if current <= ceiling else 'fail', {'metric': primary, 'value': current, 'maximum': ceiling})

    rules = criteria['slices']
    if not slices:
        add('slice_report', 'skipped', 'no slice rows')
    if definitions is not None:
        expected = {(axis, group) for axis, definition in definitions.items() for group in definition['groups']}
        actual = [(row.get('axis'), row.get('group')) for row in slices]
        for axis, group in sorted(expected - set(actual)):
            add(f'slice_{axis}_{group}', 'skipped', 'slice missing from report')
        if len(actual) != len(set(actual)) or set(actual) - expected:
            add('slice_report_consistency', 'fail', 'duplicate or unexpected slice rows')
    for row in slices:
        name = f"slice_{row['axis']}_{row['group']}"
        if row.get('n', 0) < rules['min_support']:
            add(name, 'skipped', f"support {row.get('n', 0)} is below {rules['min_support']}")
        elif not isinstance(row.get('rmse'), (int, float)) or not math.isfinite(row['rmse']):
            add(name, 'skipped', 'slice RMSE missing or invalid')
        else:
            add(name, 'pass' if row['rmse'] <= rules['max_rmse'] else 'fail', {'n': row['n'], 'rmse': row['rmse'], 'maximum': rules['max_rmse']})
    skipped = sum(c['status'] == 'skipped' for c in checks)
    failed = sum(c['status'] == 'fail' for c in checks)
    return {'criteria_version': str(criteria['criteria_version']), 'verdict': 'GO' if not failed and not skipped else 'NO-GO', 'skipped_count': skipped, 'failed_count': failed, 'checks': checks}


def run_gate():
    metrics = json.loads(Path('metrics/metrics.json').read_text(encoding='utf-8'))
    slices = json.loads(Path('metrics/slices.json').read_text(encoding='utf-8'))['slices']
    path = Path('metrics/baseline.json')
    baseline = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    params = yaml.safe_load(Path('params.yaml').read_text(encoding='utf-8'))
    criteria = params['acceptance']
    verdict = evaluate_gate(metrics, slices, baseline, criteria, params['slices'])
    verdict['input_hashes'] = file_hashes()
    verdict['run_id'] = json.loads(Path('models/run.json').read_text(encoding='utf-8'))['run_id']
    Path('reports').mkdir(exist_ok=True)
    Path('reports/gate.json').write_text(json.dumps(verdict, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n')
    print(f"{verdict['verdict']}: {verdict['failed_count']} failed, {verdict['skipped_count']} skipped")
    if verdict['verdict'] != 'GO':
        raise SystemExit(1)


def require_go(run_id):
    path = Path('reports/gate.json')
    try:
        verdict = json.loads(path.read_text(encoding='utf-8'))
        if verdict['verdict'] != 'GO' or verdict['skipped_count'] or verdict['failed_count'] or verdict['input_hashes'] != file_hashes() or verdict['run_id'] != run_id:
            raise ValueError('The current run has no matching GO verdict')
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise ValueError('Registration refused: a current GO verdict for this run is required') from exc
