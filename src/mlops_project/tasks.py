import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from prefect import get_run_logger, task
from prefect.tasks import exponential_backoff

from .parameters import read_parameters, verify_expected_parameters


class TransientServiceError(RuntimeError):
    pass


def should_retry(task, task_run, state):
    return isinstance(state.result(raise_on_failure=False), TransientServiceError)


@task(name='check-configuration', retries=0, cache_policy=None)
def check_configuration(scheduled):
    _, record = read_parameters()
    if scheduled and record['configuration'] != 'committed':
        raise ValueError('Scheduled training requires committed params.yaml. Commit or restore its changes.')
    get_run_logger().info('TRAINING_CONFIGURATION %s', json.dumps(record, sort_keys=True))
    return record


@task(name='check-mlflow-health', retries=3,
      retry_delay_seconds=exponential_backoff(backoff_factor=2),
      retry_jitter_factor=0.5, retry_condition_fn=should_retry, cache_policy=None)
def check_mlflow_health():
    base = os.getenv('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5500')
    try:
        with urlopen(f"{base.rstrip('/')}/health", timeout=5) as response:
            if response.status != 200:
                raise ValueError(f'Unexpected MLflow health response: {response.status}')
    except HTTPError as exc:
        if exc.code == 429 or exc.code >= 500:
            raise TransientServiceError(f'MLflow health returned HTTP {exc.code}') from exc
        raise
    except (URLError, TimeoutError) as exc:
        raise TransientServiceError(f'MLflow health is temporarily unavailable: {exc}') from exc


def reproduce_pipeline(record, scheduled, logger):
    _, current = read_parameters()
    if current != record or (scheduled and current['configuration'] != 'committed'):
        raise ValueError('params.yaml changed after the configuration check. Start a new run.')
    env = dict(os.environ, MLOPS_EXPECTED_PARAMS_SHA256=record['sha256'],
               MLOPS_REQUIRE_COMMITTED_PARAMS='1' if scheduled else '0',
               PYTHONIOENCODING='utf-8')
    command = ['uv', 'run', '--frozen', 'dvc', 'repro', '--force', '--no-run-cache']
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding='utf-8', errors='replace', env=env) as process:
        for line in process.stdout:
            logger.info('%s', line.rstrip())
        exit_code = process.wait()
    if exit_code:
        raise RuntimeError(f'dvc repro stopped with exit code {exit_code}; see the DVC stage logs.')
    verdict = json.loads(Path('reports/gate.json').read_bytes())
    if verdict['verdict'] != 'GO':
        raise RuntimeError('The pipeline has no GO verdict.')
    return verdict['run_id']


@task(name='reproduce-dvc-pipeline', retries=0, cache_policy=None)
def run_pipeline(configuration, scheduled):
    return reproduce_pipeline(configuration, scheduled, get_run_logger())


@task(name='register-approved-model', retries=0, cache_policy=None)
def register_model(run_id):
    from mlflow.tracking import MlflowClient

    from .provenance import connect
    from .registry import register

    connect()
    version = register(MlflowClient(), run_id, 'bike-demand-random-forest', 'staging')
    get_run_logger().info('REGISTERED_MODEL %s', json.dumps(version, sort_keys=True))
    return version
