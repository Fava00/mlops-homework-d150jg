# HW3: Orchestration

The bike demand training pipeline is executed by Prefect, either on demand or on a schedule. Both the Compose server and the Python client are pinned to Prefect 3.8.2. The server keeps its SQLite database inside the named prefect-data volume, so its run history survives a restart. The README covers the local credentials, the public data setup, and the first run.

## R1 and R2 — Flow and retry policy

The bike-demand-training flow first validates the configuration and the MLflow health, then runs dvc repro --force --no-run-cache, and finally registers the model when publication is requested. DVC already encodes the dependency chain validate → prepare → train → evaluate → gate; wrapping DVC in a single Prefect task keeps that chain defined in one place, and the task log records where DVC halted. Because of the force flags, an accepted invocation trains and evaluates even when its parameters match an earlier run, while a plain dvc repro would still skip unchanged stages.

| Prefect task | Retries | Reason |
| --- | --- | --- |
| `check-configuration` | 0 | A scheduled run which parameters changed needs a Git commit or a restored file before it can proceed. |
| `check-mlflow-health` | Up to 3 | The read-only health request tolerates connection errors, a timeout, HTTP 429, or a server error through exponential backoff with a factor of 2 and jitter. |
| `reproduce-dvc-pipeline` | 0 | A retry cannot repair invalid data or a NO-GO verdict, and rerunning the whole chain after a partial failure may spawn a second MLflow run. |
| `register-approved-model` | 0 | Registration creates a version and moves the alias; repeating it after a partial success risks a duplicate version. Inspect the registry state before doing it manually. |

The publish flow parameter decides whether the candidate gets registered. The model settings come from params.yaml.

## R3 — Parameters in Git

Launch a manual flow with uv run --frozen python -m mlops_project.flows manual. Launch the deployment's entry point with the default publication setting via uv run --frozen python -m mlops_project.flows scheduled. Both log the configuration status, the file's SHA-256, and the settings; training additionally records them in MLflow and models/run.json. Before training, a scheduled run rejects both staged and unstaged edits to params.yaml. Commit 756548a is an earlier change to the selected model settings.

In the R3 rehearsal, n_estimators was changed from 100 to 101 in a disposable clone. The results below were observed on 26 November 2026.

| Step | Prefect run | Result |
| --- | --- | --- |
| Manual, edit unstaged | `hypnotic-carp` | Logged `uncommitted` and 101 trees. Trained and reached GO. |
| Scheduled entry point, edit staged | `ultra-bee` | Failed in `check-configuration`. The message said “Scheduled training requires committed params.yaml. Commit or restore its changes.” No training task started. |
| Scheduled entry point, edit committed | `strange-pogona` | Logged `committed` and 101 trees. Trained a new MLflow run `ce4bee3de39148b4943c58e900e2c91f` and reached GO. |

The demo commit was `3dec5d7` in the disposable clone. The commands below
use a local identity just for the demo commit. The demo restored the
generated files and `git status --porcelain` returned no output.

## R4 — Schedule

With the stack running and the dataset in place, execute the following from the repository root:

```text
uv run --frozen python -m mlops_project.flows serve
```

This creates or updates bike-demand-training/weekly-retrain and starts the local process that executes its runs. By default the cron is 0 8 * * 1, meaning Mondays at 08:00 in Europe/Budapest. To replay the schedule demonstration, run:

```text
uv run --frozen python -m mlops_project.flows serve --cron "* * * * *"
```

Keep the process running until a scheduled run fires on its own. Run winged-swallow (01a2187a-a0da-7d41-a520-a949f3a7bc29) started at 16:31:01 Budapest time on 26 November 2026 and completed with GO. The audit deployment used the one-minute cron and was paused once the check was done.

If the serving process stops, nothing on this setup remains to execute the scheduled work. A missed run may show up late or never start at all, so the failure hook alone cannot catch it. The person maintaining the project should compare the start time of the last run against the expected Monday start and verify both the Prefect server and the serving process.

## R5 — Data failure evidence

The failure hook logs TRAINING_FLOW_FAILURE followed by a JSON payload holding the Prefect run ID, name, state and message. During the invalid-hour rehearsal, check-configuration and check-mlflow-health completed, reproduce-dvc-pipeline failed during validation, and preparation, training, evaluation, the quality gate and the registration task never started.

