"""New temporal cohorts; historical v1 files and model code remain unchanged."""
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from los_cox_data.furcast_data import (
    AAC_FEATURES, NEW_ADOPTIONS, NEW_OTHER_EXITS, build_austin, local_times,
)
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor

INTAKES = 'pyqf-r2dc'
OUTCOMES = 'gsvs-ypi7'
# Explicitly reviewed quarantine, not an adoption/other-exit/censor mapping.
QUARANTINE_STATUSES = {'Unresolved File', 'Bite Quarantine (Home)'}
FIELDS = {
    INTAKES: ['animal_id', 'source_date', 'type', 'source_name', 'sex', 'primary_breed',
              'primary_color', 'intake_health_condition', 'date_of_birth'],
    OUTCOMES: ['animal_id', 'outcome_date', 'outcome_status', 'intake_date', 'days_in_shelter'],
}


class InsufficientData(ValueError):
    def __init__(self, message, *, details=None):
        super().__init__(message)
        self.details = details or {}


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def read_current(root):
    frames, audit, quarantine = {}, {}, set()
    for name, fields in FIELDS.items():
        rows = json.loads((Path(root) / f'{name}.json').read_text())
        if not isinstance(rows, list) or not rows:
            raise ValueError(f'{name}: expected nonempty records')
        frame = pd.DataFrame(rows)
        if not set(fields) <= set(frame):
            raise ValueError(f'{name}: missing columns {set(fields) - set(frame)}')
        if frame.animal_id.isna().any() or frame.animal_id.astype(str).str.strip().eq('').any():
            raise ValueError(f'{name}: missing animal_id')
        # Ignore transport timestamps and fields not consumed by preprocessing.
        frame = frame[fields].drop_duplicates().copy()
        duplicates_removed = len(rows) - len(frame)
        frame['animal_id'] = frame.animal_id.astype(str)
        status_counts, timeline_bad_count, duration_bad_count = {}, 0, 0
        if name == OUTCOMES:
            unknown = ~frame.outcome_status.isin(NEW_ADOPTIONS | NEW_OTHER_EXITS | QUARANTINE_STATUSES)
            if unknown.any():
                counts = frame.loc[unknown, 'outcome_status'].fillna('<missing>').value_counts().to_dict()
                raise ValueError(f'Unknown outcome status: review mapping before retraining: {counts}')
            isolated = frame.outcome_status.isin(QUARANTINE_STATUSES)
            status_counts = frame.loc[isolated, 'outcome_status'].value_counts().to_dict()
            quarantine.update(frame.loc[isolated, 'animal_id'])
            frame = frame.loc[~isolated].copy()
        date_fields = ['source_date'] if name == INTAKES else ['outcome_date', 'intake_date']
        for field in date_fields:
            _, bad = local_times(frame[field])
            if bad.any():
                raise ValueError(f'{name}: invalid/ambiguous Austin local {field}')
        if name == OUTCOMES:
            duration = pd.to_numeric(frame.days_in_shelter, errors='coerce')
            invalid_duration = duration.isna() | ~np.isfinite(duration) | duration.lt(0)
            duration_bad_count = int(invalid_duration.sum())
            quarantine.update(frame.loc[invalid_duration, 'animal_id'])
            start, _ = local_times(frame.intake_date)
            end, _ = local_times(frame.outcome_date)
            invalid_order = end.lt(start)
            timeline_bad_count = int(invalid_order.sum())
            quarantine.update(frame.loc[invalid_order, 'animal_id'])
        keys = ['animal_id', 'source_date'] if name == INTAKES else ['animal_id', 'intake_date']
        conflicts = frame.duplicated(keys, keep=False)
        quarantine.update(frame.loc[conflicts, 'animal_id'])
        frame = frame.sort_values(keys).reset_index(drop=True)
        frames[name] = frame
        audit[name] = {'source_rows': len(rows), 'rows_before_animal_quarantine': len(frame),
                       'duplicates_removed': duplicates_removed,
                       'missing': frame.isna().sum().to_dict(), 'quarantined_status_counts': status_counts,
                       'invalid_duration_rows': duration_bad_count, 'invalid_timeline_rows': timeline_bad_count,
                       'conflicting_episode_rows': int(conflicts.sum())}
    # Remove whole animal timelines from BOTH sources; an excluded outcome must
    # never turn into an apparently unresolved/censored intake.
    for name, frame in frames.items():
        keep = ~frame.animal_id.isin(quarantine)
        frames[name] = frame.loc[keep].reset_index(drop=True)
        audit[name]['rows_removed_by_animal_quarantine'] = int((~keep).sum())
        audit[name]['rows'] = int(keep.sum())
        if not keep.any():
            raise InsufficientData(f'{name}: no rows after quarantine')
    audit['quarantined_animals'] = len(quarantine)
    return frames, audit


