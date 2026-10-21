"""Evaluate one saved, validation-selected model on the reserved internal test."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

from .data import DEFAULT_SNAPSHOT, load_prepared, load_split, sha256
from .metrics import evaluate


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def evaluate_run(run_dir, data_dir, snapshot_manifest=DEFAULT_SNAPSHOT):
    run_dir, data_dir = Path(run_dir).resolve(), Path(data_dir).resolve()
    output = run_dir / "test_evaluation"
    if output.exists():
        raise FileExistsError(f"Evaluation already exists: {output}. Read the saved results; do not overwrite them.")
    if run_dir == data_dir or data_dir in run_dir.parents:
        raise ValueError("The model run directory must be outside the prepared data directory.")

    training_path = run_dir / "run_manifest.json"
    training = json.loads(training_path.read_text())
    if training["status"] != "succeeded":
        raise ValueError("Only a successful training run can be evaluated.")
    if training["packages"]["scikit-learn"] != version("scikit-learn"):
        raise ValueError("Use the scikit-learn version recorded by the training run.")
    model_path = run_dir / "baseline_model.joblib"
    model_hash = sha256(model_path)
    if model_hash != training["artifact_sha256"]["baseline_model.joblib"]:
        raise ValueError("Saved model checksum does not match the training manifest.")
    bundle = joblib.load(model_path)

    # Reuse the frozen snapshot and isolation checks; this does not fit any model.
    prepared = load_prepared(data_dir, snapshot_manifest)
    if (prepared.snapshot_sha256 != training["snapshot_sha256"]
            or prepared.snapshot_sha256 != bundle["snapshot_sha256"]
            or prepared.input_hashes != training["input_sha256"]):
        raise ValueError("Evaluation data does not match the model's training snapshot.")
    if prepared.feature_names != bundle["feature_names"]:
        raise ValueError("Evaluation feature order does not match the saved model.")
    if bundle["target"] != training["target"] or bundle["target"] != "AdoptionSpeed in {3,4}":
        raise ValueError("Saved target definition does not match slow-adoption classification.")
    threshold = float(bundle["threshold"])
    if not np.isfinite(threshold) or not 0 <= threshold <= 1 or threshold != training["threshold"]:
        raise ValueError("Saved threshold does not match the validation-selected threshold.")
    validation_path = run_dir / "validation_selected.json"
    if sha256(validation_path) != training["artifact_sha256"]["validation_selected.json"]:
        raise ValueError("Validation metrics checksum does not match the training manifest.")
    validation = json.loads(validation_path.read_text())

    # Record the frozen choices before loading or scoring test targets.
    output.mkdir(exist_ok=False)
    manifest = {
        "status": "running", "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_run_id": training["run_id_utc"], "selected_model": training["selected_model"],
        "model_sha256": model_hash, "training_manifest_sha256": sha256(training_path),
        "snapshot_sha256": prepared.snapshot_sha256, "input_sha256": prepared.input_hashes,
        "threshold": threshold, "seed": training["seed"], "target": bundle["target"],
        "model_refitted": False, "threshold_retuned": False, "test_evaluated": False,
        "review_fractions": [0.1, 0.2], "python": sys.version, "platform": platform.platform(),
        "packages": {name: version(name) for name in ("numpy", "scipy", "pandas", "scikit-learn", "joblib")},
        "evaluation_source_sha256": {name: sha256(Path(__file__).with_name(name))
                                     for name in ("evaluate_test.py", "metrics.py", "data.py")},
    }
    write_json(output / "evaluation_manifest.json", manifest)
    try:
        audit = json.loads((data_dir / "audit.json").read_text())
        x_test, labels, y_test = load_split(data_dir, "test", audit, prepared.feature_names)
        model = bundle["model"]
        positive_column = list(model.classes_).index(1)
        probability = model.predict_proba(x_test)[:, positive_column]
        # Never fit, select a model, or search for a threshold on test data.
        metrics = evaluate(y_test, probability, threshold=threshold, seed=training["seed"])
        manifest["test_evaluated"] = True
        write_json(output / "test_metrics.json", metrics)
        predicted = (probability >= threshold).astype(int)
        pd.DataFrame({
            "PetID": labels["PetID"], "matrix_row": labels["matrix_row"],
            "y_true": y_test, "p_slow": probability, "predicted_slow": predicted,
        }).to_csv(output / "test_predictions.csv", index=False)
        matrix = confusion_matrix(y_test, predicted, labels=[0, 1])
        pd.DataFrame(matrix, index=["actual_0", "actual_1"],
                     columns=["predicted_0", "predicted_1"]).to_csv(output / "test_confusion_matrix.csv")
        largest_group = int(labels["split_group"].value_counts().max())
        lines = [
            "# Frozen Baseline: Internal Test Evaluation", "",
            f"Training run: `{training['run_id_utc']}`. Model: **{training['selected_model']}**.",
            f"Model SHA-256: `{model_hash}`.",
            f"Input snapshot: `{prepared.snapshot_sha256}`.", "",
            f"Evaluate {len(y_test):,} held-out profiles with {x_test.shape[1]} prepared features; {int(y_test.sum()):,} are slow-adoption cases.",
            f"Use the saved validation-selected threshold **{threshold:.12f}** and ranking tie-break seed {training['seed']}.",
            "No model fitting, model selection, preprocessing fitting, or threshold tuning occurs in this evaluation.", "",
            "| Metric | Validation (used for selection) | Internal test |",
            "|---|---:|---:|",
        ]
        for key, title in (("ap", "AP"), ("precision_at_20pct", "Precision@20%"),
                           ("recall_at_20pct", "Recall@20%"), ("roc_auc", "ROC-AUC"),
                           ("brier", "Brier"), ("f1", "F1 at saved threshold")):
            lines.append(f"| {title} | {validation[key]:.4f} | {metrics[key]:.4f} |")
        lines += [
            "", "## Operational interpretation",
            f"Reviewing the highest-scoring 20% means {metrics['k_at_20pct']} profiles; {metrics['hits_at_20pct']} of them are actually slow, out of {int(y_test.sum())} total slow cases.",
            f"The saved classification threshold flags {metrics['flagged_count']} profiles ({metrics['flagged_fraction']:.1%}). This is a separate rule from top-20% review.",
            "", "## Interpretation and next steps",
            "These are the held-out results for this frozen baseline, not a new model-selection sweep.",
            "The validation/test difference reflects different held-out groups as well as selection on validation; it does not identify the cause of errors by itself.",
            f"The largest test split group contains {largest_group} profiles ({largest_group / len(y_test):.1%}); rows are not independent, so future uncertainty estimates should account for groups.",
            "This internal split comes from the labeled PetFinder cohort, not the official unlabeled Kaggle test. It is not temporal or prospective shelter validation.",
            "Retain these results as the frozen baseline reference. Make subsequent tuning decisions on training/validation, and disclose test reuse in later comparisons.",
        ]
        (output / "test_report.md").write_text("\n".join(lines) + "\n")
        if sha256(model_path) != model_hash or sha256(training_path) != manifest["training_manifest_sha256"]:
            raise RuntimeError("The saved model or training manifest changed during evaluation.")
        manifest.update(status="succeeded", test_shape=list(x_test.shape),
                        test_positive_count=int(y_test.sum()), largest_test_group=largest_group)
        manifest["artifact_sha256"] = {p.name: sha256(p) for p in sorted(output.iterdir())
                                       if p.name != "evaluation_manifest.json"}
        return output
    except Exception as error:
        manifest.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        write_json(output / "evaluation_manifest.json", manifest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True, help="Successful training run containing the saved model and manifest.")
    parser.add_argument("--data-dir", type=Path, required=True, help="The same prepared snapshot used for training.")
    parser.add_argument("--snapshot-manifest", type=Path, default=DEFAULT_SNAPSHOT)
    args = parser.parse_args(argv)
    try:
        output = evaluate_run(args.run_dir, args.data_dir, args.snapshot_manifest)
    except Exception as error:
        print(f"Test evaluation failed: {error}", file=sys.stderr)
        return 1
    print(f"Test evaluation saved to: {output}")
    print((output / "test_metrics.json").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
