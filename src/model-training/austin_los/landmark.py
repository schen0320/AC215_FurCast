"""Landmark datasets for target 2: P(adopted in (d, d+h] | still in the shelter at day d).

Label rule (shared by LightGBM training, landmark calibration plots and the evaluation sample):
  - at risk at d:            time > d (others are not part of landmark d)
  - 1 (adopted in window):   event == 1 and time <= d + h
  - 0 (not adopted):         competing exit in the window (event == 2, time <= d + h), or still in care at d + h
  - excluded (NaN):          censored with no event by d + h (event == 0, time <= d + h)

Excluding window-censored rows can bias the training labels (animals censored early are dropped, not
down-weighted). The evaluation metrics instead keep every at-risk animal and use IPCW, which gives those rows
weight 0 and re-weights the rest; replacing the exclusion with IPCW weights in training is a TODO.
"""
import numpy as np
import pandas as pd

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