Shortened transcript from `evasive-kiwi`:

```text
Running stage 'validate':
Data validation: fail
ERROR: failed to reproduce 'validate': failed to run: uv run python -m mlops_project.pipeline validate, exited with 1
TRAINING_FLOW_FAILURE {"flow_run_id": "1823628d-d9fe-470d-9d51-94550f9c42d0", "name": "evasive-kiwi", "state": "Failed", "message": "Flow run encountered an exception: RuntimeError: dvc repro stopped with exit code 255; see the DVC stage logs."}
```

## R6 — Model gate refusal

The depth-1 manual run olive-carp used --publish. Validation passed and all five DVC stages started. The gate returned NO-GO, reproduce-dvc-pipeline therefore failed, and Prefect recorded no register-approved-model task for that run. The registry command likewise demands a matching, current GO verdict before it creates a version or moves the alias.

Shortened transcript:

```text
TRAINING_CONFIGURATION ... "configuration": "uncommitted", ... "max_depth": 1 ...
Running stage 'gate':
NO-GO: 7 failed, 0 skipped
ERROR: failed to reproduce 'gate': failed to run: uv run python -m mlops_project.pipeline gate, exited with 1
TRAINING_FLOW_FAILURE {"flow_run_id": "dbaa4d08-21ae-4fc3-a6d3-a73b1c705218", "name": "olive-carp", "state": "Failed", "message": "Flow run encountered an exception: RuntimeError: dvc repro stopped with exit code 255; see the DVC stage logs."}
```

## Repeat the R3, R5 and R6 demonstrations

Set up the HW3 setup in the original checkout and leave its Docker stack running. Then create a disposable clone of the submitted commit. From the original checkout in PowerShell, run:

```powershell
$demo = Join-Path ([System.IO.Path]::GetTempPath()) ("hw3-demo-" + [guid]::NewGuid())
git clone --local --no-hardlinks . $demo
Copy-Item .env (Join-Path $demo '.env')
Set-Location $demo
uv sync --locked --all-groups
uv run --frozen python -m mlops_project.bootstrap_data
git status --porcelain
```

For Bash, use the equivalent clone setup:

```bash
demo=$(mktemp -d)
git clone --local --no-hardlinks . "$demo"
cp .env "$demo/.env"
cd "$demo"
uv sync --locked --all-groups
uv run --frozen python -m mlops_project.bootstrap_data
git status --porcelain
```

Use a fresh clone together with the same locally created .env. Git status must print nothing before the demos. Save the Python block below as hw3_demo.py in your OS temporary directory, outside either checkout, then run it from the disposable clone in this order:

```powershell
$script = Join-Path ([System.IO.Path]::GetTempPath()) 'hw3_demo.py'
uv run --frozen python $script r3
uv run --frozen python $script r5
uv run --frozen python $script r6
git status --porcelain
```

On Bash, set `script="${TMPDIR:-/tmp}/hw3_demo.py"` and use `"$script"`
in the same three `uv run` commands.

The driver prints every command it runs and verifies each result. R3 leaves its single parameter commit in the clone. Every demo restores the dataset, the DVC pointer, the lock and the generated reports or model files to their pre-demo state. Prefect logs and MLflow runs remain available in the services.

