"""Score one selected Cox checkpoint on an already loaded split; never fit/load data.

The caller owns selection freeze, permission to open held-out data and the
once-only execution record. This module writes aggregates only, never raw rows
or individual predictions. It supports the original CauseSpecificCox and fixed
baseline models through their matrix ``predict_curves(X)`` interface.
"""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import warnings

import numpy as np
import pandas as pd

from los_cox import eval_metrics as em
from los_cox.scripts.cox_recalibration_eval import (
    _api_predictions, _check_curves, _clean, _dense, _exceed, _label_checks,
)
from los_cox.scripts.eval_served_median import decile_table, served_records
from los_cox.scripts.run_landmark_eval import landmark_subset
from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_deploy.scripts.predict_sample import DISPLAY_FEATURES


def _fingerprint(values):
    return hashlib.sha256(json.dumps(values, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _horizon_support(time, event, tau, G, G_minus):
    """Actual Brier IPCW weights, including censor-at-horizon tie convention."""
    exits = (event != 0) & (time <= tau)
    past = time > tau
    censor_at_horizon = (event == 0) & (time == tau)
    weights = np.zeros(len(time))
    weights[exits] = 1. / G_minus(time[exits])
    weights[past] = 1. / G(tau)
    weights[censor_at_horizon] = 1. / G_minus(tau)
    total, squares = float(weights.sum()), float(np.square(weights).sum())
    return {"n_at_risk": len(time), "n_positive_ipcw_weight": int((weights > 0).sum()),
            "n_censored_before_horizon": int(((event == 0) & (time < tau)).sum()),
            "n_observed_exit_by_horizon": int(exits.sum()), "n_observed_past_horizon": int(past.sum()),
            "weight_sum": total, "weight_max": float(weights.max()),
            "effective_weighted_rows": total**2/squares if squares else 0.,
            "note": "Kish diagnostic of Brier weights; weighted rows are not independent animals."}


def evaluate_cox_model(model, preprocessor, split, reference_train, out_dir, *, split_name="validation", prediction_sink=None):
    """Evaluate one matrix-interface Cox model at d=0/30, with no fitting or I/O reads.

    ``split`` and ``reference_train`` are already loaded Split objects. Both old
    and new Cox comparisons must receive the same original full-train reference.
    C-index uses its landmark labels; exceedance/Brier use the scored landmark's
    G/G-minus, retaining the existing validation metric definitions and G floor.
    ``split_name`` is metadata, not authorization to load test targets.
    Optional ``prediction_sink`` receives detached d0/d30 arrays in memory only,
    after successful evaluation/publication, for validation-pair diagnostics.
    """
    if split_name not in ("validation", "test"):
        raise ValueError("split_name must be validation or test")
    if prediction_sink is not None and (not isinstance(prediction_sink, dict) or
                                        any(k in prediction_sink for k in ("d0", "d30"))):
        raise ValueError("prediction_sink must be a dict without existing d0/d30 keys")
    out_dir = Path(out_dir).absolute()
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("use a fresh aggregate evaluation directory")
    _label_checks(split.labels, split_name)
    _label_checks(reference_train.labels, "reference train")
    if not np.array_equal(split.labels.matrix_row.to_numpy(), np.arange(len(split))):
        raise ValueError("scored matrix_row must be contiguous and in physical row order")
    ids_all = split.labels.episode_id.astype(str).to_numpy()
    if len(split.raw) != len(split) or not np.array_equal(split.raw.episode_id.astype(str).to_numpy(), ids_all):
        raise ValueError("raw features and scored labels must have exactly the same episode order")
    for column in ("episode_id", "animal_id"):
        if column in split.labels and column in reference_train.labels:
            if set(split.labels[column].astype(str)) & set(reference_train.labels[column].astype(str)):
                raise ValueError(f"reference train overlaps scored split on {column}")
    if list(preprocessor.feature_names_in_) != list(AAC_FEATURES):
        raise ValueError("preprocessor input order must be the exact AAC feature allowlist")
    names = list(preprocessor.get_feature_names_out())
    if names != list(split.feature_names):
        raise ValueError("preprocessor encoded feature order differs from the saved matrix")
    features = split.raw.loc[:, ["episode_id", *DISPLAY_FEATURES]].copy().set_index("episode_id", drop=False)
    raw = features.loc[:, AAC_FEATURES].where(features.loc[:, AAC_FEATURES].notna(), np.nan)
    transformed, saved = _dense(preprocessor.transform(raw)), np.asarray(split.X, float)
    if transformed.shape != saved.shape or not np.isfinite(saved).all() or not np.isfinite(transformed).all():
        raise ValueError("scored raw transform/matrix has invalid shape or nonfinite values")
    if not np.allclose(transformed, saved, rtol=1e-10, atol=1e-12):
        raise ValueError("scored raw transform differs from the saved matrix")
    curves = _check_curves(model.predict_curves(saved), len(split))
    metrics, tables, memory_predictions = {}, {}, {}
    for d in (0, 30):
        keep, lm = landmark_subset(split.labels, d)
        _, reference = landmark_subset(reference_train.labels, d)
        if lm.empty or reference.empty:
            raise ValueError(f"empty scored/reference risk set at landmark {d}")
        ids = lm.episode_id.astype(str).to_numpy()
        if not np.array_equal(ids, ids_all[keep]):
            raise ValueError("landmark operation changed episode order")
        time, event = lm.time.to_numpy(float), lm.event_type.to_numpy(int)
        local = tuple(x[keep] for x in curves)
        G, G_minus = em.censoring_km(time, event)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            pred = _api_predictions(served_records(features.loc[ids], d), preprocessor, model, ids, local, d)
            memory_predictions[f"d{d}"] = {k: pred[k].copy() for k in ("median", "bound", "inside", "beyond", "ranked")}
            finite = _exceed(time, event, pred["median"], pred["inside"], G)
            bounds = _exceed(time, event, pred["bound"], pred["beyond"], G)
            bounds.pop("absolute_error_from_half")
            bounds["note"] = "Lower bounds are not point medians; tiny subgroup IPCW estimates can exceed1."
            if pred["valid"].all():
                try:
                    concordance = {"status": "estimated", **em.c_index_ipcw(
                        time, event != 0, -pred["ranked"], reference.time.to_numpy(float),
                        reference.event_type.to_numpy(int) != 0, tau=90-d)}
                except ValueError as exc:
                    concordance = {"status": "not_estimable", "reason": str(exc)}
            else:
                concordance = {"status": "not_estimable", "reason": "invalid predictions retained; no row dropping"}
            with np.errstate(divide="ignore", invalid="ignore"):
                conditional = local[2][:, 90] / local[2][:, d]
            valid_survival = np.isfinite(conditional) & (conditional >= 0) & (conditional <= 1+1e-10)
            brier = ({"status": "estimated", "n": len(lm), "tau": 90-d,
                      "score": em.brier_still(time, event, conditional, 90-d, G, G_minus)}
                     if valid_survival.all() else {"status": "not_estimable", "n": len(lm), "tau": 90-d,
                                                  "n_invalid": int((~valid_survival).sum()),
                                                  "reason": "all-at-risk Brier withheld; no invalid row dropped"})
            support = _horizon_support(time, event, 90-d, G, G_minus)
            g_tau = float(G(90-d))
        metrics[f"d{d}"] = {"landmark_day": d, "tau": 90-d, "n_at_risk": len(lm),
                            "reference_train_n_at_risk": len(reference),
                            "n_finite_median": int(pred["inside"].sum()),
                            "n_lower_bound": int(pred["beyond"].sum()), "n_invalid": int((~pred["valid"]).sum()),
                            "all_served_outputs_valid": bool(pred["valid"].all()),
                            "all_ranked_predictions_finite": bool(np.isfinite(pred["ranked"]).all()),
                            "finite_median": finite, "lower_bound": bounds,
                            "median_of_predicted_medians": float(np.median(pred["median"][pred["inside"]])) if pred["inside"].any() else np.nan,
                            "c_index_any_exit_ranked_median": concordance,
                            "brier_conditional_still_to_day90": brier,
                            "horizon_effective_support": support, "censoring_G_tau": g_tau,
                            "api_matrix_product_parity": pred["api_matrix_product_parity"],
                            "warnings": sorted(set(str(w.message) for w in caught))}
        deciles = decile_table(pred["median"][pred["inside"]], time[pred["inside"]], event[pred["inside"]]) if pred["inside"].any() else []
        tables[f"deciles_d{d}.csv"] = pd.DataFrame(deciles, columns=["n", "median_pred_median", "min_pred", "max_pred", "km_median"])
    result = _clean({"status": "evaluated" if all(m["all_served_outputs_valid"] for m in metrics.values()) else "evaluated_with_invalid_predictions",
                     "split_name": split_name, "landmarks": [0, 30], "grid_max": 90, "g_floor": em.G_FLOOR,
                     "n": len(split), "reference_train_n": len(reference_train),
                     "episode_order_sha256": _fingerprint(ids_all.tolist()),
                     "feature_names_sha256": _fingerprint(names),
                     "alignment": {"episode_order_exact": True, "matrix_row_order_exact": True,
                                   "raw_feature_order_exact": True, "encoded_feature_order_exact": True,
                                   "raw_transform_saved_X_allclose": True, "rtol": 1e-10, "atol": 1e-12,
                                   "max_absolute_error": float(np.max(np.abs(transformed-saved)))},
                     "metrics": metrics, "individual_predictions_written": False,
                     "scope": "One supplied Cox checkpoint only; no loaders, network, fitting or model selection.",
                     "reference_policy": "C-index uses supplied original-full-train landmark; exceedance/Brier G uses scored landmark, unchanged from validation."})
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".cox-score-", dir=out_dir.parent))
    try:
        for name, table in tables.items():
            table.to_csv(stage/name, index=False)
        result["aggregate_hashes"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.glob("*.csv")}
        (stage/"metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
        if out_dir.exists() or out_dir.is_symlink():
            raise FileExistsError("output appeared during scoring")
        stage.rename(out_dir)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    if prediction_sink is not None:
        prediction_sink.update(memory_predictions)
    return result
