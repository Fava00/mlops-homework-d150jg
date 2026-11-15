import json
from pathlib import Path
import subprocess
import sys

import yaml


def execute(args):
    result = subprocess.run(args, text=True, encoding='utf-8', errors='replace', capture_output=True)
    print(result.stdout, end='', flush=True)
    print(result.stderr, end='', file=sys.stderr, flush=True)
    return result.returncode


def run():
    params_path = Path('params.yaml')
    original = params_path.read_bytes()
    params = yaml.safe_load(original)
    if params['train']['max_depth'] == 1:
        raise ValueError('The demonstration requires a model deeper than 1')
    initial = json.loads(Path('reports/gate.json').read_text(encoding='utf-8'))
    if initial['verdict'] != 'GO':
        raise ValueError('Run the pipeline to obtain a GO verdict before this demonstration')
    try:
        params['train']['max_depth'] = 1
        params_path.write_text(yaml.safe_dump(params, sort_keys=False), encoding='utf-8', newline='\n')
        print('Testing max_depth=1', flush=True)
        status = execute(['uv', 'run', 'dvc', 'repro'])
        verdict = json.loads(Path('reports/gate.json').read_text(encoding='utf-8'))
        if status == 0 or verdict['verdict'] != 'NO-GO':
            raise RuntimeError('Expected DVC to stop at a NO-GO gate')
        metrics = json.loads(Path('metrics/metrics.json').read_text(encoding='utf-8'))
        baseline = json.loads(Path('metrics/baseline.json').read_text(encoding='utf-8'))
        print(f"Bad model RMSE: {metrics['rmse']:.5f}; champion RMSE: {baseline['metrics']['rmse']:.5f}", flush=True)
        if metrics['rmse'] <= baseline['metrics']['rmse']:
            raise RuntimeError('The demonstration model was not worse than the champion')
        run_id = json.loads(Path('models/run.json').read_text(encoding='utf-8'))['run_id']
        print(f'Bad model run: {run_id}; model artifact exists: {Path("models/model.joblib").is_file()}', flush=True)
        if not Path('models/model.joblib').is_file():
            raise RuntimeError('Failed model artifact is missing')
        registration = execute(['uv', 'run', 'python', '-m', 'mlops_project.registry', 'register', run_id])
        if registration == 0:
            raise RuntimeError('Registration unexpectedly succeeded')
        print('Expected registration refusal observed.', flush=True)
    finally:
        params_path.write_bytes(original)
        print('Restored params.yaml; reproducing the selected model.', flush=True)
        if execute(['uv', 'run', 'dvc', 'repro']) != 0:
            raise RuntimeError('Failed to restore the selected pipeline; run uv run dvc repro')
    print('Restored pipeline to GO.', flush=True)


if __name__ == '__main__':
    run()
