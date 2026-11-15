import json
from pathlib import Path

from mlflow.tracking import MlflowClient
from .provenance import connect


def main():
    connect()
    client = MlflowClient()
    name, alias = 'bike-demand-random-forest', 'staging'
    version = client.get_model_version_by_alias(name, alias)
    if not version.run_id:
        raise ValueError('The registered model has no source run')
    run = client.get_run(version.run_id)
    if any(key not in run.data.metrics for key in ('rmse', 'mae', 'r2')):
        raise ValueError('The registered run has incomplete metrics')
    baseline = {'model_uri': f'models:/{name}@{alias}', 'version': version.version,
                'run_id': version.run_id, 'metrics': {key: run.data.metrics[key] for key in ('rmse', 'mae', 'r2')}}
    Path('metrics/baseline.json').write_text(json.dumps(baseline, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(baseline, indent=2))


if __name__ == '__main__':
    main()
