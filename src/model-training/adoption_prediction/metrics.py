"""Validation metrics and a separate classification threshold policy."""

import math

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)


def checked_scores(y, probability):
    y, probability = np.asarray(y), np.asarray(probability, dtype=float)
    if y.ndim != 1 or probability.shape != y.shape or not len(y):
        raise ValueError("Labels and probabilities must be nonempty, aligned 1-D arrays.")
    if set(np.unique(y)) != {0, 1}:
        raise ValueError("Evaluation requires both binary classes 0 and 1.")
    if not np.isfinite(probability).all() or not ((0 <= probability) & (probability <= 1)).all():
        raise ValueError("Probabilities must be finite and within [0, 1].")
    return y, probability


def ranking_metrics(y, probability, fraction, seed=215):
    y, probability = checked_scores(y, probability)
    if not 0 < fraction <= 1:
        raise ValueError("Review fraction must be within (0, 1].")
    k = max(1, math.ceil(len(y) * fraction))
    # Seeded tie-breaking avoids treating row order as predictive information.
    tie_break = np.random.default_rng(seed).random(len(y))
    order = np.lexsort((tie_break, -probability))
    hits = int(y[order[:k]].sum())
    return {"k": k, "hits": hits, "precision": hits / k, "recall": hits / int(y.sum())}


def evaluate(y, probability, threshold=0.5, seed=215):
    y, probability = checked_scores(y, probability)
    if not 0 <= threshold <= 1:
        raise ValueError("Classification threshold must be within [0, 1].")
    predicted = (probability >= threshold).astype(int)
    result = {
        "ap": float(average_precision_score(y, probability)),
        "roc_auc": float(roc_auc_score(y, probability)),
        "brier": float(brier_score_loss(y, probability)),
        "f1": float(f1_score(y, predicted, zero_division=0)),
        "precision": float(precision_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted, zero_division=0)),
        "threshold": float(threshold),
        "flagged_count": int(predicted.sum()),
        "flagged_fraction": float(predicted.mean()),
    }
    for fraction in (0.1, 0.2):
        ranking = ranking_metrics(y, probability, fraction, seed)
        result.update({f"{key}_at_{int(fraction * 100)}pct": value for key, value in ranking.items()})
    return result


def select_threshold(y, probability):
    y, probability = checked_scores(y, probability)
    precision, recall, thresholds = precision_recall_curve(y, probability)
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    # Prefer the highest threshold when several thresholds achieve the same F1.
    best = np.flatnonzero(np.isclose(f1, f1.max(), rtol=0, atol=1e-12))[-1]
    return float(thresholds[best])
