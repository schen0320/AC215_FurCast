# Recent full Cox and final-test execution protocol

[Results](../../../austin_ms4_training.md) · [Evidence index](README.md)

The recorded execution code is `f0a18b0f7c665f5eb536bf11305e93a2456882cf`.
The exact recorded selection/hash/time relationship is in [selection.json](selection.json)
and [executions.json](executions.json). The commands below document the successful
procedure with portable artifact roots. They were not rerun to prepare this handoff.

Use the [existing locked environment and ADC setup](../austin_training/reproduce.md#environment),
including the deployment package for real Cox API conversion. Process thread counts were
`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1`. Intel Mac native-library
workarounds are environment details, not model changes. No lock/dependency version changed.

## Recent full retraining: validation replay only

Restore verified current-v1 **train/validation only**, manifest and paired 86-column
preprocessor, as in the [existing allowlist recipe](../austin_training/reproduce.md#cox-same-coefficient-temporal-recalibration).
Keep the reference Cox `jdimt3hz` artifact, its schema/config/preprocessor together in a
trusted local directory. Verify hashes against the [existing reference receipt](../austin_training/cox_recalibration/served_reference_check.json).
Use a fresh output directory. From the repository root:

```bash
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
CURRENT_DATA_DIR=results/austin_los/current_v1_verified
REFERENCE_MODEL_DIR=results/austin_los/jdimt3hz_verified
RUN_DIR=results/austin_los/recent_full_cox_replay_01

uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.train_recent_cox \
  --data-dir "$CURRENT_DATA_DIR" \
  --reference-model-dir "$REFERENCE_MODEL_DIR" \
  --reference-check docs/evidence/ms4/austin_training/cox_recalibration/served_reference_check.json \
  --protocol src/model-training/austin_los/configs/cox_recent_full_refit.json \
  --out-dir "$RUN_DIR"
```

The committed protocol fixed July–December before new validation predictions, internal
October 1 cutoff, January 1 observation cutoff, tau60 alpha selection and conservative
promotion gates. Both cause coefficients and baselines are fitted anew; this is not the
earlier baseline-only update. It produces cohort/alpha/support metadata, recent model
checkpoints, a matched validation comparison and a validation-only selection decision.
The recorded run exited 0 in 17.927 seconds. Existing trusted binary artifacts are required;
hash metadata cannot substitute for a missing checkpoint.

## Final test: already completed, do not replay this frozen holdout

The implementation is reviewable in
[final_austin_test.py](../../../../src/model-training/austin_los/scripts/final_austin_test.py)
and [final_test_contract.py](../../../../src/model-training/austin_los/final_test_contract.py).
The following is an execution record template, **not an instruction to rerun this test**.
It is appropriate only for a separately authorized, independent future holdout/protocol.

```bash
# Documentation of the pre-test freeze step; artifacts must be verified and paired.
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.final_austin_test freeze \
  --selection "$RUN_ROOT/selection.json" \
  --validation-result "$RUN_ROOT/recent-full-cox-01/result.json" \
  --prior-test-audit "$RUN_ROOT/reports/prior-test-audit.json" \
  --reference-model-dir "$REFERENCE_MODEL_DIR" \
  --lgbm-model-dir "$LGBM_BASELINE_DIR" \
  --current-data-dir "$CURRENT_DATA_DIR" \
  --combined-data-dir "$COMBINED_DATA_DIR" \
  --baseline-evidence docs/evidence/ms4/austin_training/lightgbm_ipcw/summary.json

# Recorded order: selected Cox first, selected LightGBM second, serially.
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.final_austin_test score \
  --selection "$RUN_ROOT/selection.json" --kind cox
uv run --locked --project src/model-training/austin_los \
  python -m los_cox.scripts.final_austin_test score \
  --selection "$RUN_ROOT/selection.json" --kind lgbm
```

Freeze pins code, data, complete feature order and four artifact hashes before any test
file is hashed, copied or opened. The private manifest is immutable and its sanitized
counterpart is [selection.json](selection.json). Only `X_test.npz` and `labels_test.csv`
can be restored after the exclusive intent; the mixed master table remains prohibited.
All frozen non-test inputs are reverified before opening test. The runtime audit hook
also checked the selected test paths against the matching freeze and canonical intent.

The ledger lives in Git's **shared common directory**, keyed by frozen test-label MD5
and family. Moving the selection/output directory or using another worktree cannot reset
it. Existing intents, including failures, are not overwritten. Both source commit and
hashes must match. No `train.run --eval-test` is used: that path would retrain the model.
The selected LightGBM is loaded, not fitted, and uses the same legacy>=2020 train reference
for BSS. Test G estimation follows the existing validation metric definition.

The recorded final scores exited 0: Cox 12.713 seconds; LightGBM 14.629 seconds.
No rejected Cox or IPCW candidate was scored, and no checkpoint or parameter changed
after test access. Any future improvement must use a new evaluation plan, not this test.

## Software and artifact checks

Twenty-five fixture tests passed before execution: generic scored-split alignment and
API parity, frozen artifact/order checks, concurrent/repeat intent rejection, and
conservative validation selection. Existing historical software evidence was reused.
These are software checks, not statistical model-effect tests. Final packaging reads only
aggregate result/receipt files; it never invokes prediction or reads test targets again.
