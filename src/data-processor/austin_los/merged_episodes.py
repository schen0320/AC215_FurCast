"""Conservative MS3 episode candidates; identity review gates legacy training.

These functions neither train models nor assume that an unmatched animal is
still in care. Crosswalk status is a caller-supplied review decision, not an
identity match inferred from names, locations, or similarities between IDs.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from los_cox_data.furcast_data import (
    AAC_FEATURES, MIN_TIME_DAYS, OLD_EXITS, TZ, build_austin, local_times,
)


_SOURCES = {'legacy': 'austin_legacy', 'austin_legacy': 'austin_legacy',
            'current': 'austin_current', 'austin_current': 'austin_current'}
_COMMON_TYPES = {'Stray', 'Owner Surrender', 'Abandoned', 'Wildlife'}
_COMMON_CONDITIONS = {'Normal', 'Injured', 'Sick', 'Neonate'}
_CONDITION_ALIASES = {'Neonatal': 'Neonate', 'NEONATAL': 'Neonate'}
_SEX = {'Intact Male': 'Male', 'Neutered Male': 'Male', 'Male': 'Male',
        'Intact Female': 'Female', 'Spayed Female': 'Female', 'Female': 'Female',
        'Unknown': 'Unknown'}
_MISSING = {'', '__MISSING__', 'NULL', 'null', 'None', 'nan', '<NA>'}


def _require(frame, columns):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f'Missing columns: {sorted(missing)}')


def _text(value):
    return '' if pd.isna(value) else str(value).strip()


def harmonize_features(features, source):
    """Return only episode_id + eight intake features, with explicit mappings.

    Breed/color archive fields may contain composites while current fields are
    primary values. They deliberately retain their source vocabulary instead
    of inventing an equivalent breed/color taxonomy. Original values belong in
    separately persisted provenance; none become extra matrix inputs here.
    """
    if source not in _SOURCES:
        raise ValueError('source must identify legacy or current Austin data')
    source = _SOURCES[source]
    _require(features, ['episode_id', *AAC_FEATURES])
    unexpected = set(features.columns) - {'episode_id', *AAC_FEATURES}
    if unexpected:
        raise ValueError(f'Unexpected feature columns: {sorted(unexpected)}')
    if features.episode_id.isna().any() or features.episode_id.duplicated().any():
        raise ValueError('Feature episode IDs must be present and unique')
    result = features[['episode_id', *AAC_FEATURES]].copy()
    mapping_counts, retained_counts = {}, {}
    for column in [c for c in AAC_FEATURES if c not in ('age_days_approx', 'intake_month')]:
        changed, retained = Counter(), Counter()

        def normalize(value):
            raw = _text(value)
            if raw in _MISSING:
                mapped = '__MISSING__'
            elif column == 'species':
                mapped = {'Kitten': 'Cat', 'Puppy': 'Dog'}.get(raw, raw)
                if mapped not in {'Cat', 'Dog'}:
                    mapped = f'{source}::{raw}'
            elif column == 'sex_at_intake':
                mapped = _SEX.get(raw, f'{source}::{raw}')
            elif column == 'intake_type' and raw in _COMMON_TYPES:
                mapped = raw
            elif column == 'intake_condition':
                mapped = _CONDITION_ALIASES.get(raw, raw)
                if mapped not in _COMMON_CONDITIONS:
                    mapped = f'{source}::{raw}'
            else:
                mapped = f'{source}::{raw}'
            if mapped != raw:
                changed[(raw, mapped)] += 1
            if mapped.startswith(source + '::'):
                retained[raw] += 1
            return mapped

        result[column] = result[column].map(normalize)
        mapping_counts[column] = [{'raw': raw, 'mapped': mapped, 'rows': int(count)}
                                  for (raw, mapped), count in sorted(changed.items())]
        retained_counts[column] = dict(sorted(retained.items()))
    ages = pd.to_numeric(result.age_days_approx, errors='coerce')
    bad_age = ages.notna() & (~np.isfinite(ages) | ages.lt(0))
    result['age_days_approx'] = ages.mask(bad_age)
    month = pd.to_numeric(result.intake_month, errors='coerce')
    if not (month.notna() & month.between(1, 12) & month.eq(np.floor(month))).all():
        raise ValueError('intake_month must be a finite integer in 1..12')
    result['intake_month'] = month.astype(int)
    return result, {
        'source_dataset': source, 'rows': len(result), 'input_columns': AAC_FEATURES,
        'mapping_counts': mapping_counts, 'source_qualified_categories': retained_counts,
        'invalid_nonnegative_age_values_replaced_by_missing': int(bad_age.sum()),
        'fine_category_policy': 'Retain source-qualified values when equivalence is unverified',
        'fit_or_outcome_information_used': False,
    }


def legacy_candidates(intakes, outcomes, train_cutoff):
    """Build observed-event candidates without legacy censoring or old splits.

    The maximum parseable raw timestamp is only a *reading boundary*. It is
    not evidence that all outcomes were collected through that time. Only
    unambiguously paired, eligible, pre-training-boundary exits can become
    candidates; identity review is still required before they enter train.
    Every raw intake row is represented in provenance, including duplicates
    and rows whose timestamp cannot define a valid episode.
    """
    _require(intakes, ['animal_id', 'datetime', 'animal_type', 'intake_type',
                       'intake_condition', 'sex_upon_intake', 'breed', 'color',
                       'age_upon_intake'])
    _require(outcomes, ['animal_id', 'datetime', 'outcome_type'])
    cutoff = pd.Timestamp(train_cutoff)
    if cutoff.tzinfo is None:
        raise ValueError('train_cutoff must include a timezone offset')
    ii = intakes.copy().reset_index(drop=True)
    oo = outcomes.copy().reset_index(drop=True)
    raw_ids = ii.animal_id.map(_text)
    ii['animal_id'] = raw_ids
    oo['animal_id'] = oo.animal_id.map(_text)
    it, bad_i = local_times(ii.datetime)
    ot, bad_o = local_times(oo.datetime)
    missing_i, missing_o = ii.animal_id.eq(''), oo.animal_id.eq('')
    provenance = pd.DataFrame({
        'source_dataset': 'austin_legacy', 'source_intake_file': 'wter-evkm.json',
        'source_intake_row': np.arange(len(ii)), 'raw_animal_id': raw_ids,
        'raw_intake_datetime': ii.datetime.astype('string'),
        'exact_duplicate_intake_record': intakes.duplicated(keep='first').to_numpy(),
    })
    provenance['episode_id'] = [f'austin_legacy:{a}:{t.isoformat()}' if a and pd.notna(t) else ''
                                for a, t in zip(ii.animal_id, it)]
    valid_times = pd.concat([it[~missing_i], ot[~missing_o]]).dropna()
    if valid_times.empty:
        raise ValueError('Legacy inputs contain no usable timestamps; see raw data audit')
    reading_boundary = valid_times.max()
    labels, raw_features, build_report = build_austin(
        ii.loc[~missing_i], oo.loc[~missing_o], 'legacy', reading_boundary.isoformat())
    labels = labels.drop(columns=['long_stay_30d', 'followup_candidate_days',
                                  'label_available_at'], errors='ignore').copy()
    labels = labels.rename(columns={'snapshot_cutoff': 'snapshot_reading_boundary'})
    labels['raw_animal_id'] = labels.animal_id
    labels['source_dataset'] = 'austin_legacy'
    labels['actual_duration_days'] = labels.duration_days
    labels['event_cause_snapshot'] = labels.event_cause
    labels['duration_days_snapshot'] = labels.duration_days
    explicit_other = OLD_EXITS - {'Adoption', 'Rto-Adopt'}
    known_exit = labels.status.eq('paired') & labels.outcome_type.isin(explicit_other | {'Adoption'})
    event = pd.Series(pd.NA, index=labels.index, dtype='Int64')
    event.loc[known_exit & labels.outcome_type.eq('Adoption')] = 1
    event.loc[known_exit & labels.outcome_type.isin(explicit_other)] = 2
    labels['event_type'] = event
    labels['time'] = labels.duration_days.clip(lower=MIN_TIME_DAYS).where(known_exit)
    labels['censor_cutoff'] = labels.outcome_time.map(
        lambda t: t.isoformat() if pd.notna(t) else '')
    labels['observation_basis'] = np.where(known_exit, 'observed_exit', 'unverified')
    labels['split'] = 'quarantined'
    # Apply the same semantic cohort exclusions without using eventual outcomes.
    features_by_id = raw_features.set_index('episode_id')
    intake_types = labels.episode_id.map(features_by_id.intake_type).astype('string')
    conditions = labels.episode_id.map(features_by_id.intake_condition).astype('string')
    cohort = (labels.species.isin(['Cat', 'Dog']) &
              ~intake_types.str.contains('Euthanasia Request', case=False, na=False) &
              ~conditions.str.contains(r'\b(?:dead|DOA)\b', case=False, na=False))
    labels['cohort_eligible'] = cohort
    before_boundary = (pd.to_datetime(labels.prediction_time, utc=True).lt(cutoff.tz_convert('UTC')) &
                       pd.to_datetime(labels.outcome_time, utc=True).lt(cutoff.tz_convert('UTC')))
    valid_duration = labels.duration_days.notna() & np.isfinite(labels.duration_days) & labels.duration_days.ge(0)
    labels['candidate_eligible'] = cohort & known_exit & valid_duration & before_boundary
    labels['exclusion_reason'] = np.select(
        [~cohort, labels.outcome_type.eq('Rto-Adopt').fillna(False), ~labels.status.eq('paired'),
         ~known_exit, ~valid_duration, ~before_boundary],
        ['not_cohort_eligible', 'ambiguous_outcome_cause',
         'unverified_or_quarantined_outcome', 'unknown_outcome_cause',
         'invalid_duration', 'not_observed_before_train_cutoff'], default='identity_unverified')
    labels['canonical_animal_id'] = labels.animal_id
    if labels.episode_id.duplicated().any():
        raise ValueError('Legacy builder returned duplicate episode IDs')
    features, feature_audit = harmonize_features(raw_features, 'legacy')
    # Keep every original outcome row index for the selected logical event.
    outcome_rows = defaultdict(list)
    for row_number, (animal, moment, cause) in enumerate(zip(oo.animal_id, ot, oo.outcome_type)):
        if animal and pd.notna(moment):
            outcome_rows[(animal, moment.isoformat(), _text(cause))].append(row_number)
    selected_outcomes = {}
    for row in labels.itertuples(index=False):
        selected_outcomes[row.episode_id] = ','.join(map(str, outcome_rows.get(
            (row.animal_id, row.outcome_time.isoformat(), _text(row.outcome_type)), []))) if pd.notna(row.outcome_time) else ''
    provenance['source_outcome_file'] = '9t4d-g238.json'
    provenance['source_outcome_rows'] = provenance.episode_id.map(selected_outcomes).fillna('')
    reasons = labels.set_index('episode_id').exclusion_reason
    provenance['exclusion_reason'] = provenance.episode_id.map(reasons).fillna('unrepresented_episode')
    provenance.loc[bad_i.to_numpy(), 'exclusion_reason'] = 'invalid_or_ambiguous_intake_time'
    provenance.loc[missing_i.to_numpy(), 'exclusion_reason'] = 'missing_animal_id'
    summary = {
        'raw_intake_rows': len(intakes), 'raw_outcome_rows': len(outcomes),
        'episode_rows': len(labels), 'candidate_rows_before_identity_review': int(labels.candidate_eligible.sum()),
        'missing_intake_animal_id_rows': int(missing_i.sum()),
        'missing_outcome_animal_id_rows': int(missing_o.sum()),
        'invalid_intake_time_rows': int(bad_i.sum()), 'invalid_outcome_time_rows': int(bad_o.sum()),
        'exclusion_counts': {str(k): int(v) for k, v in labels.exclusion_reason.value_counts().items()},
        'train_cutoff': cutoff.isoformat(), 'snapshot_reading_boundary': reading_boundary.isoformat(),
        'observation_cutoff_inferred': False, 'administratively_censored_legacy_rows': 0,
        'unmatched_policy': 'Quarantined; absence of outcome is not still-in-care evidence',
        'time_floor_days': MIN_TIME_DAYS, 'time_floor_applied_rows': int((known_exit & labels.duration_days.lt(MIN_TIME_DAYS)).sum()),
        'build_austin_audit': build_report, 'feature_mapping_audit': feature_audit,
    }
    return labels, features, provenance, summary


def _review_table(crosswalk):
    table = (pd.read_csv(Path(crosswalk), dtype=str, keep_default_na=False)
             if isinstance(crosswalk, (str, Path)) else crosswalk.copy())
    _require(table, ['legacy_animal_id', 'current_animal_id', 'status'])
    table = table[['legacy_animal_id', 'current_animal_id', 'status']].copy()
    for column in table:
        table[column] = table[column].map(_text)
    if table.legacy_animal_id.eq('').any() or table.legacy_animal_id.duplicated().any():
        raise ValueError('Crosswalk needs one nonempty unique legacy_animal_id per review')
    if not table.status.isin(['matched', 'reviewed_no_current_match']).all():
        raise ValueError('Unsupported crosswalk review status')
    if (table.status.eq('matched') & table.current_animal_id.eq('')).any():
        raise ValueError('Matched crosswalk row requires current_animal_id')
    if (table.status.eq('reviewed_no_current_match') & table.current_animal_id.ne('')).any():
        raise ValueError('reviewed_no_current_match must have an empty current_animal_id')
    return table


def _event_end(frame):
    start = pd.to_datetime(frame.prediction_time, utc=True, errors='coerce', format='mixed')
    if 'outcome_time' in frame:
        end = pd.to_datetime(frame.outcome_time, utc=True, errors='coerce', format='mixed')
    else:
        end = pd.Series(pd.NaT, index=frame.index, dtype='datetime64[ns, UTC]')
    if 'censor_cutoff' in frame:
        end = end.fillna(pd.to_datetime(frame.censor_cutoff, utc=True, errors='coerce', format='mixed'))
    if 'time' in frame:
        duration = pd.to_numeric(frame.time, errors='coerce')
        needs_duration = end.isna() & start.notna() & duration.notna() & np.isfinite(duration)
        if needs_duration.any():
            delta = pd.to_timedelta(duration.loc[needs_duration], unit='D', errors='coerce')
            end.loc[needs_duration] = start.loc[needs_duration] + delta
    return start, end


def apply_identity_review(legacy_labels, current_labels, crosswalk=None):
    """Authorize only reviewed, evaluation-disjoint, nonoverlapping candidates.

    Original animal_id is retained. Callers must explicitly use the returned
    canonical_animal_id for final split guards while preserving raw_animal_id.
    Current labels are read only and are never returned with modified values.
    """
    _require(legacy_labels, ['episode_id', 'animal_id', 'candidate_eligible',
                             'prediction_time', 'event_type', 'time'])
    _require(current_labels, ['episode_id', 'animal_id', 'prediction_time', 'split'])
    if legacy_labels.episode_id.duplicated().any() or current_labels.episode_id.duplicated().any():
        raise ValueError('Duplicate episode_id before identity review')
    d = legacy_labels.copy().reset_index(drop=True)
    d['raw_animal_id'] = d.animal_id.map(_text)
    d['canonical_animal_id'] = d.raw_animal_id
    d['split'] = 'quarantined'
    if 'exclusion_reason' not in d:
        d['exclusion_reason'] = ''
    if not d.candidate_eligible.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError('candidate_eligible must contain explicit boolean values')
    candidates = d.candidate_eligible.astype(bool)
    d['identity_review_status'] = 'unreviewed'
    d['identity_exclusion_reason'] = 'identity_unverified'
    d.loc[candidates, 'exclusion_reason'] = 'identity_unverified'
    review_rows = 0
    if crosswalk is not None:
        table = _review_table(crosswalk)
        review_rows = len(table)
        known_legacy = set(d.raw_animal_id)
        if not set(table.legacy_animal_id).issubset(known_legacy):
            raise ValueError('Crosswalk references legacy animals absent from the input')
        known_current = set(current_labels.animal_id.map(_text))
        if not set(table.loc[table.status.eq('matched'), 'current_animal_id']).issubset(known_current):
            raise ValueError('Matched crosswalk references animals absent from current labels')
        if set(table.loc[table.status.eq('reviewed_no_current_match'), 'legacy_animal_id']) & known_current:
            raise ValueError('reviewed_no_current_match conflicts with an existing current ID')
        by_id = table.set_index('legacy_animal_id')
        reviewed = d.raw_animal_id.isin(by_id.index)
        d.loc[reviewed, 'identity_review_status'] = d.loc[reviewed, 'raw_animal_id'].map(by_id.status)
        matched = d.identity_review_status.eq('matched')
        d.loc[matched, 'canonical_animal_id'] = d.loc[matched, 'raw_animal_id'].map(by_id.current_animal_id)
        d.loc[reviewed, 'identity_exclusion_reason'] = ''
    reviewed = d.identity_review_status.isin(['matched', 'reviewed_no_current_match'])
    current_ids = current_labels.animal_id.map(_text)
    evaluation_ids = set(current_ids[current_labels.split.isin(['validation', 'test'])])
    evaluation_overlap = reviewed & d.canonical_animal_id.isin(evaluation_ids)
    d.loc[evaluation_overlap, 'identity_exclusion_reason'] = 'frozen_evaluation_animal_overlap'
    # Reject malformed public-API candidates before any timedelta arithmetic.
    times = pd.to_numeric(d.time, errors='coerce')
    valid_label = d.event_type.isin([1, 2]) & times.notna() & np.isfinite(times) & times.gt(0)
    if (candidates & ~valid_label).any():
        raise ValueError('Legacy candidates must have a known observed exit and valid positive time')
    lstart, lend = _event_end(d)
    cstart, cend = _event_end(current_labels)
    valid_candidate = (lstart.notna() & lend.notna() & lend.ge(lstart) &
                       valid_label)
    if (candidates & ~valid_candidate).any():
        raise ValueError('Legacy candidates must have a known observed exit and valid positive time')
    current_by_animal = defaultdict(list)
    for position, row in enumerate(current_labels.itertuples(index=False)):
        current_by_animal[_text(row.animal_id)].append(position)
    current_records = current_labels.reset_index(drop=True)
    # Only authoritative matched identities permit any cross-source comparison.
    for k in d.index[candidates & reviewed & ~evaluation_overlap]:
        if d.at[k, 'identity_review_status'] != 'matched':
            continue
        for position in current_by_animal[d.at[k, 'canonical_animal_id']]:
            cs, ce = cstart.iloc[position], cend.iloc[position]
            if pd.isna(cs):
                d.at[k, 'identity_exclusion_reason'] = 'cross_source_unverified_timeline'
                break
            if lstart.at[k] == cs:
                same_end = pd.notna(lend.at[k]) and pd.notna(ce) and lend.at[k] == ce
                current_row = current_records.iloc[position]
                cause = current_row.get('event_cause_snapshot', '')
                current_event = {'adoption': 1, 'other_exit': 2}.get(cause, current_row.get('event_type', pd.NA))
                same_cause = pd.notna(current_event) and current_event == d.at[k, 'event_type']
                d.at[k, 'identity_exclusion_reason'] = ('duplicate_current_episode' if same_end and same_cause
                                                       else 'cross_source_episode_conflict')
                break
            if pd.isna(ce) or pd.isna(lstart.at[k]) or pd.isna(lend.at[k]):
                d.at[k, 'identity_exclusion_reason'] = 'cross_source_unverified_timeline'
                break
            if lstart.at[k] <= ce and cs <= lend.at[k]:
                d.at[k, 'identity_exclusion_reason'] = 'cross_source_time_overlap'
                break
    # Multiple old IDs may be reviewed to one current ID: verify that this does
    # not introduce duplicate or overlapping legacy episodes after mapping.
    possible = candidates & reviewed & d.identity_exclusion_reason.eq('')
    for _, group in d.loc[possible].groupby('canonical_animal_id', sort=False):
        indexes = lstart.loc[group.index].sort_values(kind='stable').index.tolist()
        for position, left in enumerate(indexes):
            for right in indexes[position + 1:]:
                if lstart.at[right] > lend.at[left]:
                    break
                d.loc[[left, right], 'identity_exclusion_reason'] = 'canonical_legacy_episode_overlap'
    accepted = candidates & reviewed & d.identity_exclusion_reason.eq('')
    d.loc[accepted, 'split'] = 'train'
    d.loc[accepted, 'exclusion_reason'] = ''
    rejected_candidate = candidates & ~accepted
    d.loc[rejected_candidate, 'exclusion_reason'] = d.loc[rejected_candidate, 'identity_exclusion_reason']
    if d.loc[accepted, 'canonical_animal_id'].isin(evaluation_ids).any():
        raise ValueError('Legacy training animal intersects frozen evaluation')
    summary = {
        'crosswalk_supplied': crosswalk is not None, 'crosswalk_review_rows': review_rows,
        'legacy_candidate_rows': int(candidates.sum()), 'authorized_legacy_train_rows': int(accepted.sum()),
        'identity_review_counts': {str(k): int(v) for k, v in d.identity_review_status.value_counts().items()},
        'candidate_exclusion_counts': {str(k): int(v) for k, v in d.loc[rejected_candidate, 'exclusion_reason'].value_counts().items()},
        'frozen_evaluation_overlap_rows': int((candidates & evaluation_overlap).sum()),
        'cross_source_identity_verified': bool(candidates.any() and (reviewed[candidates]).all()),
        'default_policy': 'No legacy training rows without explicit reviewed identity evidence',
        'current_labels_modified': False,
    }
    return d, summary
