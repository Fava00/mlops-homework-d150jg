import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import pandas as pd


def run():
    project = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix='hw2-data-gate-', ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        for name in ('dvc.yaml', 'params.yaml', 'pyproject.toml', 'uv.lock'):
            shutil.copy2(project / name, root / name)
        shutil.copytree(project / 'src', root / 'src', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (root / 'data').mkdir()
        shutil.copy2(project / 'data/hour.csv', root / 'data/hour.csv')
        env = os.environ.copy()
        env['PYTHONPATH'] = str(root / 'src')
        env['UV_PROJECT_ENVIRONMENT'] = str(project / '.venv')
        env['UV_NO_SYNC'] = '1'
        env['DVC_NO_ANALYTICS'] = '1'
        env['DVC_CHECK_UPDATE'] = 'false'
        subprocess.run([sys.executable, '-m', 'dvc', 'init', '--no-scm'], cwd=root, env=env, check=True, capture_output=True, text=True)
        data = pd.read_csv(root / 'data/hour.csv')
        data.loc[0, 'hr'] = 24
        data.to_csv(root / 'data/hour.csv', index=False, lineterminator='\n')
        result = subprocess.run(['uv', 'run', 'dvc', 'repro'], cwd=root, env=env, capture_output=True, text=True)
        print(result.stdout, end='')
        print(result.stderr, end='', file=sys.stderr)
        report = root / 'reports/validation.json'
        if result.returncode == 0 or not report.exists() or '"status": "fail"' not in report.read_text(encoding='utf-8'):
            raise RuntimeError('The isolated data gate did not reject the fault')
        if (root / 'data/processed/train.csv').exists():
            raise RuntimeError('Prepare ran despite invalid data')
        print(f'Expected DVC failure observed (exit {result.returncode}); prepare did not run.')
        time.sleep(2)
    if Path(directory).exists():
        print(f'Temporary project remains at {directory}; Windows is holding a file handle.')
    else:
        print('Temporary project removed.')
    print('Original data and DVC pointer were not changed.')


if __name__ == '__main__':
    run()
