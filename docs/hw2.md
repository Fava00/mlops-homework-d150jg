# HW2: Data Validation and Evaluation Gates

This homework stage adds:

1. Data validation stage, that can check incoming data.
2. Model gate, that can check evaluation results before model registration.

## 1. Data contracts

Contracts are defined in `src/mlops_project/schemas.py` with Pandera.

The ingestion contract checks the columns in the version-two dataset. It
rejects unexpected columns, missing values, incorrect types, invalid dates
and numeric values outside their declared ranges. For example, `hr` must be
between 0 and 23, and the normalized weather variables must be between 0
and 1.

The target `cnt` must be between 0 and 2,000. The largest observed value in
this dataset is 977. The upper bound is a corruption check with room above
the observed data; it is not a claim about the maximum possible number of
rentals in every future system.

The model-input contract accepts only the 12 predictor columns. It excludes
the target and the date, so an unexpected target column cannot be passed
to the model as an input.

## 2. Data validation gate

The `validate` stage runs before `prepare` and writes
`reports/validation.json`. The `prepare` stage depends on that report.
When validation fails, the stage returns a nonzero exit code and DVC stops.

To demonstrate a failure:

```powershell
uv run python -m mlops_project.demo_data_gate
```

The command creates a temporary DVC project, changes one hour to `24` and
runs `dvc repro`. The original dataset and pointer are not changed.

Example output:

```text
Running stage 'validate':
> uv run python -m mlops_project.pipeline validate
Data validation: fail
ERROR: failed to reproduce 'validate': failed to run: uv run python -m mlops_project.pipeline validate, exited with 1
Expected DVC failure observed (exit 255); prepare did not run.
Temporary project removed.
Original data and DVC pointer were not changed.
```

The valid dataset contains 17,379 rows. Its validation report currently
has status `pass`.

## 3. Evaluation slices

The evaluation stage writes aggregate metrics to `metrics/metrics.json`
and group metrics to `metrics/slices.json`. Slice definitions are stored
in `params.yaml`.

| Slice | Groups | Why it matters |
| --- | --- | --- |
| Working day | Working and non-working days | Rental patterns can differ between commuting days and weekends or holidays. |
| Hour | Commute hours: 7–9 and 16–18; other hours | Errors during busy hours may affect bike availability and rebalancing decisions. |

The hour groups are based on the time of day for all days, including
weekends. Each slice reports its number of rows, target minimum, maximum
and standard deviation, as well as MAE and RMSE.

| Group | Rows | Target standard deviation | MAE | RMSE |
| --- | ---: | ---: | ---: | ---: |
| Working day | 2,961 | 227.07 | 45.28 | 71.86 |
| Non-working day | 1,415 | 201.94 | 48.36 | 71.02 |
| Commute hours | 1,095 | 241.06 | 81.27 | 108.12 |
| Other hours | 3,281 | 168.59 | 34.60 | 54.17 |

The pipeline does not impute or scale these features. The slices use the
untransformed feature values in the prepared evaluation dataset.

## 4. Acceptance criteria and baseline

The acceptance criteria are in `params.yaml`, under `acceptance`, with
`criteria_version: '1'`. The baseline file is `metrics/baseline.json`.

The recorded champion was resolved from the MLflow alias
`models:/bike-demand-random-forest@staging`. Its source run ID is
`5907a49e09d24f678c8fb0ed265786c8`.

To refresh the baseline from that alias:

```powershell
uv run python -m mlops_project.baseline
```

Refreshing the baseline changes what later comparisons use, so it should
be done deliberately after selecting the appropriate champion.

### Constant predictor

As a simple reference, I used the mean rental count in the training set
(approximately 167.71 rentals per hour) as a constant prediction for every
evaluation row.

| Predictor | RMSE | MAE | R² |
| --- | ---: | ---: | ---: |
| Training-mean constant | 236.06 | 177.39 | -0.155 |
| Current model | 71.59 | 46.28 | 0.894 |

The current model performs better than the constant predictor on these
metrics. The acceptance floors also require better results than the
constant predictor.

### Threshold justifications

