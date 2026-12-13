"""Evaluate one saved, validation-selected model on the reserved internal test."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import platform
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

from data import load_metadata, load_split
from files import read_json, write_json, sha256
from reporting import save_test_report
from metrics import evaluate


def evaluate_run(run_dir, data_dir):
    run_dir, data_dir = Path(run_dir).resolve(), Path(data_dir).resolve()
    output = run_dir / "metrics"
    evaluation_path = output / "evaluation_manifest.json"
    if evaluation_path.exists():
        raise FileExistsError(f"Evaluation already exists: {output}. Read the saved results; do not overwrite them.")
    if run_dir == data_dir or data_dir in run_dir.parents:
        raise ValueError("The model run directory must be outside the prepared data directory.")

    training_path = run_dir / "run_manifest.json"
    training = read_json(training_path)
    if training["status"] != "succeeded":
        raise ValueError("Only a successful training run can be evaluated.")
    if training["packages"]["scikit-learn"] != version("scikit-learn"):
        raise ValueError("Use the scikit-learn version recorded by the training run.")
    model_path = run_dir / "models/baseline_model.joblib"
    model_hash = sha256(model_path)
    if model_hash != training["artifact_sha256"]["models/baseline_model.joblib"]:
        raise ValueError("Saved model checksum does not match the training manifest.")
    bundle = joblib.load(model_path)

    # Match the original data version before loading test features.
    feature_names, _, audit, hashes, snapshot_id = load_metadata(data_dir)
    if snapshot_id != bundle["snapshot_sha256"] or snapshot_id != training["snapshot_sha256"]:
        raise ValueError("Evaluation data does not match the model's training snapshot.")
    if feature_names != bundle["feature_names"]:
        raise ValueError("Evaluation feature order does not match the saved model.")
    if bundle["target"] != training["target"] or bundle["target"] != "AdoptionSpeed in {3,4}":
        raise ValueError("Saved target definition does not match slow-adoption classification.")
    threshold = float(bundle["threshold"])
    if not np.isfinite(threshold) or not 0 <= threshold <= 1 or threshold != training["threshold"]:
        raise ValueError("Saved threshold does not match the validation-selected threshold.")
    validation_path = run_dir / "metrics/validation_selected.json"
    if sha256(validation_path) != training["artifact_sha256"]["metrics/validation_selected.json"]:
        raise ValueError("Validation metrics checksum does not match the training manifest.")
    validation = read_json(validation_path)

    # Record the frozen choices before loading or scoring test targets.
    manifest = {
        "status": "running", "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_run_id": training["run_id_utc"], "selected_model": training["selected_model"],
        "model_sha256": model_hash, "training_manifest_sha256": sha256(training_path),
        "snapshot_sha256": snapshot_id, "input_sha256": hashes,
        "threshold": threshold, "seed": training["seed"], "target": bundle["target"],
        "model_refitted": False, "threshold_retuned": False, "test_evaluated": False,
        "review_fractions": [0.1, 0.2], "python": sys.version, "platform": platform.platform(),
        "packages": {name: version(name) for name in ("numpy", "scipy", "pandas", "scikit-learn", "joblib")},
        "evaluation_source_sha256": {name: sha256(Path(__file__).with_name(name))
                                     for name in ("evaluate_test.py", "metrics.py", "data.py")},
    }
    write_json(evaluation_path, manifest)
    try:
        x_test, labels, y_test = load_split(data_dir, "test", audit, feature_names)
        model = bundle["model"]
        positive_column = list(model.classes_).index(1)
        probability = model.predict_proba(x_test)[:, positive_column]
        # Never fit, select a model, or search for a threshold on test data.
        metrics = evaluate(y_test, probability, threshold=threshold, seed=training["seed"])
        # Store confusion counts with the other scores instead of a separate CSV.
        metrics["confusion_matrix"] = confusion_matrix(
            y_test, probability >= threshold, labels=[0, 1]
        ).tolist()
        manifest["test_evaluated"] = True
        write_json(output / "test_metrics.json", metrics)
        predicted = (probability >= threshold).astype(int)
        pd.DataFrame({
            "PetID": labels["PetID"], "matrix_row": labels["matrix_row"],
            "y_true": y_test, "p_slow": probability, "predicted_slow": predicted,
        }).to_csv(run_dir / "predictions/test_predictions.csv", index=False)
        largest_group = int(labels["split_group"].value_counts().max())
        save_test_report(run_dir / "reports", training, model_hash, snapshot_id,
                         x_test, y_test, threshold, validation, metrics, largest_group)
        if sha256(model_path) != model_hash or sha256(training_path) != manifest["training_manifest_sha256"]:
            raise RuntimeError("The saved model or training manifest changed during evaluation.")
        manifest.update(status="succeeded", test_shape=list(x_test.shape),
                        test_positive_count=int(y_test.sum()), largest_test_group=largest_group)
        manifest["artifact_sha256"] = {
            str(p.relative_to(run_dir)): sha256(p)
            for p in sorted(run_dir.rglob("test_*")) if p.is_file()
        }
        return output
    except Exception as error:
        manifest.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        write_json(evaluation_path, manifest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True, help="Successful training run containing the saved model and manifest.")
    parser.add_argument("--data-dir", type=Path, required=True, help="The same prepared snapshot used for training.")
    args = parser.parse_args(argv)
    try:
        output = evaluate_run(args.run_dir, args.data_dir)
    except Exception as error:
        print(f"Test evaluation failed: {error}", file=sys.stderr)
        return 1
    print(f"Test evaluation saved to: {output}")
    print((output / "test_metrics.json").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