def promotion_window(as_of, policy):
    """Select a fixed month from the source's available observation date."""
    now = pd.Timestamp(as_of)
    if now.tzinfo is None:
        raise ValueError('as_of requires a timezone')
    now = now.tz_convert('America/Chicago').normalize()
    # Freeze a calendar intake month and its observation cutoff. Advancing the
    # wall clock within this release cycle cannot silently change the cohort.
    batch = policy.get('batch_month')
    if batch:
        import re
        if not re.fullmatch(r'\d{4}-\d{2}', batch):
            raise ValueError('batch_month must be YYYY-MM')
        promotion_start = pd.Timestamp(batch + '-01', tz='America/Chicago')
    else:
        mature = now - pd.DateOffset(days=policy['followup_days'])
        promotion_start = (mature.replace(day=1) - pd.DateOffset(months=1)).normalize()
    promotion_end = promotion_start + pd.DateOffset(months=1)
    observation_end = promotion_end + pd.DateOffset(days=policy['followup_days'])
    return now, promotion_start, promotion_end, observation_end


def cohorts(frames, as_of, policy, historical_ids):
    """Each period is built as-of its own cutoff, including pairing/quarantine."""
    now, promotion_start, promotion_end, observation_end = promotion_window(as_of, policy)
    purpose = policy.get('evaluation_purpose', 'promotion')
    if purpose not in ('promotion', 'historical-replay'):
        raise ValueError('Unknown evaluation purpose')
    replay = purpose == 'historical-replay'
    if (not replay and promotion_start < pd.Timestamp(policy['promotion_not_before'])) or observation_end > now:
        raise InsufficientData('insufficient_evaluation_support: no mature independent promotion window')
    tune_end = promotion_start
    train_end = tune_end - pd.DateOffset(days=policy['validation_days'])
    now = observation_end
    # Only frozen episode IDs are read, never historical test targets/matrices.
    excluded = {line.split(':', 2)[1] for line in Path(historical_ids).read_text().splitlines()[1:] if line}
    intervals = [('train', None, train_end, train_end),
                 ('validation', train_end, tune_end, tune_end),
                 ('test', promotion_start, promotion_end, now)]
    labels, features, p99 = [], [], None
    support = {}
    audit = {'as_of': now.isoformat(), 'batch_id': promotion_start.strftime('%Y-%m'), 'windows': {}, 'historical_test_animals_excluded': len(excluded),
             'evaluation_purpose': purpose,
             'historical_test_policy': 'excluded from fitting; permitted for historical evaluation only' if replay else 'excluded from every split',
             'split_roles': {'train': 'fit', 'validation': 'tuning', 'test': 'HISTORICAL replay; not independent new evidence' if replay else 'NEW promotion cohort'},
             'censoring_limitation': 'Recent unmatched intakes treated as administratively censored under inherited p99 heuristic; not verified shelter inventory.'}
    for split, lower, upper, cutoff in intervals:
        y, x, report = build_austin(frames[INTAKES], frames[OUTCOMES], 'current', cutoff.isoformat())
        keep = y.prediction_time.lt(upper)
        if lower is not None:
            keep &= y.prediction_time.ge(lower)
        eligible = keep & y.cohort_eligible
        overlap = eligible & y.animal_id.isin(excluded)
        support[split] = {'eligible_window_rows': int(eligible.sum()),
                          'historical_test_overlap_rows': int(overlap.sum()),
                          'historical_test_rows_removed': 0 if replay and split == 'test' else int(overlap.sum())}
        if not (replay and split == 'test'):
            keep &= ~y.animal_id.isin(excluded)
        y = y.loc[keep & y.cohort_eligible].copy()
        if split == 'train':
            p99 = float(y.loc[y.event_cause.eq('adoption'), 'duration_days'].quantile(.99))
            if not np.isfinite(p99):
                raise InsufficientData('No training adoption events')
        bad = y.status.str.startswith('quarantine_') | y.status.eq('unresolved_before_reintake')
        missing = y.event_cause.eq('unresolved') & y.prediction_time.lt(cutoff - pd.Timedelta(p99, unit="D"))
        y = y.loc[~bad & ~missing].copy()
        support[split]['rows_after_quality_and_history_filters'] = len(y)
        observed = y.event_cause.isin(['adoption', 'other_exit'])
        y['event_type'] = np.where(observed, np.where(y.event_cause.eq('adoption'), 1, 2), 0)
        duration = (y.outcome_time.where(observed, cutoff) - y.prediction_time).dt.total_seconds() / 86400
        available = (cutoff - y.prediction_time).dt.total_seconds() / 86400
        y['time'] = np.minimum(np.maximum(duration, .5), available)
        y['censor_cutoff'] = cutoff.isoformat()
        y['split'] = split
        y = y.rename(columns={'event_cause': 'event_cause_snapshot', 'duration_days': 'duration_days_snapshot'})
        labels.append(y)
        features.append(x.loc[x.episode_id.isin(y.episode_id)])
        audit['windows'][split] = {'from': str(lower), 'to_exclusive': upper.isoformat(),
                                    'observed_until': cutoff.isoformat(), 'pairing': report['status_counts']}
    y = pd.concat(labels, ignore_index=True)
    crossing = y.groupby('animal_id').split.transform('nunique').gt(1)
    y = y.loc[~crossing].reset_index(drop=True)
    x = pd.concat(features, ignore_index=True).set_index('episode_id').loc[y.episode_id].reset_index()
    for split in ('train', 'validation', 'test'):
        part = y.loc[y.split.eq(split)]
        support[split].update(rows_after_animal_isolation=len(part),
                              event_counts={str(k): int(v) for k, v in part.event_type.value_counts().items()})
        if len(part) < policy.get('minimum_rows', 30) or not {1, 2} <= set(part.event_type):
            raise InsufficientData(
                f'{split}: missing rows or competing event causes '
                f'(rows={len(part)}, minimum_rows={policy.get("minimum_rows", 30)}, '
                f'event_counts={support[split]["event_counts"]})', details=support)
        if not part.time.gt(90).any():
            raise InsufficientData(f'{split}: no support beyond the served 90-day curve window')
        for d in (0, 30):
            risk = part.loc[part.time.gt(d)]
            if len(risk) < policy.get('minimum_landmark_rows', 20) or ((risk.event_type == 1) & (risk.time <= d + 30)).sum() < policy.get('minimum_adoptions', 5):
                raise InsufficientData(f'{split}: insufficient adoption support at d{d}')
            if not risk.time.gt(d + 30).any():
                raise InsufficientData(f'{split}: insufficient follow-up at d{d}')
    audit.update(train_adoption_p99=p99, cross_period_rows_removed=int(crossing.sum()), support=support,
                 split_counts=y.split.value_counts().to_dict())
    return x, y, audit


