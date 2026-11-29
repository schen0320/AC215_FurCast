"""Event-time as-of cohorts for an offline, fixed-representation Cox experiment.

These helpers never fit a model or recover a hidden future event from a snapshot.
They preserve indices so callers can select the paired feature-matrix positions.
Original snapshot columns remain immutable trace data; callers must remove them
from the labels passed to fitting/evaluation helpers that do not need them.
Event-date reconstruction cannot establish historical database ingestion time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


LOCAL_TZ = 'America/Chicago'
MIN_TIME_DAYS = 0.5
DEFAULT_PLAN = {
    'inner_fit_asof': '2025-08-01T00:00:00-05:00',
    'main_fit_asof': '2025-10-01T00:00:00-05:00',
    'calibration_asof': '2026-01-01T00:00:00-06:00',
}
REQUIRED_LABELS = {'event_type', 'time', 'prediction_time', 'censor_cutoff',
                   'duration_days_snapshot'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _aware_timestamp(value, name):
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must be a valid timezone-aware timestamp') from exc
    _require(not pd.isna(stamp) and stamp.tzinfo is not None and stamp.utcoffset() is not None,
             f'{name} must be a valid timezone-aware timestamp')
    return stamp.tz_convert('UTC')


def _timestamps(series, name):
    # Explicitly reject naive timestamps: pd.to_datetime(utc=True) alone would
    # silently assume UTC, changing Austin's calendar boundary and DST duration.
    for value in series.unique():
        _aware_timestamp(value, name)
    try:
        return pd.to_datetime(series, utc=True, errors='raise')
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must contain valid timezone-aware timestamps') from exc


def _numeric(series, name, *, positive=False):
    values = pd.to_numeric(series, errors='coerce').astype(float)
    _require(np.isfinite(values.to_numpy()).all(), f'{name} must be finite numeric values')
    if positive:
        _require(values.gt(0).all(), f'{name} must be positive')
    return values


def recensor_asof(labels, cutoff):
    """Return (new labels, aggregate stats), retaining intakes strictly before C.

    For each retained row, effective C is min(requested cutoff, original source
    censor_cutoff). Original event 0 always remains 0, and its snapshot duration
    and cause are never parsed/used. Its observed time can only shorten.

    For original events 1/2 only, the finite nonnegative *actual* snapshot duration
    locates the event before applying the 0.5-day modeling floor. Events after
    effective C become censored. Every new time is capped by actual available
    follow-up, so a boundary row may legitimately have time < 0.5 days. A real
    zero-duration observed event gets the same capped floor, never time zero.

    The input and its index are preserved; only event_type/time/censor_cutoff in
    the returned copy are replaced. Snapshot trace columns are not relabeled.
    """
    _require(isinstance(labels, pd.DataFrame), 'labels must be a DataFrame')
    _require(REQUIRED_LABELS.issubset(labels.columns),
             f'Missing label columns: {sorted(REQUIRED_LABELS - set(labels.columns))}')
    requested = _aware_timestamp(cutoff, 'cutoff')
    starts_all = _timestamps(labels['prediction_time'], 'prediction_time')
    retain = starts_all.lt(requested)
    out = labels.loc[retain].copy(deep=True)
    starts = starts_all.loc[retain]
    source_cutoffs = _timestamps(out['censor_cutoff'], 'censor_cutoff')
    effective = source_cutoffs.where(source_cutoffs.lt(requested), requested)
    available = (effective - starts).dt.total_seconds() / 86400.0
    _require(np.isfinite(available.to_numpy()).all() and available.gt(0).all(),
             'Retained intakes must precede their effective source/as-of cutoff')
    old_time = _numeric(out['time'], 'time', positive=True)
    _require(not pd.api.types.is_bool_dtype(out['event_type']), 'event_type must be 0, 1 or 2')
    old_event = _numeric(out['event_type'], 'event_type')
    _require(old_event.isin([0, 1, 2]).all(), 'event_type must be 0, 1 or 2')
    original_observed = old_event.ne(0)
    observed_duration = _numeric(out.loc[original_observed, 'duration_days_snapshot'],
                                 'Observed event duration_days_snapshot')
    _require(observed_duration.ge(0).all(), 'Observed event duration_days_snapshot must be nonnegative')
    # Importantly, no duration conversion occurs for original event_type == 0.
    try:
        actual_end = starts.loc[original_observed] + pd.to_timedelta(observed_duration, unit='D')
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Observed event duration_days_snapshot cannot form a valid event timestamp') from exc
    _require(actual_end.notna().all(), 'Observed event timestamp must be finite')
    _require(actual_end.le(source_cutoffs.loc[original_observed]).all(),
             'Original observed event occurs after its source censor_cutoff')
    observed_by_cutoff = pd.Series(False, index=out.index)
    observed_by_cutoff.loc[original_observed] = actual_end.le(effective.loc[original_observed])

    new_event = old_event.where(observed_by_cutoff, 0).astype('int64')
    new_time = available.copy()
    original_censored = ~original_observed
    # Preserve a possible earlier loss-to-follow-up endpoint; never extend it.
    new_time.loc[original_censored] = np.minimum(old_time.loc[original_censored],
                                                available.loc[original_censored])
    kept_duration = observed_duration.loc[observed_by_cutoff.loc[original_observed]]
    floored_duration = kept_duration.clip(lower=MIN_TIME_DAYS)
    new_time.loc[observed_by_cutoff] = np.minimum(floored_duration,
                                                available.loc[observed_by_cutoff])
    _require(np.isfinite(new_time.to_numpy()).all() and new_time.gt(0).all(),
             'Recensored times must be finite and positive')
    _require(new_time.le(available).all(), 'Recensored time exceeds available follow-up')
    _require(new_event.loc[original_censored].eq(0).all(), 'An original censored row became observed')
    out['event_type'] = new_event
    out['time'] = new_time
    out['censor_cutoff'] = effective.dt.tz_convert(LOCAL_TZ).map(lambda value: value.isoformat())
    stats = {
        'status': 'event_time_asof_recensoring_complete',
        'requested_cutoff': requested.tz_convert(LOCAL_TZ).isoformat(),
        'effective_cutoffs': sorted(out['censor_cutoff'].unique().tolist()),
        'input_rows': len(labels), 'retained_rows': len(out),
        'excluded_intake_at_or_after_requested_cutoff': int((~retain).sum()),
        'original_observed_retained': int(original_observed.sum()),
        'original_censored_retained': int(original_censored.sum()),
        'observed_events_known_by_cutoff': int(observed_by_cutoff.sum()),
        'observed_events_recensored_after_cutoff': int((original_observed & ~observed_by_cutoff).sum()),
        'original_censored_remaining_censored': int(original_censored.sum()),
        'original_censored_time_shortened': int((original_censored & new_time.lt(old_time)).sum()),
        'rows_source_cutoff_earlier_than_requested': int(source_cutoffs.lt(requested).sum()),
        'known_event_floor_capped_by_followup': int(floored_duration.gt(available.loc[observed_by_cutoff]).sum()),
        'known_events_actual_duration_below_half_day': int(kept_duration.lt(MIN_TIME_DAYS).sum()),
        'output_times_below_half_day': int(new_time.lt(MIN_TIME_DAYS).sum()),
        'original_censored_snapshot_duration_and_cause_used': False,
        'snapshot_columns_preserved_as_original_trace_only': True,
        'index_preserved_for_feature_alignment': True,
        'historical_ingestion_availability_established': False,
    }
    return out, stats


def select_period(labels, start=None, end=None):
    """Copy intake rows in [start, end), with optional open boundaries; keep index."""
    _require(isinstance(labels, pd.DataFrame) and 'prediction_time' in labels,
             'labels must contain prediction_time')
    starts = _timestamps(labels['prediction_time'], 'prediction_time')
    lower = _aware_timestamp(start, 'period start') if start is not None else None
    upper = _aware_timestamp(end, 'period end') if end is not None else None
    _require(lower is None or upper is None or lower < upper, 'Period start must precede end')
    keep = pd.Series(True, index=labels.index)
    if lower is not None:
        keep &= starts.ge(lower)
    if upper is not None:
        keep &= starts.lt(upper)
    return labels.loc[keep].copy(deep=True)


def _animal_keys(labels, context):
    _require(isinstance(labels, pd.DataFrame) and 'animal_id' in labels,
             f'{context} must contain animal_id')
    raw = labels['animal_id']
    _require(raw.notna().all(), f'{context}: animal_id must be nonmissing')
    keys = raw.astype(str)
    _require(~keys.str.fullmatch(r'\s*').any(), f'{context}: animal_id must be nonempty')
    return keys


def animal_disjoint_calibration(calibration, fit):
    """Exclude calibration animals already seen in fit, without editing fit.

    Fit membership is never chosen retrospectively using calibration outcomes or
    later admissions. Repeat calibration episodes of an otherwise eligible animal
    are kept; uncertainty should be clustered by animal, not by episode.
    Raw IDs are compared as opaque strings without trimming or prefix conversion.
    """
    fit_ids = set(_animal_keys(fit, 'fit'))
    keys = _animal_keys(calibration, 'calibration')
    seen = keys.isin(fit_ids)
    out = calibration.loc[~seen].copy(deep=True)
    return out, {
        'input_calibration_rows': len(calibration), 'retained_calibration_rows': len(out),
        'excluded_calibration_rows_seen_in_fit': int(seen.sum()),
        'excluded_calibration_animals_seen_in_fit': int(keys.loc[seen].nunique()),
        'retained_calibration_animals': int(keys.loc[~seen].nunique()),
        'fit_rows_unchanged': True, 'fit_animals': len(fit_ids),
        'repeat_intakes_not_deduplicated_by_animal': True,
        'identity_rule': 'Exact opaque source animal_id; no new cross-system identity proof.',
    }
