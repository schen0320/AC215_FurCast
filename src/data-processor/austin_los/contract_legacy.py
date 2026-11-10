"""Legacy labels for the explicit legacy/current merge contract.

This adapter preserves the earlier audited episode universe and numeric intake
features. It changes pairing/censor semantics only in this new output: unmatched
episodes are censored by a team contract, not verified to remain in care.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json

import numpy as np
import pandas as pd

from los_cox_data.furcast_data import AAC_FEATURES, OLD_EXITS, TZ, local_times


SPECIES = {'Cat': 'Cat', 'Dog': 'Dog', 'Kitten': 'Cat', 'Puppy': 'Dog'}
SEX = {'Male': 'Male', 'Intact Male': 'Male', 'Neutered Male': 'Male',
       'Female': 'Female', 'Intact Female': 'Female', 'Spayed Female': 'Female',
       'Unknown': 'Unknown'}
INTAKE_TYPES = {x: x for x in ('Stray', 'Owner Surrender', 'Abandoned', 'Wildlife')}
HEALTH = {x: x for x in ('Normal', 'Injured', 'Sick', 'Neonate')}
HEALTH.update({'Neonatal': 'Neonate', 'NEONATAL': 'Neonate'})


def _require(frame, columns, name):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f'{name} missing columns: {sorted(missing)}')


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Animal identifiers must be original nonempty strings')
    return value


def _category(value):
    return '' if value is None or pd.isna(value) else str(value).strip()


def build_contract_legacy(raw_intakes, raw_outcomes, review_features,
                          review_labels, provenance, current_features, *, cutoff):
    """Return (raw labels, AAC features, safe provenance, aggregate report).

    No split or preprocessing fit is performed. ``cutoff`` is an explicit aware
    instant; the caller records whether it represents midnight or inclusive EOD.
    All review episodes remain in output, including quarantine rows. Exact raw
    intake duplicates share one episode; conflicting raw dictionaries quarantine.
    """
    if (not isinstance(raw_intakes, list) or not isinstance(raw_outcomes, list) or
            not all(isinstance(x, dict) for x in raw_intakes + raw_outcomes)):
        raise TypeError('Raw inputs must be original JSON lists of dictionaries')
    C = pd.Timestamp(cutoff)
    if C.tzinfo is None or pd.isna(C):
        raise ValueError('Legacy cutoff must be an explicit timezone-aware instant')
    C = C.tz_convert(TZ)
    _require(review_labels, ['episode_id', 'animal_id', 'prediction_time', 'status'], 'review_labels')
    _require(review_features, ['episode_id', *AAC_FEATURES], 'review_features')
    _require(current_features, ['episode_id', *AAC_FEATURES], 'current_features')
    _require(provenance, ['episode_id', 'source_intake_row', 'raw_animal_id',
                          'raw_intake_datetime'], 'provenance')
    labels = review_labels.copy().reset_index(drop=True)
    if labels.episode_id.isna().any() or labels.episode_id.duplicated().any():
        raise ValueError('Reviewed episode IDs must be present and unique')
    labels['animal_id'] = labels.animal_id.map(_identifier)
    if review_features.episode_id.isna().any() or review_features.episode_id.duplicated().any():
        raise ValueError('Reviewed feature episode IDs must be present and unique')
    order = labels.episode_id.tolist()
    if not set(order).issubset(set(review_features.episode_id)):
        raise ValueError('Reviewed features are missing episode IDs')
    source = review_features.set_index('episode_id').loc[order]
    pt = pd.to_datetime(labels.prediction_time, utc=True, errors='coerce', format='mixed').dt.tz_convert(TZ)
    if pt.isna().any():
        raise ValueError('Reviewed prediction_time is invalid')
    p = provenance.loc[provenance.episode_id.isin(order)].copy()
    if set(p.episode_id) != set(order):
        raise ValueError('Reviewed episodes are missing original intake references')
    positions = pd.to_numeric(p.source_intake_row, errors='coerce')
    if not (positions.notna() & np.isfinite(positions) & positions.ge(0) &
            positions.lt(len(raw_intakes)) & positions.eq(np.floor(positions))).all():
        raise ValueError('Intake source row must be an in-bounds integer')
    p['source_intake_row'] = positions.astype(np.int64)
    if p.source_intake_row.duplicated().any():
        raise ValueError('An original intake row is assigned more than once')
    expected = labels.set_index('episode_id').animal_id
    records = [raw_intakes[int(k)] for k in p.source_intake_row]
    ids = [_identifier(x.get('animal_id')) for x in records]
    if not p.raw_animal_id.eq(ids).all() or not p.episode_id.map(expected).eq(ids).all():
        raise ValueError('Reviewed/provenance animal IDs differ from original intake IDs')
    if not p.raw_intake_datetime.eq([x.get('datetime') for x in records]).all():
        raise ValueError('Provenance datetime differs from original intake record')
    conflicts = set()
    for episode, group in p.loc[p.episode_id.duplicated(keep=False)].groupby('episode_id', sort=False):
        signatures = {json.dumps(raw_intakes[int(k)], sort_keys=True, ensure_ascii=False, allow_nan=False)
                      for k in group.source_intake_row}
        if len(signatures) != 1:
            conflicts.add(episode)
    chosen = p.sort_values('source_intake_row', kind='stable').drop_duplicates('episode_id')
    chosen = chosen.set_index('episode_id').loc[order]
    raw = [raw_intakes[int(k)] for k in chosen.source_intake_row]
    original_times, bad_intake = local_times(pd.Series([x.get('datetime') for x in raw], dtype='string'))
    if bad_intake.any() or not original_times.dt.tz_convert('UTC').eq(pt.dt.tz_convert('UTC')).all():
        raise ValueError('Reviewed episode timestamp differs from original usable intake')

    # Reuse only the already audited numeric features. Categorical projection is
    # explicit and independent of outcome values, labels, or future information.
    features = pd.DataFrame({'episode_id': order})
    rules = {'species': ('animal_type', SPECIES, 'Unknown'),
             'sex_at_intake': ('sex_upon_intake', SEX, 'Unknown'),
             'intake_type': ('intake_type', INTAKE_TYPES, 'Other'),
             'intake_condition': ('intake_condition', HEALTH, 'Unknown')}
    mapping_report = {}
    for column, (field, mapping, fallback) in rules.items():
        original = pd.Series([_category(x.get(field)) for x in raw])
        values = original.map(lambda x: mapping.get(x, fallback))
        features[column] = values
        counts = Counter(zip(original, values))
        mapping_report[column] = {
            'raw_field': field, 'fallback': fallback,
            'unmapped_rows': int((~original.isin(mapping)).sum()),
            'fallback_rows': int(values.eq(fallback).sum()),
            'mapping_counts': [{'raw': a, 'mapped': b, 'rows': int(n)} for (a, b), n in sorted(counts.items())],
            'introduced_values_vs_current': sorted(set(values) - set(current_features[column].dropna().astype(str))),
        }
    for column, field in [('breed_at_intake', 'breed'), ('color_at_intake', 'color')]:
        features[column] = 'Unknown'
        mapping_report[column] = {
            'raw_field': field, 'fallback': 'Unknown', 'unmapped_rows': len(labels),
            'fallback_rows': len(labels),
            'rule': 'Unverified primary taxonomy; no parsing/guessing, raw descriptor retained in trace',
            'introduced_values_vs_current': sorted({'Unknown'} - set(current_features[column].dropna().astype(str))),
        }
    age = pd.to_numeric(source.age_days_approx, errors='raise').reset_index(drop=True).astype(float)
    month = pd.to_numeric(source.intake_month, errors='raise').reset_index(drop=True)
    if source.intake_month.map(lambda x: isinstance(x, (bool, np.bool_))).any():
        raise ValueError('Reviewed month cannot be boolean')
    if not (age.isna() | (np.isfinite(age) & age.ge(0))).all():
        raise ValueError('Reviewed age must be nonnegative finite days or missing')
    if not (month.notna() & np.isfinite(month) & month.between(1, 12) & month.eq(np.floor(month))).all():
        raise ValueError('Reviewed month must be an integer in 1..12')
    if not month.eq(pt.dt.month).all():
        raise ValueError('Reviewed month differs from the Austin-local intake month')
    features['age_days_approx'] = age
    features['intake_month'] = month.astype(np.int64)
    features = features[['episode_id', *AAC_FEATURES]]

    o = (pd.DataFrame(raw_outcomes) if raw_outcomes else
         pd.DataFrame(columns=['animal_id', 'datetime', 'outcome_type']))
    _require(o, ['animal_id', 'datetime', 'outcome_type'], 'raw_outcomes')
    o['animal_id'] = o.animal_id.map(_identifier)
    ot, bad_outcome = local_times(o.datetime)
    o['clock'] = ot
    o['raw_row'] = np.arange(len(o))
    bad_animals = set(o.loc[bad_outcome, 'animal_id'])
    # Preserve the prior full-timeline hygiene findings, including raw intake
    # timestamps that could not form a represented episode.
    bad_animals |= set(labels.loc[labels.status.eq('quarantine_timeline'), 'animal_id'])
    bad_animals |= set(labels.loc[labels.episode_id.isin(conflicts), 'animal_id'])
    timeline = pd.DataFrame({'episode_id': order, 'animal_id': labels.animal_id, 'clock': pt})
    timeline = timeline.sort_values(['animal_id', 'clock'], kind='stable')
    if timeline.duplicated(['animal_id', 'clock']).any():
        raise ValueError('Reviewed episode universe has duplicate animal/intake keys')
    timeline['next_intake'] = timeline.groupby('animal_id', sort=False).clock.shift(-1)
    next_times = timeline.set_index('episode_id').next_intake.reindex(order).reset_index(drop=True)
    events_by_animal = defaultdict(dict)
    # Compact row/clock index instead of ~170k tiny DataFrames. Keep every raw
    # row and cause at the nearest clock; input order cannot pick a conflict.
    for animal, clock, cause, raw_row in zip(o.animal_id, ot, o.outcome_type, o.raw_row):
        if pd.isna(clock):
            continue
        entry = events_by_animal[animal].setdefault(clock.value, {'raw_rows': [], 'causes': set()})
        entry['raw_rows'].append(int(raw_row))
        entry['causes'].add(_category(cause))
    grouped = {animal: (np.array(sorted(events), dtype=np.int64), events)
               for animal, events in events_by_animal.items()}
    new = pd.DataFrame({'episode_id': order, 'source_dataset': 'austin_legacy',
                        'animal_id': labels.animal_id, 'raw_animal_id': labels.animal_id,
                        'source_animal_key': 'legacy_' + labels.animal_id,
                        'prediction_time': pt, 'next_intake': next_times})
    new['outcome_time'] = pd.Series(pd.NaT, index=new.index, dtype=f'datetime64[ns, {TZ}]')
    new['observed_outcome_time'] = pd.Series(pd.NaT, index=new.index, dtype=f'datetime64[ns, {TZ}]')
    new['outcome_type'] = ''
    new['event_cause'] = 'censored_at_legacy_cutoff'
    new['duration_days'] = np.nan
    new['status'] = 'contract_unmatched_censor_assumption'
    new['legacy_observation_cutoff'] = C.isoformat()
    new['contract_censor_assumption'] = True
    selected_rows = [''] * len(new)
    same_clock_rows = np.zeros(len(new), dtype=np.int64)
    boundary_equal_rows = np.zeros(len(new), dtype=np.int64)
    for k, row in enumerate(new.itertuples(index=False)):
        if row.animal_id in bad_animals:
            new.at[k, 'status'] = 'quarantine_timeline'
            new.at[k, 'event_cause'] = 'unresolved'
            new.at[k, 'contract_censor_assumption'] = False
            continue
        if row.prediction_time > C:
            new.at[k, 'status'] = 'quarantine_intake_after_legacy_cutoff'
            new.at[k, 'event_cause'] = 'unresolved'
            new.at[k, 'contract_censor_assumption'] = False
            continue
        clocks, by_time = grouped.get(row.animal_id, (np.array([], dtype=np.int64), {}))
        left = np.searchsorted(clocks, row.prediction_time.value, side='right')
        boundary_equal_rows[k] = int(np.any(clocks == row.prediction_time.value))
        if left == len(clocks):
            continue
        moment = pd.Timestamp(clocks[left], tz='UTC').tz_convert(TZ)
        if pd.notna(row.next_intake) and moment >= row.next_intake:
            continue
        matched = by_time[clocks[left]]
        selected_rows[k] = ','.join(map(str, sorted(matched['raw_rows'])))
        same_clock_rows[k] = len(matched['raw_rows'])
        new.at[k, 'observed_outcome_time'] = moment
        causes = matched['causes']
        new.at[k, 'outcome_type'] = '|'.join(sorted(causes))
        # A later raw observation does not extend the source-specific window or
        # introduce its event cause into the as-of-cutoff target.
        if moment > C:
            new.at[k, 'status'] = 'contract_post_cutoff_censor_assumption'
            continue
        new.at[k, 'contract_censor_assumption'] = False
        if len(causes) != 1:
            new.at[k, 'status'] = 'quarantine_conflicting_nearest_outcome_causes'
            new.at[k, 'event_cause'] = 'unresolved'
            continue
        cause = next(iter(causes))
        if cause not in OLD_EXITS:
            new.at[k, 'status'] = 'quarantine_unknown_outcome'
            new.at[k, 'event_cause'] = 'unresolved'
            continue
        new.at[k, 'outcome_time'] = moment
        new.at[k, 'duration_days'] = (moment - row.prediction_time).total_seconds() / 86400
        new.at[k, 'status'] = 'paired'
        new.at[k, 'event_cause'] = 'adoption' if cause == 'Adoption' else 'other_exit'
    raw_types = pd.Series([_category(x.get('intake_type')) for x in raw])
    raw_health = pd.Series([_category(x.get('intake_condition')) for x in raw])
    new['cohort_eligible'] = (features.species.isin(['Cat', 'Dog']) &
                              ~raw_types.str.contains('Euthanasia Request', case=False, na=False) &
                              ~raw_health.str.contains(r'\b(?:dead|DOA)\b', case=False, na=False))
    new['censor_crosses_next_intake'] = (new.contract_censor_assumption & new.next_intake.notna() &
                                         new.next_intake.le(C))
    new['actual_duration_days'] = new.duration_days
    new['contract_followup_days'] = (C - new.prediction_time).dt.total_seconds() / 86400
    all_source_rows = p.groupby('episode_id', sort=False).source_intake_row.agg(
        lambda x: ','.join(map(str, sorted(x.tolist()))))
    source_sizes = p.groupby('episode_id', sort=False).size()
    trace = pd.DataFrame({'episode_id': order, 'source_dataset': 'austin_legacy',
                          'source_intake_file': 'wter-evkm.json',
                          'source_intake_row': chosen.source_intake_row.to_numpy(),
                          'source_intake_rows': all_source_rows.reindex(order).to_numpy(),
                          'raw_animal_id': labels.animal_id, 'source_animal_key': new.source_animal_key,
                          'raw_intake_datetime': [x.get('datetime') for x in raw],
                          'source_outcome_file': '9t4d-g238.json', 'source_outcome_rows': selected_rows,
                          'selected_outcome_rows_at_nearest_clock': same_clock_rows,
                          'ignored_outcome_equal_intake_clock': boundary_equal_rows,
                          'raw_outcome_type': new.outcome_type,
                          'observed_outcome_time': new.observed_outcome_time,
                          'raw_intake_dict_conflict': [e in conflicts for e in order]})
    for name in ['animal_type', 'intake_type', 'intake_condition', 'sex_upon_intake', 'breed', 'color', 'age_upon_intake']:
        trace['raw_' + name] = [x.get(name) for x in raw]
    trace['status'] = new.status
    trace['contract_censor_assumption'] = new.contract_censor_assumption
    trace['censor_crosses_next_intake'] = new.censor_crosses_next_intake
    report = {
        'contract_policy': 'nearest strict later outcome before next intake; unmatched censored at explicit legacy cutoff by team assumption',
        'cutoff_local': C.isoformat(), 'cutoff_utc': C.tz_convert('UTC').isoformat(),
        'review_episode_rows': len(new), 'raw_intake_rows': len(raw_intakes), 'raw_outcome_rows': len(raw_outcomes),
        'represented_intake_source_rows': len(p), 'unrepresented_raw_intake_rows': len(raw_intakes) - len(p),
        'exact_duplicate_intake_rows': int((source_sizes.loc[~source_sizes.index.isin(conflicts)] - 1).sum()),
        'conflicting_raw_intake_episode_count': len(conflicts),
        'bad_timeline_animals': len(bad_animals), 'invalid_raw_outcome_timestamp_rows': int(bad_outcome.sum()),
        'status_counts': {str(k): int(v) for k, v in new.status.value_counts().items()},
        'event_cause_counts': {str(k): int(v) for k, v in new.event_cause.value_counts().items()},
        'cohort_eligible_rows': int(new.cohort_eligible.sum()),
        'contract_censored_rows': int(new.contract_censor_assumption.sum()),
        'cohort_eligible_contract_censored_rows': int((new.cohort_eligible & new.contract_censor_assumption).sum()),
        'contract_censored_crossing_next_intake_rows': int(new.censor_crosses_next_intake.sum()),
        'cohort_eligible_censored_crossing_next_intake_rows': int((new.cohort_eligible & new.censor_crosses_next_intake).sum()),
        'nearest_clock_multiple_source_rows_episodes': int((same_clock_rows > 1).sum()),
        'outcome_equal_intake_clock_ignored_episode_count': int((boundary_equal_rows > 0).sum()),
        'rto_adopt_observed_other_exit_rows': int((new.status.eq('paired') & new.outcome_type.eq('Rto-Adopt')).sum()),
        'field_mappings': mapping_report, 'feature_columns': ['episode_id', *AAC_FEATURES],
        'age_month_reused_without_fit': True, 'preprocessor_fit_or_model_training': False,
        'identity_policy': 'Raw IDs retained; separate source_animal_key for within-system rules only. Cross-system same-animal identity cannot be identified; no join guessed.',
        'limitations': ['Administrative censoring is a contract assumption, not proof of still-in-care or source completeness.',
                        'Earlier unmatched admission may administratively overlap a later admission; flagged and retained pending team review.',
                        'Unknown primary breed/color taxonomy maps Unknown; raw descriptions remain only in data provenance.',
                        'New target is separate from prior observed-only/identity-gated outputs.'],
    }
    return new, features, trace, report
