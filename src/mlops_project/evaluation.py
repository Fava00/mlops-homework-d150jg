"""Evaluate later observations and attach the results to the training run."""
import json
from pathlib import Path

import joblib
import mlflow
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
import yaml
from .schemas import ModelInput
from .slices import calculate_slices


def regression_metrics(actual, predicted):
    return {
        'rmse': float(root_mean_squared_error(actual, predicted)),
        'mae': float(mean_absolute_error(actual, predicted)),
        'r2': float(r2_score(actual, predicted)),
    }


def evaluate():
    frame = pd.read_csv('data/processed/test.csv')
    model = joblib.load('models/model.joblib')
    features = ModelInput.validate(frame.drop(columns='cnt'), lazy=True)
    predictions = model.predict(features)
    metrics = regression_metrics(frame['cnt'], predictions)
    definitions = yaml.safe_load(Path('params.yaml').read_text())['slices']
    slices = calculate_slices(frame, predictions, definitions)
    run = json.loads(Path('models/run.json').read_text())
    mlflow.set_tracking_uri(run['tracking_uri'])
    with mlflow.start_run(run_id=run['run_id']):
        mlflow.log_metrics(metrics)
        mlflow.log_param('test_rows', len(frame))
    Path('metrics').mkdir(exist_ok=True)
    Path('metrics/metrics.json').write_text(
        json.dumps(metrics, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    Path('metrics/slices.json').write_text(
        json.dumps(slices, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n'
    )
    print(json.dumps(metrics, indent=2))
