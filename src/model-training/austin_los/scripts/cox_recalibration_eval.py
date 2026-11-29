"""Local frozen-validation evaluation only; never fits or scores a test split.

``evaluate_pair`` accepts duck-typed fixed-coefficient curve models. All input
and prediction records stay in its fresh local output directory. Finite-median
subgroup metrics are explicitly separate from all-at-risk Brier/concordance.
"""
from pathlib import Path
import hashlib
import json
import re
import shutil
import tempfile
import warnings

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import spearmanr

from los_cox import eval_metrics as em
from los_cox.data import load_splits
from los_cox.product_outputs import product_outputs
from los_cox.scripts.eval_served_median import (decile_table, ipcw_exceed_rate,
                                               served_records, unpack)
from los_cox.scripts.run_landmark_eval import landmark_subset
from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_deploy.product_outputs import prediction_outputs
from los_cox_deploy.scripts.predict_sample import load_validation_features, predict_animals

LANDMARKS = (0, 30)


def _dense(value):
    return np.asarray(value.toarray() if sparse.issparse(value) else value, dtype=float)


def _clean(value):
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, np.generic):
        return _clean(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _label_checks(labels, name):
    required = {"episode_id", "time", "event_type"}
    if not required <= set(labels.columns) or not len(labels):
        raise ValueError(f"{name}: nonempty labels with {sorted(required)} required")
    if labels.episode_id.isna().any() or labels.episode_id.duplicated().any():
        raise ValueError(f"{name}: episode IDs must be nonmissing and unique")
    time = labels.time.to_numpy(float)
    event = labels.event_type.to_numpy(float)
    if not np.isfinite(time).all() or (time <= 0).any() or not np.isin(event, [0, 1, 2]).all():
        raise ValueError(f"{name}: invalid time or event code")


def _check_curves(curves, n):
    values = tuple(np.asarray(x, float) for x in curves)
    if len(values) != 3 or any(x.shape != (n, len(em.GRID)) for x in values):
        raise ValueError("model must return three curves on the unchanged 0..90 grid")
    if any(not np.isfinite(x).all() or (x < -1e-9).any() or (x > 1+1e-9).any() for x in values):
        raise ValueError("curve values must be finite probabilities; no invalid row is discarded")
    if (np.diff(values[0], axis=1) < -1e-9).any() or (np.diff(values[1], axis=1) < -1e-9).any():
        raise ValueError("CIF must not decrease")
    if (np.diff(values[2], axis=1) > 1e-9).any():
        raise ValueError("survival must not increase")
    if not np.allclose(sum(values), 1., rtol=0., atol=1e-10):
        raise ValueError("CIF1+CIF2+survival must equal one")
    return values


def _api_predictions(inputs, preprocessor, model, ids, curves, d):
    """Compare real API conversion with saved-matrix conversion, retaining invalid rows."""
    adopt, other, _ = curves
    raw_product = product_outputs(adopt, other, np.full(len(ids), d), h=30, grid_max=90)
    valid = np.isfinite(raw_product.p_adopt_next30.to_numpy(float))
    median = np.full(len(ids), np.nan)
    bound = np.full(len(ids), np.nan)
    probabilities = np.full(len(ids), np.nan)
    errors = np.full(len(ids), "", dtype=object)
    positions = np.flatnonzero(valid)
    if len(positions):
        actual = predict_animals([inputs[i] for i in positions], preprocessor, model)
        expected = prediction_outputs(ids[valid], adopt[valid], other[valid], np.full(len(positions), d))
        if len(actual) != len(expected) or len(actual) != len(positions):
            raise AssertionError("API prediction count changed")
        for a, b in zip(actual, expected):
            if a.episode_id != b.episode_id or a.days_in_shelter != b.days_in_shelter:
                raise AssertionError("API episode/day alignment differs from matrix conversion")
            if a.remaining_stay.model_dump() != b.remaining_stay.model_dump():
                raise AssertionError("API median/bound differs from saved-matrix conversion")
            if not np.isclose(a.p_adopt_next30, b.p_adopt_next30, rtol=1e-10, atol=1e-12):
                raise AssertionError("API adoption probability differs from matrix conversion")
        median[valid], bound[valid] = unpack(actual)
        probabilities[valid] = [p.p_adopt_next30 for p in actual]
    # Do not silently omit invalid API rows: check its actual rejection and
    # retain the row, null prediction and explicit error in the CSV/metrics.
    for i in np.flatnonzero(~valid):
        try:
            predict_animals([inputs[i]], preprocessor, model)
        except ValueError as exc:
            errors[i] = f"{type(exc).__name__}: {exc}"
        else:
            raise AssertionError("API accepted a row rejected by saved-matrix conversion")
    inside, beyond = np.isfinite(median), np.isfinite(bound)
    state_valid = valid & (inside ^ beyond) & np.isfinite(probabilities)
    state_valid &= (~inside | ((median >= 0) & (median <= 90-d)))
    state_valid &= (~beyond | (bound == 90-d))
    if not np.array_equal(state_valid, valid):
        raise AssertionError("API returned an invalid median/bound state")
    ranked = np.where(inside, median, bound)
    return {"median": median, "bound": bound, "ranked": ranked, "inside": inside,
            "beyond": beyond, "valid": valid, "probability": probabilities, "errors": errors,
            "api_matrix_product_parity": True}


def _exceed(time, event, threshold, mask, G):
    rate = ipcw_exceed_rate(time, event, threshold, mask, G)
    return {"n": int(mask.sum()), "exceed_rate": rate,
            "absolute_error_from_half": abs(rate-.5) if np.isfinite(rate) else np.nan}


def evaluate_pair(models, preprocessor, data_dir, out_dir, reference_train_labels):
    """Evaluate both arms at d=0/30; out_dir must not exist.

    The same supplied train landmark labels estimate C-index censoring for both
    arms. Validation landmark G/G-minus (original G_FLOOR) estimates exceedance
    and all-at-risk conditional-survival Brier. Nothing is fitted or persisted
    outside the requested output directory; no network materializer is called.
    """
    if len(models) != 2 or any(not re.fullmatch(r"[A-Za-z0-9_-]+", k) for k in models):
        raise ValueError("exactly two safely named model arms are required")
    data_dir, out_dir = Path(data_dir).resolve(), Path(out_dir).absolute()
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("evaluation output must be a fresh directory")
    if out_dir.resolve() == data_dir or out_dir.resolve().is_relative_to(data_dir):
        raise ValueError("evaluation output cannot modify the input dataset tree")
    _, val, test = load_splits(data_dir, include_test=False)
    if test is not None:
        raise AssertionError("test split unexpectedly loaded")
    _label_checks(val.labels, "validation")
    reference = reference_train_labels.copy(deep=True)
    _label_checks(reference, "reference train")
    for column in ("episode_id", "animal_id"):
        if column in reference and column in val.labels:
            if set(reference[column].astype(str)) & set(val.labels[column].astype(str)):
                raise ValueError(f"reference train overlaps validation on {column}")

    physical = pd.read_csv(data_dir / "labels_validation.csv", dtype={"episode_id": str}, keep_default_na=False)
    if not np.array_equal(physical.matrix_row.to_numpy(), np.arange(len(physical))):
        raise ValueError("physical validation label order must already match matrix_row")
    ids_all = val.labels.episode_id.astype(str).to_numpy()
    if not np.array_equal(physical.episode_id.to_numpy(), ids_all):
        raise ValueError("loader label order differs from frozen physical labels")
    features = load_validation_features(data_dir).set_index("episode_id", drop=False)
    if not np.array_equal(features.episode_id.astype(str).to_numpy(), ids_all):
        raise ValueError("validation raw features are not in exact saved-matrix row order")
    for column in ("time", "event_type", "matrix_row"):
        if not np.array_equal(features[column].to_numpy(), val.labels[column].to_numpy()):
            raise ValueError(f"raw feature join changed validation {column}")
    if list(preprocessor.feature_names_in_) != list(AAC_FEATURES):
        raise ValueError("preprocessor raw feature order is not the exact AAC allowlist")
    if list(preprocessor.get_feature_names_out()) != list(val.feature_names):
        raise ValueError("preprocessor transformed feature order differs from saved feature_names")
    raw = features.loc[:, AAC_FEATURES].where(features.loc[:, AAC_FEATURES].notna(), np.nan)
    transformed = _dense(preprocessor.transform(raw))
    if transformed.shape != val.X.shape or not np.isfinite(transformed).all():
        raise ValueError("transformed validation features have invalid shape/values")
    if not np.allclose(transformed, val.X, rtol=1e-10, atol=1e-12):
        raise AssertionError("real raw-feature transform differs from saved validation matrix")
    max_error = float(np.max(np.abs(transformed-val.X)))
    curves = {name: _check_curves(model.predict_curves(val.X), len(val)) for name, model in models.items()}
    files, metrics = {}, {}
    for d in LANDMARKS:
        keep, lm = landmark_subset(val.labels, d)
        _, train_lm = landmark_subset(reference, d)
        if lm.empty or train_lm.empty:
            raise ValueError(f"landmark {d} has no validation/reference at-risk rows")
        ids = lm.episode_id.astype(str).to_numpy()
        if not np.array_equal(ids, ids_all[keep]):
            raise AssertionError("landmark selection changed row order")
        time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
        G, G_minus = em.censoring_km(time, event)
        inputs = served_records(features.loc[ids], d)
        arm_predictions, arms = {}, {}
        prediction_frames = []
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            g_tau = float(G(90-d))
            for name, model in models.items():
                local_curves = tuple(x[keep] for x in curves[name])
                pred = _api_predictions(inputs, preprocessor, model, ids, local_curves, d)
                arm_predictions[name] = pred
                finite = _exceed(time, event, pred["median"], pred["inside"], G)
                bound = _exceed(time, event, pred["bound"], pred["beyond"], G)
                if pred["valid"].all():
                    try:
                        concordance = {"status": "estimated", **em.c_index_ipcw(
                            time, event != 0, -pred["ranked"], train_lm.time.to_numpy(float),
                            train_lm.event_type.to_numpy(int) != 0, tau=90-d)}
                    except ValueError as exc:
                        concordance = {"status": "not_estimable", "reason": str(exc)}
                else:
                    concordance = {"status": "not_estimable", "reason": "invalid prediction rows retained; no full-risk-set row dropping"}
                survival = local_curves[2]
                with np.errstate(divide="ignore", invalid="ignore"):
                    conditional = survival[:, 90] / survival[:, d]
                conditional_valid = np.isfinite(conditional) & (conditional >= 0) & (conditional <= 1+1e-10)
                brier = ({"status": "estimated", "n": len(ids), "tau": 90-d,
                          "score": em.brier_still(time, event, conditional, 90-d, G, G_minus)}
                         if conditional_valid.all() else
                         {"status": "not_estimable", "n": len(ids), "tau": 90-d,
                          "n_invalid_conditional_survival": int((~conditional_valid).sum()),
                          "reason": "all-at-risk Brier withheld; no invalid row dropped"})
                arms[name] = {"n": len(ids), "n_finite_median": int(pred["inside"].sum()),
                              "n_lower_bound": int(pred["beyond"].sum()), "n_invalid": int((~pred["valid"]).sum()),
                              "all_served_outputs_valid": bool(pred["valid"].all()),
                              "all_ranked_predictions_finite": bool(np.isfinite(pred["ranked"]).all()),
                              "finite_median": finite, "lower_bound": bound,
                              "median_of_predicted_medians": float(np.median(pred["median"][pred["inside"]])) if pred["inside"].any() else np.nan,
                              "median_of_ranked_predictions": float(np.median(pred["ranked"])) if pred["valid"].all() else np.nan,
                              "c_index_any_exit_ranked_median": concordance,
                              "brier_conditional_still_to_day90": brier,
                              "api_matrix_product_parity": pred["api_matrix_product_parity"]}
                deciles = decile_table(pred["median"][pred["inside"]], time[pred["inside"]], event[pred["inside"]]) if pred["inside"].any() else []
                files[f"deciles_{name}_d{d}.csv"] = pd.DataFrame(deciles, columns=["n", "median_pred_median", "min_pred", "max_pred", "km_median"])
                records = pd.DataFrame([request.model_dump() for request in inputs])
                records["arm"], records["matrix_row"] = name, lm.matrix_row.to_numpy()
                records["observed_remaining_time"], records["event_type"] = time, event
                for column, value in {"predicted_median": pred["median"], "lower_bound": pred["bound"],
                                      "ranked_prediction": pred["ranked"], "p_adopt_next30": pred["probability"],
                                      "conditional_survival_day90": conditional,
                                      "prediction_valid": pred["valid"], "api_error": pred["errors"]}.items():
                    records[column] = value
                prediction_frames.append(records)
            names = list(models)
            common = np.logical_and.reduce([arm_predictions[k]["inside"] for k in names])
            common_metrics = {"n": int(common.sum()), "arms": {
                name: _exceed(time, event, arm_predictions[name]["median"], common, G) for name in names}}
            if all(arm_predictions[k]["valid"].all() for k in names):
                correlation = spearmanr(*(arm_predictions[k]["ranked"] for k in names))
                rho = float(correlation.statistic)
                spearman = {"status": "estimated" if np.isfinite(rho) else "constant_or_undefined_ranking", "n": len(ids), "rho": rho}
            else:
                spearman = {"status": "not_estimable_invalid_rows_retained", "n": len(ids), "rho": np.nan}
        metrics[f"d{d}"] = {"landmark_day": d, "tau": 90-d, "n_at_risk": len(ids),
                            "reference_train_n_at_risk": len(train_lm), "censoring_G_tau": g_tau,
                            "arms": arms, "common_finite": common_metrics, "rank_spearman": spearman,
                            "warnings": sorted(set(str(w.message) for w in caught))}
        files[f"predictions_d{d}.csv"] = pd.concat(prediction_frames, ignore_index=True)

    result = _clean({"status": "evaluated" if all(a["all_served_outputs_valid"] for m in metrics.values() for a in m["arms"].values()) else "evaluated_with_invalid_predictions",
                     "landmarks": list(LANDMARKS), "grid_max": 90, "arms": list(models), "g_floor": em.G_FLOOR,
                     "scope": "Frozen validation only; no fitting, test target loading, materialization or network call",
                     "test_split_loaded": False, "shared_raw_feature_table_loaded": True,
                     "validation_alignment": {"n": len(val), "physical_label_order_exact": True,
                                              "matrix_row_order_exact": True, "raw_feature_order": list(AAC_FEATURES),
                                              "transformed_feature_order_exact": True, "n_features": val.X.shape[1],
                                              "raw_transform_saved_X_allclose": True, "rtol": 1e-10, "atol": 1e-12,
                                              "max_absolute_error": max_error},
                     "reference_train_n": len(reference), "metrics": metrics,
                     "files": list(files), "prediction_records_local_only": True,
                     "metric_notes": {"exceed": "Finite medians and lower bounds use separately named subsets; calibration target for finite medians is0.5.",
                                      "concordance": "All at-risk animals ranked by median, or bound if beyondwindow; both arms use the same supplied trainlandmark reference.",
                                      "brier": "All at-risk S(90)/S(d), tau90-d, common validationlandmark G/G-minus and unchanged Gfloor; invalidrows are never silently dropped.",
                                      "common_finite": "Intersection of the two finite-median subsets, same IDs/order and same validation G.",
                                      "health": "Evaluation doesnotcall anHTTP prediction service."}})
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".recal-eval-", dir=out_dir.parent))
    try:
        for name, frame in files.items():
            frame.to_csv(stage / name, index=False)
        (stage / "metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
        result["output_hashes"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.glob("*.csv")}
        (stage / "metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
        if out_dir.exists() or out_dir.is_symlink():
            raise FileExistsError("evaluation output appeared during computation")
        stage.rename(out_dir)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return result
