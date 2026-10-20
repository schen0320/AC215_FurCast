"""Business-facing conditional outputs derived from competing-risk curves."""
import numpy as np
import pandas as pd



def elapsed_days(prediction_time, intake_time):
    """Compute whole elapsed shelter days per episode, resetting at each intake."""
    prediction = pd.to_datetime(prediction_time, utc=True)
    intake = pd.to_datetime(intake_time, utc=True)
    elapsed = (prediction - intake).total_seconds() / 86400
    if np.ndim(elapsed) == 0:
        if elapsed < 0:
            raise ValueError('prediction_time cannot precede intake_time')
        return int(np.floor(elapsed))
    elapsed = np.asarray(elapsed, dtype=float)
    if (elapsed < 0).any():
        raise ValueError('prediction_time cannot precede intake_time')
    return np.floor(elapsed).astype(int)


def _validated_curves(cif_adopt, cif_other, grid_max):
    adopt = np.asarray(cif_adopt, dtype=float)
    other = np.asarray(cif_other, dtype=float)
    if adopt.ndim != 2 or other.shape != adopt.shape or adopt.shape[1] != grid_max + 1:
        raise ValueError(f'curves must have matching shape (n, {grid_max + 1})')
    if not np.isfinite(adopt).all() or not np.isfinite(other).all():
        raise ValueError('curves must contain only finite values')
    if (np.diff(adopt, axis=1) < -1e-9).any() or (np.diff(other, axis=1) < -1e-9).any():
        raise ValueError('cumulative incidence curves must be non-decreasing')
    survival = 1.0 - adopt - other
    if (adopt < -1e-9).any() or (other < -1e-9).any() or (survival < -1e-9).any():
        raise ValueError('curves must define valid competing-risk probabilities')
    return adopt, other, np.clip(survival, 0.0, 1.0)


def _days_vector(d, n):
    days = np.asarray(d)
    if days.ndim == 0:
        days = np.full(n, days.item())
    if days.shape != (n,) or not np.isfinite(days.astype(float)).all():
        raise ValueError('d must be a finite scalar or one value per curve')
    if not np.equal(days.astype(float), np.floor(days.astype(float))).all():
        raise ValueError('d must contain whole days')
    return days.astype(int)


def conditional_curves(cif_adopt, cif_other, d, h=30, eps=1e-6):
    """Return conditional adoption/other CIFs and survival from landmark d through d+h."""
    adopt = np.asarray(cif_adopt, dtype=float)
    grid_max = adopt.shape[1] - 1 if adopt.ndim == 2 else 90
    adopt, other, survival = _validated_curves(cif_adopt, cif_other, grid_max)
    days = _days_vector(d, len(adopt))
    if not isinstance(h, (int, np.integer)) or h < 0:
        raise ValueError('h must be a non-negative integer')
    if (days < 0).any() or (days + h > grid_max).any():
        raise ValueError(f'd + h must stay within the supported 0..{grid_max} day grid')
    offsets = np.arange(h + 1)
    indices = days[:, None] + offsets[None, :]
    denominator = survival[np.arange(len(adopt)), days]
    valid = denominator >= eps
    cond_adopt = np.full(indices.shape, np.nan)
    cond_other = np.full(indices.shape, np.nan)
    cond_survival = np.full(indices.shape, np.nan)
    rows = np.flatnonzero(valid)
    if rows.size:
        cols = indices[rows]
        landmark_days = days[rows]
        cond_adopt[rows] = (adopt[rows[:, None], cols] - adopt[rows, landmark_days, None]) / denominator[rows, None]
        cond_other[rows] = (other[rows[:, None], cols] - other[rows, landmark_days, None]) / denominator[rows, None]
        cond_survival[rows] = survival[rows[:, None], cols] / denominator[rows, None]
    return cond_adopt, cond_other, cond_survival


def product_outputs(cif_adopt, cif_other, d, h=30, grid_max=90) -> pd.DataFrame:
    """Summarize next-horizon risks and median remaining stay from a curve landmark."""
    adopt, other, survival = _validated_curves(cif_adopt, cif_other, grid_max)
    days = _days_vector(d, len(adopt))
    cond_adopt, cond_other, cond_survival = conditional_curves(adopt, other, days, h=h)
    denominator = survival[np.arange(len(adopt)), days]
    valid = denominator >= 1e-6
    remaining = np.full(len(adopt), np.nan, dtype=object)
    censored = np.zeros(len(adopt), dtype=bool)
    for row in np.flatnonzero(valid):
        tail = survival[row, days[row]:] / denominator[row]
        crossed = np.flatnonzero(tail <= 0.5)
        if crossed.size:
            remaining[row] = int(crossed[0])
        else:
            remaining[row] = f'({grid_max - days[row]})+'
            censored[row] = True
    return pd.DataFrame({
        'p_adopt_next30': cond_adopt[:, -1],
        'p_other_next30': cond_other[:, -1],
        'p_still_next30': cond_survival[:, -1],
        'median_remaining': remaining,
        'remaining_censored': censored,
    })


def assign_tier(p_still, d, quantiles, d_min, d_max) -> np.ndarray:
    """Assign deterministic descending-risk tiers, with explicit new/long-stay groups."""
    risk = np.asarray(p_still, dtype=float)
    days = _days_vector(d, len(risk))
    q = np.asarray(quantiles, dtype=float)
    if q.shape != (2,) or not (0 < q[0] < q[1] < 1):
        raise ValueError('quantiles must be two increasing values between 0 and 1')
    if d_min < 0 or d_max < d_min:
        raise ValueError('require 0 <= d_min <= d_max')
    tiers = np.full(len(risk), 'soon', dtype=object)
    tiers[days < d_min] = 'new'
    tiers[days > d_max] = 'long_stay'
    eligible = np.flatnonzero((days >= d_min) & (days <= d_max))
    ordered = eligible[np.argsort(-np.nan_to_num(risk[eligible], nan=-np.inf), kind='stable')]
    n_attention = int(np.floor(len(ordered) * q[0] + 0.5))
    n_moderate = int(np.floor(len(ordered) * (q[1] - q[0]) + 0.5))
    tiers[ordered[:n_attention]] = 'attention'
    tiers[ordered[n_attention:n_attention + n_moderate]] = 'moderate'
    return tiers