```python
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd


sys.stdout.reconfigure(errors='backslashreplace')


def git(*arguments):
    return subprocess.check_output(['git', *arguments], text=True)


def flow(mode, *flags):
    command = ['uv', 'run', '--frozen', 'python', '-m',
               'mlops_project.flows', mode, *flags]
    print('> ' + ' '.join(command), flush=True)
    result = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=dict(os.environ, PYTHONIOENCODING='utf-8'),
        encoding='utf-8', errors='replace',
    )
    print(result.stdout, end='', flush=True)
    return result


def replace(path, old, new):
    content = path.read_bytes()
    if content.count(old) != 1:
        raise RuntimeError(f'Expected one occurrence of {old!r} in {path}')
    path.write_bytes(content.replace(old, new))


paths = [Path(name) for name in (
    'params.yaml', 'data/hour.csv', 'data/hour.csv.dvc', 'dvc.lock',
    'data/processed/train.csv', 'data/processed/test.csv',
    'models/run.json', 'models/model.joblib',
    'metrics/metrics.json', 'metrics/slices.json',
    'reports/validation.json', 'reports/gate.json',
)]
params, data = paths[:2]
if git('status', '--porcelain').strip():
    raise RuntimeError('Use a clean disposable clone')
saved = {path: path.read_bytes() if path.exists() else None for path in paths}
keep_demo_commit = False
staged_demo = False

try:
    case = sys.argv[1]
    if case == 'r3':
        replace(params, b'n_estimators: 100', b'n_estimators: 101')
        manual = flow('manual')
        assert manual.returncode == 0 and '"configuration": "uncommitted"' in manual.stdout
        git('add', '--', 'params.yaml')
        staged_demo = True
        refused = flow('scheduled')
        assert refused.returncode != 0 and 'Commit or restore' in refused.stdout
        assert "Running stage 'train':" not in refused.stdout
        print(git('-c', 'user.name=HW3 Demo', '-c', 'user.email=hw3-demo@example.invalid',
                  'commit', '-m', 'HW3 demo: train with 101 trees', '--', 'params.yaml'))
        keep_demo_commit = True
        accepted = flow('scheduled')
        assert accepted.returncode == 0 and '"configuration": "committed"' in accepted.stdout
        record = json.loads(Path('models/run.json').read_bytes())
        assert record['parameters']['configuration'] == 'committed'
        assert record['parameters']['train']['n_estimators'] == 101
        print('Trained configuration:', record['parameters'])
    elif case == 'r5':
        frame = pd.read_csv(data)
        frame.loc[0, 'hr'] = 24
        frame.to_csv(data, index=False, lineterminator='\n')
        refused = flow('manual', '--publish')
        assert refused.returncode != 0 and 'Data validation: fail' in refused.stdout
        assert 'TRAINING_FLOW_FAILURE' in refused.stdout
        assert "Running stage 'prepare':" not in refused.stdout
        assert 'register-approved-model' not in refused.stdout
    elif case == 'r6':
        replace(params, b'max_depth: 16', b'max_depth: 1')
        refused = flow('manual', '--publish')
        assert refused.returncode != 0 and 'TRAINING_FLOW_FAILURE' in refused.stdout
        verdict = json.loads(Path('reports/gate.json').read_bytes())
        print('Gate verdict:', verdict['verdict'])
        assert verdict['verdict'] == 'NO-GO'
        assert 'register-approved-model' not in refused.stdout
    else:
        raise ValueError('Choose r3, r5, or r6')
finally:
    if staged_demo and not keep_demo_commit:
        git('restore', '--staged', '--', 'params.yaml')
    for path, content in saved.items():
        if path == params and keep_demo_commit:
            continue
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)
    status = git('status', '--porcelain').strip()
    print('Git status after restoration:', status or 'clean')
    assert not status
```

## R7 — Run history

I queried the isolated Prefect server after restarting it and after finishing the R3 rehearsal. The snapshot contains demonstration runs, earlier debugging runs and the separate retry probe.

| Record | Total | By state |
| --- | ---: | --- |
| Flow runs | 12 | 5 Completed, 7 Failed |
| Task runs | 24 | 17 Completed, 7 Failed |

Task check-mlflow-health-411 finished on attempt 2 in the mlflow-retry-verification flow run amaranth-kangaroo: the local test endpoint first returned HTTP 503 and then HTTP 200 on the following attempt. The deployment was bike-demand-training/weekly-retrain, with cron * * * * * in Europe/Budapest for the rehearsal, while the repository default is 0 8 * * 1. In the Prefect UI, Runs shows the flow and its task states and logs, and Deployments shows the schedule.

## R9 — Tests

All 25 tests passed with uv run --frozen pytest -q. The retry test runs against Prefect's temporary test server and asserts attempt numbers 1 and 2 on a real task run. The project services are not required by the suite.

## What Prefect cannot tell me

Prefect reports task states, attempts, logs and start times. Because DVC bundles the five stages inside a single task, its logs and reports are what reveal the failing stage and the detailed checks. A successful run with a GO verdict only describes the selected evaluation period; it gives no evidence about future demand, missing hours, or whether the weather features will be available at forecast time. Prefect also cannot diagnose a missed schedule through a failure hook when the runner never started the flow.