| Criterion | Threshold | Measured basis and reasoning |
| --- | ---: | --- |
| Minimum R² | 0.80 | The model scored 0.894 and the constant predictor scored -0.155. The floor leaves a margin below the current model while requiring performance above the constant. |
| Minimum negative MAE | -65 | This means MAE must be at most 65 rentals/hour. The current MAE is 46.28; the constant predictor's MAE is 177.39. |
| Maximum RMSE increase over champion | 8% | The champion RMSE is 71.59, giving an allowed maximum of approximately 77.32. The 8% is a chosen tolerance, not a confidence interval. |
| Minimum slice support | 100 rows | The smallest current slice has 1,095 rows. Groups below 100 are skipped instead of being treated as reliably measured. |
| Maximum slice RMSE | 130 rentals/hour | The largest current slice RMSE is 108.12 for commute hours. The limit leaves a margin above that observed value. |

These criteria were chosen after observing the model's results for the
homework. In a production process, acceptance criteria should be agreed
before evaluating the candidate model.

## 5. Model gate

The `gate` phase reads the aggregated metrics, sliced ​​metrics, baseline, and acceptance criteria. It generates a `reports/gate.json` file, which includes the version of the criteria, individual checks, the count of failed and skipped checks, and an overall `GO` or `NO-GO` status.

If the baseline is missing, or if a slice falls below the minimum support threshold, the system marks it as `skipped`, along with the reason. A skipped check is not considered successful; it results in a `NO-GO` outcome. The output does not include a timestamp.

The registration command requires a valid, current `GO` status for the given execution. Additionally, it verifies that the input data recorded in the status has not changed.

### Demonstrating rejection

Start with the pipeline in its normal GO state, then run:

```powershell
uv run python -m mlops_project.demo_model_gate
```

The command temporarily changes `max_depth` to 1, reproduces the pipeline,
attempts registration, and then restores the original parameters and
reproduces the selected model.

Example output:

```text
Testing max_depth=1
Stage 'train' is cached - skipping run, checking out outputs
Stage 'evaluate' is cached - skipping run, checking out outputs
Running stage 'gate':
NO-GO: 7 failed, 0 skipped
ERROR: failed to reproduce 'gate'
Bad model RMSE: 199.81970; champion RMSE: 71.59137
Bad model run: 5bf28e97a32b4dd0b1b0b293ba02b003; model artifact exists: True
ValueError: Registration refused: a current GO verdict for this run is required
Expected registration refusal observed.

Restored params.yaml; reproducing the selected model.
GO: 0 failed, 0 skipped
Restored pipeline to GO.
```

### Missing Baseline

If the gate check is executed while the `metrics/baseline.json` file is missing, the status of the regression check will be `skipped`, the count of skipped items will be 1, and the result will be `NO-GO`. When using the `dvc repro` command, DVC will halt before reaching the gate check, as the file serving as the baseline is considered a declared dependency.

## 6. Subgroup check

I compared the model’s MAE (Mean Absolute Error) values ​​for workingdays vs non-working days. The measured MAE values ​​are approximately 45.28 and 48.36 rentals per hour, respectively, representing an absolute difference of about 3.08 rentals per hour.

I chose this segmentation because weekdays and other days may exhibit different travel patterns, and there is sufficient data available for both groups. I am presenting this difference as an observation rather than treating it as a strict threshold; a discrepancy in aggregate error does not, in itself, imply that the outcome is unfair. Furthermore, establishing an appropriate operational limit would require the involvement of the relevant stakeholders.

This comparison does not assess demographic fairness. For instance, I would like to examine the model’s performance regarding people with disabilities, but the dataset contains no information on this. Such an analysis would require appropriate data collection and consent at an earlier stage of the data-gathering process, with particular attention paid to data privacy and representativeness.

## 7. What the gates cannot catch

The data contract verifies whether individual values ​​comply with the declared rules.

It cannot determine whether the records are representative of future demand,
whether every recorded value is correct, or whether weather information
will be available at the time a forecast is required.

The model gate evaluates the recorded metrics and defined groups over this
evaluation period. The GO does not guarantee performance for a different period
or for groups missing from the dataset. Since the evaluation period was also used
during the model selection process, this does not constitute an untouched final test.