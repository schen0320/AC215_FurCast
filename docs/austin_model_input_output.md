# Austin model input and output contract

This guide covers inference inputs, response interpretation, failure handling
and running a real sample. For modeling rationale, data, evaluation and
limitations, see the [Austin LOS and P(adopt) report](austin_los_P%28adopt%29_report.md).

This is a Python batch interface, not an HTTP endpoint. The validated models
are defined in
[`prediction_schema.py`](../src/model-deploy/austin_los/prediction_schema.py);
batch prediction and the sample CLI are in
[`predict_sample.py`](../src/model-deploy/austin_los/scripts/predict_sample.py).

## Input

One record represents an episode that is still in shelter at the prediction time.
The caller must establish current in-shelter status; prediction does not infer it.

| Field | Type | Meaning |
|---|---|---|
| `episode_id` | nonempty string | Identifier for this intake episode, not a model feature |
| `species` | string or null | Species at intake |
| `intake_type` | string or null | Intake category |
| `intake_condition` | string or null | Condition at intake |
| `sex_at_intake` | string or null | Sex/alteration category at intake |
| `breed_at_intake` | string or null | Breed at intake |
| `color_at_intake` | string or null | Color at intake |
| `age_days_approx` | finite number >= 0 or null | Approximate age at intake, in days |
| `intake_month` | integer 1..12 | Month of intake |
| `days_in_shelter` | integer 0..60 | Whole elapsed days for this intake episode |

All fields are required; additional fields are rejected. Use the dataset's
normalized categorical vocabulary and the saved train-fitted preprocessor.
Null values are passed as missing values to that preprocessor; never refit it
at prediction time. Identifiers, outcome labels and elapsed days are not added
to the eight intake features. Days select the conditional curve landmark.
The caller can compute days by flooring elapsed time since intake.

Example input (illustrative, not a real animal):

```json
{
  "episode_id": "example",
  "species": "Dog",
  "intake_type": "Stray",
  "intake_condition": null,
  "sex_at_intake": "Male",
  "breed_at_intake": "American Pit Bull Terrier",
  "color_at_intake": "White",
  "age_days_approx": 730,
  "intake_month": 3,
  "days_in_shelter": 14
}
```

For application integration, validate each record with
`PredictionInput.model_validate(record)`, then call
`predict_animals(inputs, preprocessor, model)` with a nonempty list of validated
inputs and the trusted saved preprocessor/model. It returns one
`PredictionOutput` per input, in input order. Episode IDs must be unique within
a batch. No outcome labels are required.

## Output

```json
{
  "episode_id": "example",
  "days_in_shelter": 14,
  "horizon_days": 30,
  "p_adopt_next30": 0.28,
  "remaining_stay": {
    "statistic": "median",
    "endpoint": "any_exit",
    "estimated_days": 35,
    "exceeds_prediction_window": false,
    "lower_bound_days": null
  }
}
```

This is illustrative, not a measured prediction.

- `p_adopt_next30` is the probability of adoption during `(d, d+30]`,
  conditional on still being in shelter at day `d`. It is not the
  probability of eventual adoption or an estimated intervention effect.
- `remaining_stay.estimated_days` is the first whole day where conditional
  survival falls to 0.5 or below. It estimates median remaining time until
  **any exit**, not mean LOS, total LOS, or time specifically to adoption.
- If the median is beyond the intake-day-90 grid, `estimated_days` is null,
  `exceeds_prediction_window` is true, and `lower_bound_days` is `90-d`.
  For example, at day 14 a lower bound of 76 means display `76+ days`,
  not an exact estimate of 76.
- There is no tier, other-exit probability or still-in-shelter probability in
  the public output. Competing events remain in the model and diagnostic metrics.

The 0..60 input range is a mathematical window constraint, not evidence that
every landmark has sufficient empirical support. Review support/calibration
reports before presenting these estimates operationally.

## Nulls, prediction windows and errors

| Case | Handling |
|---|---|
| Missing categorical value or age | Send explicit JSON `null`; do not omit the required field. The saved preprocessor handles missing values. |
| Median reached within the grid | Read `estimated_days`; `exceeds_prediction_window=false` and `lower_bound_days=null`. |
| Median not reached by intake day 90 | `estimated_days=null`, `exceeds_prediction_window=true`; display `lower_bound_days` with a `+`, not as an exact duration. |
| Invalid input | Pydantic validation fails: for example, extra/missing fields, nonfinite age, negative age, or invalid month/day. Correct the input rather than inventing defaults. |
| Empty batch or duplicate episode IDs | Prediction raises `ValueError`; supply a nonempty batch with unique IDs. |
| Malformed curves or negligible survival at day `d` | Prediction raises an explicit error; show prediction as unavailable, not probability zero or NaN. |
| Missing/unreadable input files or trusted model artifacts | The sample command fails; check paths and provide the required artifacts before retrying. |

Month and elapsed days must be integers, not strings, floats or booleans.
A day beyond 60 is rejected: there is no extrapolation or automatic long-stay
tier. A null remaining-time estimate is valid only in the documented
beyond-window form; adoption probability is never a successful null response.
These are Python/CLI errors; HTTP status mapping belongs to a future API layer.

## Run a real sample

From the repository root, using the existing environment and trusted artifacts:

```bash
uv sync --locked
uv run --locked python -m los_cox_deploy.scripts.predict_sample \
  --days-in-shelter 14 --sample-size 5
```

Defaults read `results/austin_los/austin_current_competing/` and
`results/austin_los/product_v1/models/M1.joblib`. The sample loader uses validation labels
only to select episodes observed in shelter at the landmark. `predict_animals`
itself takes validated inputs, the preprocessor and fitted model without labels.

Outputs under `results/austin_los/product_v1/`:

- `sample_predictions.csv`: flattened inputs and the two public metrics,
  plus horizon and remaining-time bounds.
- `sample_predictions.json`: matching `inputs` and nested `predictions` arrays.
- `sample_predictions.schema.json`: generated JSON Schemas for one input and
  one output record, from the Pydantic models.

Use `--output /path/to/sample.csv` to choose a different output stem.
`--input-dir`, `--models-dir` and `--config` override the corresponding inputs.
`FURCAST_ROOT` overrides the root for default data/output paths. Default config
is stored in `src/model-training/austin_los/configs/product_v1.yaml`;
`--config` overrides it.

### Verified sample

The saved CS-Cox model and train-fitted preprocessor produced the following five
validation samples at day 14, without fitting. Values matched the saved
validation curves; they demonstrate inference consistency, not accuracy against
these animals' eventual outcomes.

| Sample | Species / intake type | `p_adopt_next30` | Median remaining until any exit |
|---|---|---:|---:|
| 1 | Dog / ACO - Impound | 18.82% | 47 days |
| 2 | Dog / ACO - Impound | 18.68% | 51 days |
| 3 | Dog / ACO - Impound | 25.79% | 37 days |
| 4 | Cat / Owner Surrender | 52.95% | 22 days |
| 5 | Dog / Stray | 48.55% | 23 days |

## Related documentation

Internal files such as `predictions/M1_validation.csv` (90-day adoption
summaries) and `validation_landmark_outputs.csv` (all three conditional
probabilities, remaining-time diagnostics and observation status) are research
artifacts, not the public response schema.

Training commands and workflow details live in the
[training README](../src/model-training/austin_los/README.md) and
[workflow README](../src/ml-workflow/austin_los/README.md), not this inference contract.
