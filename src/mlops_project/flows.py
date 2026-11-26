import argparse
from contextlib import chdir
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from prefect import flow
from prefect.client.schemas.schedules import CronSchedule
from prefect.context import get_run_context
from prefect.logging.loggers import flow_run_logger
from prefect.settings import PREFECT_API_URL, temporary_settings

from mlops_project.tasks import check_configuration, check_mlflow_health, register_model, run_pipeline


DEFAULT_CRON = '0 8 * * 1'
DEPLOYMENT_NAME = 'weekly-retrain'


def restore_empty_git_config():
    for name in os.getenv('MLOPS_EMPTY_GIT_CONFIG_VALUES', '').split():
        os.environ.setdefault(name, '')


def report_failure(flow, flow_run, state):
    details = {'flow_run_id': str(flow_run.id), 'name': flow_run.name,
               'state': state.name, 'message': state.message}
    flow_run_logger(flow_run, flow=flow).error('TRAINING_FLOW_FAILURE %s', json.dumps(details))


@flow(name='bike-demand-training', retries=0, on_failure=[report_failure])
def training_flow(scheduled: bool = False, publish: bool = False):
    restore_empty_git_config()
    scheduled = scheduled or get_run_context().flow_run.deployment_id is not None
    root = Path(os.environ.get('MLOPS_PROJECT_ROOT', Path(__file__).resolve().parents[2]))
    with chdir(root):
        configuration = check_configuration(scheduled)
        check_mlflow_health()
        run_id = run_pipeline(configuration, scheduled)
        if publish:
            register_model(run_id)
        return run_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['manual', 'scheduled', 'serve'])
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--cron', default=DEFAULT_CRON)
    args = parser.parse_args()
    load_dotenv()
    os.environ['MLOPS_PROJECT_ROOT'] = str(Path.cwd().resolve())
    api_url = os.environ.setdefault('PREFECT_API_URL', 'http://127.0.0.1:5520/api')
    with temporary_settings(updates={PREFECT_API_URL: api_url}):
        if args.command == 'serve':
            os.environ['MLOPS_EMPTY_GIT_CONFIG_VALUES'] = ' '.join(
                key for key, value in os.environ.items()
                if key.startswith('GIT_CONFIG_VALUE_') and not value
            )
            training_flow.serve(
                name=DEPLOYMENT_NAME,
                schedules=[CronSchedule(cron=args.cron, timezone='Europe/Budapest')],
                parameters={'scheduled': True, 'publish': args.publish},
                limit=1,
            )
        else:
            training_flow(scheduled=args.command == 'scheduled', publish=args.publish)


if __name__ == '__main__':
    main()
