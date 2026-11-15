from copy import deepcopy
import pytest
from mlops_project.gate import evaluate_gate, require_go


CRITERIA = {'criteria_version': '1', 'minimum_scores': {'r2': 0.8, 'neg_mae': -65},
            'regression': {'primary_metric': 'rmse', 'max_increase_fraction': 0.08},
            'slices': {'min_support': 100, 'max_rmse': 130}}
METRICS = {'r2': 0.89, 'mae': 46, 'rmse': 72}
BASELINE = {'metrics': {'rmse': 72}}
SLICES = [{'axis': 'day', 'group': 'work', 'n': 500, 'rmse': 70}]


def test_gate_passes_measured_model():
    result = evaluate_gate(METRICS, SLICES, BASELINE, CRITERIA)
    assert result['verdict'] == 'GO'
    assert result['skipped_count'] == 0


def test_gate_fails_regression():
    result = evaluate_gate({**METRICS, 'rmse': 100}, SLICES, BASELINE, CRITERIA)
    assert result['verdict'] == 'NO-GO'
    assert next(x for x in result['checks'] if x['name'] == 'baseline_regression')['status'] == 'fail'


def test_missing_baseline_is_skipped_and_blocks():
    result = evaluate_gate(METRICS, SLICES, None, CRITERIA)
    assert result['verdict'] == 'NO-GO'
    assert result['skipped_count'] == 1


def test_small_or_missing_slice_is_skipped():
    rows = deepcopy(SLICES)
    rows[0]['n'] = 5
    result = evaluate_gate(METRICS, rows, BASELINE, CRITERIA, {'day': {'groups': {'work': [1], 'other': [0]}}})
    assert result['skipped_count'] == 2
    assert result['verdict'] == 'NO-GO'


def test_registration_refuses_missing_verdict(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match='Registration refused'):
        require_go('run-id')
