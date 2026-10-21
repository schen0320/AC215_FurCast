"""Run a reproducible training/validation workflow on a frozen local snapshot."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
import logging
from pathlib import Path
import platform
import sys
import time
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix

from . import __version__
from .data import DEFAULT_SNAPSHOT, load_prepared, sha256
from .metrics import evaluate, select_threshold
from .reporting import save_plots, save_report

LOG = logging.getLogger("adoption_training")


def train_candidates(data, c_values, seed):
    candidates = [("dummy_prior", DummyClassifier(strategy="prior"))]
    candidates += [
        (f"logistic_C{c:g}", LogisticRegression(C=c, solver="lbfgs", max_iter=2000,
                                               tol=1e-6, random_state=seed))
        for c in c_values
    ]
    models, probabilities, rows = {}, {}, []
    for name, model in candidates:
        LOG.info("Training %s on %d rows", name, len(data.y_train))
        started = time.perf_counter()
        # Fail the run if optimization does not converge.
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            model.fit(data.x_train, data.y_train)
        elapsed = time.perf_counter() - started
        positive_column = list(model.classes_).index(1)
        probability = model.predict_proba(data.x_validation)[:, positive_column]
        metrics = evaluate(data.y_validation, probability, seed=seed)
        models[name], probabilities[name] = model, probability
        rows.append({"model": name, **metrics, "fit_seconds": elapsed})
        LOG.info("%s: AP=%.4f, P@20%%=%.4f, R@20%%=%.4f", name, metrics["ap"],
                 metrics["precision_at_20pct"], metrics["recall_at_20pct"])
    experiments = pd.DataFrame(rows)
    best_name = experiments.sort_values("ap", ascending=False, kind="stable").iloc[0]["model"]
    return models, probabilities, experiments, best_name


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def execute(args, run_dir, manifest):
    LOG.info("Validating prepared inputs: %s", args.data_dir)
    data = load_prepared(args.data_dir, args.snapshot_manifest)
    manifest.update({
        "snapshot_sha256": data.snapshot_sha256, "input_sha256": data.input_hashes,
        "feature_policy": data.policy, "split": data.split_method,
        "train_shape": list(data.x_train.shape), "validation_shape": list(data.x_validation.shape),
        "train_positive_rate": float(data.y_train.mean()),
        "validation_positive_rate": float(data.y_validation.mean()),
    })
    LOG.info("Inputs valid: train=%s, validation=%s; test targets remain unused",
             data.x_train.shape, data.x_validation.shape)
    models, probabilities, experiments, best_name = train_candidates(data, args.c_values, args.seed)
    best_model, probability = models[best_name], probabilities[best_name]
    threshold = select_threshold(data.y_validation, probability)
    selected = evaluate(data.y_validation, probability, threshold, args.seed)
    manifest.update({
        "selected_model": best_name, "threshold": threshold,
        "model_parameters": {name: model.get_params() for name, model in models.items()},
        "model_iterations": {name: model.n_iter_.tolist() for name, model in models.items() if hasattr(model, "n_iter_")},
    })
    experiments.to_csv(run_dir / "validation_experiments.csv", index=False)
    write_json(run_dir / "validation_selected.json", selected)
    write_json(run_dir / "feature_names.json", data.feature_names)
    joblib.dump({"model": best_model, "threshold": threshold, "target": manifest["target"],
                 "feature_names": data.feature_names, "snapshot_sha256": data.snapshot_sha256},
                run_dir / "baseline_model.joblib")
    pd.DataFrame({
        "PetID": data.validation_labels["PetID"], "matrix_row": data.validation_labels["matrix_row"],
        "y_true": data.y_validation, "p_slow": probability,
        "predicted_slow": (probability >= threshold).astype(int),
    }).to_csv(run_dir / "validation_predictions.csv", index=False)
    matrix = confusion_matrix(data.y_validation, probability >= threshold, labels=[0, 1])
    pd.DataFrame(matrix, index=["actual_0", "actual_1"], columns=["predicted_0", "predicted_1"]).to_csv(run_dir / "validation_confusion_matrix.csv")
    save_plots(run_dir, data, probabilities, best_name, args.seed)
    save_report(run_dir, data, experiments, manifest, selected)
    manifest["artifact_sha256"] = {
        p.name: sha256(p) for p in sorted(run_dir.iterdir())
        if p.is_file() and p.name not in {"run_manifest.json", "training.log"}
    }
    LOG.info("Selected %s; F1 threshold=%.6f flags %.1f%% of validation profiles",
             best_name, threshold, selected["flagged_fraction"] * 100)
    LOG.info("Top 20%%: %d reviewed, %d slow cases found out of %d",
             selected["k_at_20pct"], selected["hits_at_20pct"], data.y_validation.sum())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Directory containing prepared matrices and labels.")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"), help="Parent directory for unique runs.")
    parser.add_argument("--snapshot-manifest", type=Path, default=DEFAULT_SNAPSHOT,
                        help="Reviewed input SHA-256 manifest; defaults to the existing Starter snapshot.")
    parser.add_argument("--seed", type=int, default=215)
    parser.add_argument("--c-values", type=float, nargs="+", default=[0.1, 1.0, 10.0])
    args = parser.parse_args(argv)
    if not 0 <= args.seed < 2**32:
        parser.error("--seed must be an integer in [0, 2**32).")
    if any(not np.isfinite(c) or c <= 0 for c in args.c_values):
        parser.error("--c-values must be finite and positive.")
    if len({f"{c:g}" for c in args.c_values}) != len(args.c_values):
        parser.error("--c-values must have distinct experiment names.")
    args.data_dir, args.output_dir = args.data_dir.resolve(), args.output_dir.resolve()
    if args.output_dir == args.data_dir or args.data_dir in args.output_dir.parents:
        parser.error("--output-dir must be outside the prepared input directory.")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = args.output_dir / f"petfinder_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=False)
    LOG.setLevel(logging.INFO)
    handlers = [logging.StreamHandler(), logging.FileHandler(run_dir / "training.log")]
    for handler in handlers:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.addHandler(handler)
    component_dir = Path(__file__).resolve().parent.parent
    code_files = [*sorted(Path(__file__).resolve().parent.glob("*.py")), component_dir / "pyproject.toml", component_dir / "uv.lock"]
    manifest = {
        "status": "running", "component_version": __version__, "run_id_utc": run_id,
        "python": sys.version, "platform": platform.platform(),
        "packages": {name: version(name) for name in ("numpy", "pandas", "scipy", "scikit-learn", "matplotlib", "joblib")},
        "source_sha256": {str(p.relative_to(component_dir)): sha256(p) for p in code_files if p.is_file()},
        "seed": args.seed, "c_values": args.c_values, "target": "AdoptionSpeed in {3,4}",
        "data_dir": str(args.data_dir), "snapshot_manifest": str(args.snapshot_manifest),
        "selection": "Maximum validation AP; stable candidate-order tie break",
        "threshold_selection": "Maximum validation F1; highest-threshold tie break",
        "test_evaluated": False,
    }
    write_json(run_dir / "run_manifest.json", manifest)
    started = time.perf_counter()
    try:
        execute(args, run_dir, manifest)
        manifest["status"] = "succeeded"
        LOG.info("SUCCESS: %s", run_dir)
        return 0
    except Exception as error:
        manifest.update(status="failed", error_type=type(error).__name__, error=str(error))
        LOG.exception("Training failed; inspect %s", run_dir / "training.log")
        return 1
    finally:
        manifest["elapsed_seconds"] = time.perf_counter() - started
        write_json(run_dir / "run_manifest.json", manifest)
        for handler in handlers:
            LOG.removeHandler(handler)
            handler.close()
