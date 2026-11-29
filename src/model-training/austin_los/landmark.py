"""Landmark datasets for target 2: P(adopted in (d, d+h] | still in the shelter at day d).

Label rule (shared by LightGBM training, landmark calibration plots and the evaluation sample):
  - at risk at d:            time > d (others are not part of landmark d)
  - 1 (adopted in window):   event == 1 and time <= d + h
  - 0 (not adopted):         competing exit in the window (event == 2, time <= d + h), or still in care at d + h
  - excluded (NaN):          censored with no event by d + h (event == 0, time <= d + h)

The original complete-case training path remains available. Optional IPCW training gives window-censored
rows weight zero and re-weights the observed labels using the same censoring-KM convention as evaluation.
The marginal censoring estimate assumes independent censoring; weighting does not resolve source-identity
uncertainty or unverified administrative-censor labels.
"""
import warnings

import numpy as np
import pandas as pd

from los_cox import eval_metrics as em

EXTRA_FEATURES = ('landmark_day', 'age_at_landmark_days')


def landmark_labels(time, event, d, h):
    """Return (at_risk mask, label) where label is 1.0 / 0.0 / NaN (excluded or not at risk)."""
    time, event = np.asarray(time, dtype=float), np.asarray(event, dtype=int)
    at_risk = time > d
    in_window = time <= d + h
    label = np.full(len(time), np.nan)
    label[at_risk & in_window & (event == 1)] = 1.0
    label[at_risk & in_window & (event == 2)] = 0.0
    label[at_risk & ~in_window] = 0.0
    return at_risk, label


def landmark_features(split, d):
    """Preprocessed features plus landmark_day and age at the landmark (NaN when intake age is missing)."""
    age = pd.to_numeric(split.raw['age_days_approx'], errors='coerce').to_numpy(dtype=float)
    extra = np.column_stack([np.full(len(split), float(d)), age + d])
    return np.hstack([split.X, extra])


def stack_landmarks(split, landmarks, h):
    """Stack labeled landmark rows over `landmarks`. Returns (X, y, landmark_day, stats)."""
    blocks, labels, days, stats = [], [], [], {}
    time = split.labels.time.to_numpy(float)
    event = split.labels.event_type.to_numpy(int)
    for d in landmarks:
        at_risk, label = landmark_labels(time, event, d, h)
        keep = ~np.isnan(label)
        blocks.append(landmark_features(split, d)[keep])
        labels.append(label[keep])
        days.append(np.full(int(keep.sum()), d))
        n_pos = int(label[keep].sum())
        stats[f'd{d}'] = {'n_at_risk': int(at_risk.sum()), 'n': int(keep.sum()), 'n_excluded_censored': int((at_risk & ~keep).sum()),
                          'n_pos': n_pos, 'pos_rate': float(n_pos / keep.sum()) if keep.any() else float('nan')}
    return np.vstack(blocks), np.concatenate(labels), np.concatenate(days), stats


def landmark_ipcw_weights(time, event, d, h):
    """Full-row IPCW weights and diagnostics for one landmark, fitted on this split alone.

    At-risk times are shifted by d. Observed exits in (d, d+h] receive 1/G(T-), including competing exits;
    rows observed beyond d+h receive 1/G(h). Window-censored and not-at-risk rows receive zero. G uses the
    shared evaluation floor and exit-before-censor tie convention. Weights are not normalized or class
    balanced. Captured floor warnings are reported explicitly in the diagnostics. Effective sample size is
    the Kish weight diagnostic for these rows, not an estimate of independent animals or uncertainty.
    """
    time, event = np.asarray(time, dtype=float), np.asarray(event)
    if time.ndim != 1 or time.shape != event.shape:
        raise ValueError('time and event must be 1-D arrays of equal length')
    if not np.isfinite(time).all() or (time <= 0).any() or not np.isin(event, [0, 1, 2]).all():
        raise ValueError('times must be finite and positive; event must be 0, 1 or 2')
    if not np.isfinite(d) or d < 0 or not np.isfinite(h) or h <= 0:
        raise ValueError('landmark must be finite and nonnegative; horizon must be finite and positive')
    weights = np.zeros(len(time), dtype=float)
    at_risk = time > d
    floor_triggered = False
    if at_risk.any():
        shifted, causes = time[at_risk] - d, event[at_risk]
        G, G_minus = em.censoring_km(shifted, causes)
        local = np.zeros(len(shifted), dtype=float)
        exits = (causes != 0) & (shifted <= h)
        beyond = shifted > h
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always', UserWarning)
            if exits.any():
                local[exits] = 1.0 / G_minus(shifted[exits])
            if beyond.any():
                local[beyond] = 1.0 / G(h)
        floor_triggered = any('Censoring survival below' in str(w.message) for w in caught)
        weights[at_risk] = local
    weight_sum = float(weights.sum())
    squared_sum = float(np.square(weights).sum())
    return weights, {
        'ipcw_floor_triggered': floor_triggered,
        'ipcw_g_floor': em.G_FLOOR,
        'weight_max': float(weights.max()) if len(weights) else 0.0,
        'weight_sum': weight_sum,
        'effective_sample_size': weight_sum ** 2 / squared_sum if squared_sum else 0.0,
        'n_positive_weight': int((weights > 0).sum()),
    }


def stack_landmarks_ipcw(split, landmarks, h):
    """Stack the same labeled rows as stack_landmarks, adding IPCW weights and per-landmark diagnostics.

    Returns (X, y, landmark_day, sample_weight, stats). Calling this separately for train and validation
    keeps validation outcomes out of training-weight estimation.
    """
    landmarks = tuple(landmarks)
    X, y, days, stats = stack_landmarks(split, landmarks, h)
    time = split.labels.time.to_numpy(float)
    event = split.labels.event_type.to_numpy(int)
    blocks = []
    for d in landmarks:
        _, label = landmark_labels(time, event, d, h)
        weight, diagnostics = landmark_ipcw_weights(time, event, d, h)
        blocks.append(weight[~np.isnan(label)])
        stats[f'd{d}'].update(diagnostics)
    return X, y, days, np.concatenate(blocks), stats
