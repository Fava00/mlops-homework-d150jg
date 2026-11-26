import hashlib
import os
from pathlib import Path
import subprocess

import yaml


PARAMS_FILE = Path('params.yaml')


def read_parameters():
    env = os.environ.copy()
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(PARAMS_FILE)],
                   check=True, stdout=subprocess.DEVNULL, env=env)
    status = subprocess.check_output([
        'git', 'status', '--porcelain', '--untracked-files=all', '--', str(PARAMS_FILE)
    ], text=True, env=env)
    content = PARAMS_FILE.read_bytes()
    params = yaml.safe_load(content)
    return params, {
        'configuration': 'uncommitted' if status else 'committed',
        'sha256': hashlib.sha256(content).hexdigest(),
        'train': params['train'],
        'test_start': params['prepare']['test_start'],
    }


def verify_expected_parameters(record):
    expected = os.getenv('MLOPS_EXPECTED_PARAMS_SHA256')
    if expected and expected != record['sha256']:
        raise RuntimeError('params.yaml changed during the flow. Start a new run.')
    if os.getenv('MLOPS_REQUIRE_COMMITTED_PARAMS') == '1' and record['configuration'] != 'committed':
        raise ValueError('Scheduled training requires committed params.yaml. Commit or restore its changes.')