def effective_hash(x, y):
    # Excludes retrieval time, irrelevant rows, transport ordering and audit metadata.
    cols = ['episode_id', 'animal_id', 'split', 'event_type', 'time']
    return canonical_hash({'features': json.loads(x.sort_values('episode_id').to_json(orient='records')),
                           'labels': json.loads(y[cols].sort_values('episode_id').to_json(orient='records'))})


def export_bundle(x, y, root, audit):
    from los_cox_data.export_merged_competing import LABEL_COLUMNS
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    prep, matrices = fit_competing_preprocessor(x, y)
    x.to_csv(root / 'intake_features.csv', index=False)
    # build_combined requires this master table; only this run's new promotion rows occur here.
    y.to_csv(root / 'labels_and_splits.csv', index=False)
    for split, values in matrices.items():
        rows = y.loc[y.split.eq(split)].copy().reset_index(drop=True)
        rows['matrix_row'] = np.arange(len(rows))
        rows[LABEL_COLUMNS].to_csv(root / f'labels_{split}.csv', index=False)
        matrix = sparse.csr_matrix(values)
        if not np.isfinite(matrix.data).all():
            raise ValueError('Nonfinite processed input')
        sparse.save_npz(root / f'X_{split}.npz', matrix)
    joblib.dump(prep, root / 'train_fitted_preprocessor.joblib')
    (root / 'feature_names.json').write_text(json.dumps(prep.get_feature_names_out().tolist()))
    (root / 'audit.json').write_text(json.dumps(audit, indent=2))



def source_asof(raw, requested=None):
    """An old downloaded snapshot cannot acquire follow-up just as time passes."""
    from datetime import datetime, timezone
    manifest = json.loads((Path(raw) / 'manifest.json').read_text())
    if manifest.get('complete') is not True:
        raise ValueError('Complete source manifest required')
    retrieved = {table['dataset_id']: pd.Timestamp(table['retrieved_at']) for table in manifest['tables']}
    available = min(retrieved[INTAKES], retrieved[OUTCOMES], pd.Timestamp(datetime.now(timezone.utc)))
    stamp = pd.Timestamp(requested) if requested else available
    if stamp.tzinfo is None or stamp > pd.Timestamp(datetime.now(timezone.utc)):
        raise ValueError('Real as-of must be timezone-aware and not future')
    # The cohort builder normalizes to Austin midnight.
    if stamp.tz_convert('America/Chicago').normalize() > available.tz_convert('America/Chicago').normalize():
        raise ValueError('as-of exceeds source retrieval day; refresh the snapshot')
    return stamp.isoformat()
