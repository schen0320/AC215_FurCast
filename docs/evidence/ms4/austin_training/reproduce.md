# Reproduce the recorded Austin MS4 experiments

[Results](../../../austin_ms4_training.md) · [Evidence index](README.md)

These are portable replay commands, normalized from the successful local runs. **They
were not executed again for this GitHub handoff.** Use new output directories; preserve
existing models and data. Run from the repository root on the designated branch, with
valid GCP Application Default Credentials and the locked Python 3.12 environment.
No command below scores final test or publishes a model.

## Environment

```bash
uv sync --locked --project src/model-training/austin_los
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
```

Use the default development dependencies: Cox's real API prediction path needs
`furcast-los-cox-deploy`. Do not copy a machine-specific Python overlay or credential file.
If ADC is absent, complete normal local `gcloud auth application-default login`.

Recorded runtime: Python 3.12.15, LightGBM 4.7.0, scikit-learn 1.9.1,
scikit-survival 0.28.0, pandas 2.2.3, NumPy 2.5.4 and SciPy 1.18.1.
On a clean Intel Mac, building the locked cryptography 50.0.2 may require Rust and
OpenSSL development headers/libraries; the recorded setup used a private OpenSSL 3.5.9
build with process-local `OPENSSL_DIR` / `OPENSSL_STATIC` settings. This installation
step is separate from runtime loading: LightGBM required OpenMP, supplied by the active
environment's `site-packages/sklearn/.dylibs`. If needed, set that library path *after*
`uv run` using `/usr/bin/env DYLD_LIBRARY_PATH=...`. Do not change library files or the
lock. Initial environment/loader failures remain local and are not the successful runs.

## LightGBM: matched baseline/IPCW

```bash
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.compare_ipcw \
  --data-uri gs://ac215-furcast/processed/austin_los/combined_competing/v1/ \
  --output-dir results/austin_los/ms4_ipcw_replay_01 \
  --config src/model-training/austin_los/configs/lgbm.yaml \
  --seed 42
```

A verified local copy may replace `--data-uri`. The runner excludes test matrices,
test labels and the master label table, reuses the same data for both arms, and defaults
to no W&B. It uses legacy >=2020 and the same hyperparameters; only censoring weighting
changes. Expected primary scores and source file hashes are in
[summary.json](lightgbm_ipcw/summary.json); detailed values are in
[comparison.csv](lightgbm_ipcw/comparison.csv). Do not assume bitwise equality across
different native runtimes. The real successful run was `comparison-seed42-run02` at
`ed9264b36219f02640ce608e928dc737e506f064` (exit 0, 83.328 seconds).

## Cox: reproduce the served reference

```bash
test ! -e results/austin_los/ms4_cox_reference_replay_01 || exit 1
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.eval_served_median \
  --no-wandb --check-served-m1 \
  --out-dir results/austin_los/ms4_cox_reference_replay_01
```

This calls the repository's real prediction/conversion functions, with current-only v1,
Cox `jdimt3hz` and KM `y8eveyni`. It also checks served M1 medians/bounds. The recorded
reference used the same evaluator with input locations redirected to verified local
GCS copies; evaluation code was unchanged. Expected median exceed rates are
0.3635714868385962 / 0.5688578145014962 at d0/d30. The original run at `ed9264b`
exited 0 in 67.826 seconds. Stop and resolve versions if these values do not match.

## Cox: same-coefficient temporal recalibration

Restore only the needed current-v1 objects into a new, separate directory:

```bash
CURRENT_DATA_DIR=results/austin_los/ms4_current_v1_replay_01
CURRENT_URI=gs://ac215-furcast/processed/austin_los/current_competing/v1
uv run --locked --project src/model-training/austin_los \
  python - "$CURRENT_DATA_DIR" <<'PY'
from pathlib import Path
import sys
from google.cloud import storage

destination = Path(sys.argv[1])
destination.mkdir(parents=True, exist_ok=False)
bucket = storage.Client(project='ac215-508611').bucket('ac215-furcast')
files = ('manifest.json', 'X_train.npz', 'labels_train.csv', 'X_validation.npz',
         'labels_validation.csv', 'intake_features.csv', 'feature_names.json',
         'train_fitted_preprocessor.joblib')
for filename in files:
    blob = bucket.blob('processed/austin_los/current_competing/v1/' + filename)
    blob.download_to_filename(destination / filename)
PY

uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.recalibrate_cox_baseline \
  --data-dir "$CURRENT_DATA_DIR" \
  --protocol src/model-training/austin_los/configs/cox_recent_baseline_protocol.json \
  --reference-check docs/evidence/ms4/austin_training/cox_recalibration/served_reference_check.json \
  --out-dir results/austin_los/ms4_cox_temporal_replay_01
```

`served_reference_check.json` is the **archived verified reference receipt**, not a claim
that the new replay has already passed. The temporal CLI checks actual input MD5s and
the paired preprocessor SHA256 against it. It requires a local manifest and the original
86-column order; a 90-column combined bundle will fail. The separate reference command
above reproduces the archived values again; it writes metrics, not a new reference receipt.
The download uses Python ADC directly; it does not depend on a separate active gcloud CLI account.

The protocol fixes inner fit as of 2025-08-01, main fit as of 2025-10-01, and recent
calibration as of 2026-01-01, all America/Chicago. Outcomes are recensored at each cutoff;
original censored rows never gain future outcomes. The comparison holds coefficients,
alpha, offsets, representation and API conversion fixed. Frozen validation is evaluated
only after fitting/calibration, and test is never loaded. Risk-set size 30 is a diagnostic
flag, not a rule that changes predictions or selects a window.

Expected cohort/metric/artifact hashes: [Cox summary](cox_recalibration/summary.json).
The successful temporal run was `temporal-run01` at `9084779` (exit 0, 26.449 seconds).
Load historical preprocessors using `los_cox.artifacts.load_artifact`, not a bare
`joblib.load`; saved new model classes are provided by that source commit. Preserve the
paired preprocessor, feature names and schema alongside any replay checkpoints.

## Existing test evidence

The original software suite reported 154 passed / 5 skipped; 37 added Cox helper tests
also passed. These include synthetic fixtures and do not establish model improvement.
No retraining or test scoring is needed to inspect this handoff. To rerun only the helper
tests deliberately in a development environment:

```bash
uv run --locked --project src/model-training/austin_los python -m pytest \
  src/model-training/austin_los/tests/test_recalibrated_cox.py \
  src/model-training/austin_los/tests/test_temporal_cohorts.py -q
```
