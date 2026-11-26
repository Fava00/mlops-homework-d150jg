import hashlib
from types import SimpleNamespace
from urllib.error import URLError

import pytest
from prefect import flow
from prefect.context import get_run_context
from prefect.testing.utilities import prefect_test_harness

from mlops_project import flows, parameters, tasks
from mlops_project.bootstrap_data import check_pointer


@pytest.mark.parametrize('status', ['', 'M  params.yaml', ' M params.yaml'])
def test_configuration_records_git_status_and_values(tmp_path, monkeypatch, status):
    monkeypatch.chdir(tmp_path)
    content = b'train:\n  max_depth: 8\nprepare:\n  test_start: "2012-07-01"\n'
    parameters.PARAMS_FILE.write_bytes(content)
    monkeypatch.setattr(parameters.subprocess, 'run', lambda *args, **kwargs: None)
    monkeypatch.setattr(parameters.subprocess, 'check_output', lambda *args, **kwargs: status)
    _, record = parameters.read_parameters()
    assert record['configuration'] == ('uncommitted' if status else 'committed')
    assert record['train'] == {'max_depth': 8}
    assert record['sha256'] == hashlib.sha256(content).hexdigest()


def test_scheduled_configuration_refuses_uncommitted_parameters(monkeypatch):
    monkeypatch.setattr(tasks, 'read_parameters', lambda: ({}, {'configuration': 'uncommitted'}))
    with pytest.raises(ValueError, match='Commit or restore'):
        tasks.check_configuration.fn(True)


def test_failed_pipeline_stops_before_registration(monkeypatch):
    monkeypatch.setattr(flows, 'get_run_context', lambda: SimpleNamespace(
        flow_run=SimpleNamespace(deployment_id=None)))
    monkeypatch.setattr(flows, 'check_configuration', lambda scheduled: {})
    monkeypatch.setattr(flows, 'check_mlflow_health', lambda: None)

    def fail(*args):
        raise RuntimeError('gate rejected model')

    monkeypatch.setattr(flows, 'run_pipeline', fail)
    monkeypatch.setattr(flows, 'register_model', lambda run_id: pytest.fail('Unexpected registration'))
    with pytest.raises(RuntimeError, match='gate rejected model'):
        flows.training_flow.fn(publish=True)


def test_health_task_retries_one_transient_failure(monkeypatch):
    from contextlib import nullcontext

    attempts = []

    def health(*args, **kwargs):
        attempts.append(get_run_context().task_run.run_count)
        if len(attempts) == 1:
            raise URLError('temporary connection failure')
        return nullcontext(SimpleNamespace(status=200))

    monkeypatch.setattr(tasks, 'urlopen', health)

    @flow
    def probe():
        tasks.check_mlflow_health.with_options(retry_delay_seconds=0)()

    with prefect_test_harness():
        probe()
    assert attempts == [1, 2]


def test_data_bootstrap_rejects_unexpected_bytes():
    with pytest.raises(ValueError, match='differs from the DVC pointer'):
        check_pointer(b'changed', {'md5': hashlib.md5(b'expected').hexdigest(), 'size': 8})
