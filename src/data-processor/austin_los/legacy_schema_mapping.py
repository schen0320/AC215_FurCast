"""Project reviewed legacy episodes into current B-layer feature columns.

This is a table/schema conversion, not animal-identity confirmation, a split
assignment, or a preprocessing fit. Unverified primary breed/color semantics
become the current missing marker; their exact legacy values stay in provenance.
"""
from __future__ import annotations

from collections import Counter
import json
import re

import numpy as np
import pandas as pd

from los_cox_data.furcast_data import AAC_FEATURES, local_times


MISSING = '__MISSING__'
_SPECIES = {'Cat': 'Cat', 'Dog': 'Dog', 'Kitten': 'Cat', 'Puppy': 'Dog'}
_SEX = {'Intact Male': 'Male', 'Neutered Male': 'Male', 'Male': 'Male',
        'Intact Female': 'Female', 'Spayed Female': 'Female', 'Female': 'Female',
        'Unknown': 'Unknown'}
_TYPES = {'Stray': 'Stray', 'Owner Surrender': 'Owner Surrender',
          'Abandoned': 'Abandoned', 'Wildlife': 'Wildlife'}
_HEALTH = {'Normal': 'Normal', 'Injured': 'Injured', 'Sick': 'Sick',
           'Neonate': 'Neonate', 'Neonatal': 'Neonate', 'NEONATAL': 'Neonate'}
_RAW_FIELDS = {'species': 'animal_type', 'intake_type': 'intake_type',
               'intake_condition': 'intake_condition', 'sex_at_intake': 'sex_upon_intake',
               'breed_at_intake': 'breed', 'color_at_intake': 'color'}
_PROVENANCE_REQUIRED = ['episode_id', 'source_intake_row', 'raw_animal_id',
                        'raw_intake_datetime', 'source_intake_file',
                        'source_outcome_file', 'source_outcome_rows']


def _require(frame, columns, name):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f'{name} missing columns: {sorted(missing)}')


def _id(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Animal identifiers must be present original strings')
    return value  # No stripping, prefix removal, numeric conversion, or guessing.


def _category(value):
    return '' if value is None or pd.isna(value) else str(value).strip()


def _outcome_rows(value):
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        value = str(int(value))
    elif isinstance(value, (float, np.floating)) and np.isfinite(value) and float(value).is_integer():
        value = str(int(value))
    if not isinstance(value, str) or re.fullmatch(r'\d+(?:,\d+)*', value) is None:
        raise ValueError('Observed candidate needs valid original outcome row references')
    return value


def align_legacy_features(source_features, candidate_labels, source_provenance,
                          raw_intakes, current_features):
    """Return (features, one-row-per-episode provenance, aggregate mapping report).

    ``raw_intakes`` must be the original ``json.loads`` list of dictionaries,
    not a DataFrame round trip: absent keys and explicit nulls must remain
    distinguishable when validating exact duplicate raw records. Labels define
    output order. Existing verified numeric age/month values are reused without
    fitting, imputation, re-pairing, or resplitting.
    """
    _require(source_features, ['episode_id', *AAC_FEATURES], 'source_features')
    _require(current_features, ['episode_id', *AAC_FEATURES], 'current_features')
    _require(candidate_labels, ['episode_id', 'animal_id', 'prediction_time'], 'candidate_labels')
    _require(source_provenance, _PROVENANCE_REQUIRED, 'source_provenance')
    if not isinstance(raw_intakes, list):
        raise TypeError('raw_intakes must be the original list of JSON dictionaries')
    labels = candidate_labels.copy().reset_index(drop=True)
    if labels.episode_id.isna().any() or labels.episode_id.duplicated().any():
        raise ValueError('Candidate episode IDs must be present and unique')
    if 'candidate_eligible' in labels:
        if not labels.candidate_eligible.map(lambda x: isinstance(x, (bool, np.bool_)) and bool(x)).all():
            raise ValueError('Only explicitly eligible candidate episodes may be aligned')
    if 'event_type' in labels and not labels.event_type.isin([1, 2]).all():
        raise ValueError('Standalone observed legacy candidates must have event type 1 or 2')
    if 'time' in labels:
        time = pd.to_numeric(labels.time, errors='coerce')
        if not (time.notna() & np.isfinite(time) & time.ge(0.5)).all():
            raise ValueError('Candidate time must be finite and at least 0.5 days')
    labels['animal_id'] = labels.animal_id.map(_id)
    if 'raw_animal_id' in labels and not labels.raw_animal_id.eq(labels.animal_id).all():
        raise ValueError('Candidate animal_id differs from its original raw identifier')
    if source_features.episode_id.isna().any() or source_features.episode_id.duplicated().any():
        raise ValueError('Source feature episode IDs must be present and unique')
    order = labels.episode_id.tolist()
    if not set(order).issubset(set(source_features.episode_id)):
        raise ValueError('Reviewed source features are missing candidate episodes')
    source = source_features.set_index('episode_id').loc[order, AAC_FEATURES].reset_index()
    provenance = source_provenance.loc[source_provenance.episode_id.isin(order)].copy()
    if set(provenance.episode_id) != set(order):
        raise ValueError('Candidate episodes lack raw intake provenance')
    positions = pd.to_numeric(provenance.source_intake_row, errors='coerce')
    if not (positions.notna() & np.isfinite(positions) & positions.ge(0) &
            positions.lt(len(raw_intakes)) & positions.eq(np.floor(positions))).all():
        raise ValueError('Raw intake row reference is out of bounds or not an integer')
    provenance['source_intake_row'] = positions.astype(np.int64)
    if provenance.source_intake_row.duplicated().any():
        raise ValueError('A raw intake row is assigned more than once')
    if not provenance.source_intake_file.eq('wter-evkm.json').all():
        raise ValueError('Unexpected raw legacy intake source file')
    if not provenance.source_outcome_file.eq('9t4d-g238.json').all():
        raise ValueError('Unexpected raw legacy outcome source file')
    expected_ids = labels.set_index('episode_id').animal_id
    duplicate_groups = 0
    for episode, group in provenance.loc[provenance.episode_id.duplicated(keep=False)].groupby('episode_id', sort=False):
        records = [raw_intakes[int(row)] for row in group.source_intake_row]
        if not all(isinstance(record, dict) for record in records):
            raise ValueError('Raw intake entries must be JSON dictionaries')
        signatures = {json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
                      for record in records}
        if len(signatures) != 1:
            raise ValueError('Multiple raw rows for one episode are not exact dictionary duplicates')
        duplicate_groups += 1
    raw_for_all_refs = [raw_intakes[int(row)] for row in provenance.source_intake_row]
    if not all(isinstance(record, dict) for record in raw_for_all_refs):
        raise ValueError('Raw intake entries must be JSON dictionaries')
    original_ids = [_id(record.get('animal_id')) for record in raw_for_all_refs]
    if not provenance.raw_animal_id.eq(original_ids).all():
        raise ValueError('Provenance animal ID differs from the original raw intake')
    if not provenance.episode_id.map(expected_ids).eq(original_ids).all():
        raise ValueError('Candidate animal ID differs from the original raw intake')
    raw_datetimes = [record.get('datetime') for record in raw_for_all_refs]
    if not provenance.raw_intake_datetime.eq(raw_datetimes).all():
        raise ValueError('Provenance intake timestamp differs from its raw record')
    chosen = provenance.sort_values('source_intake_row', kind='stable').drop_duplicates('episode_id')
    chosen = chosen.set_index('episode_id').loc[order].reset_index()
    raw = [raw_intakes[int(row)] for row in chosen.source_intake_row]
    parsed, bad = local_times(pd.Series([record.get('datetime') for record in raw], dtype='string'))
    prediction = pd.to_datetime(labels.prediction_time, utc=True, format='mixed', errors='coerce')
    if bad.any() or prediction.isna().any() or not parsed.dt.tz_convert('UTC').eq(prediction).all():
        raise ValueError('Candidate intake time is not the original episode intake')
    features = pd.DataFrame({'episode_id': order})
    mapping = {}
    rules = {'species': _SPECIES, 'sex_at_intake': _SEX,
             'intake_type': _TYPES, 'intake_condition': _HEALTH}
    for column, raw_field in _RAW_FIELDS.items():
        original = pd.Series([record.get(raw_field) for record in raw], dtype='object')
        vocabulary = set(current_features[column].dropna().astype(str))
        if any(value.startswith(('austin_legacy::', 'austin_current::')) for value in vocabulary):
            raise ValueError('current_features must be the unmodified current B-layer vocabulary')
        if column in ('breed_at_intake', 'color_at_intake'):
            values = pd.Series(MISSING, index=features.index, dtype='object')
            rule = 'Primary taxonomy equivalence is unverified: marker for every legacy row; raw value retained in provenance'
            non_equivalent = len(raw)
        else:
            values = original.map(lambda value: rules[column].get(_category(value), MISSING))
            rule = 'Explicit documented common-category dictionary only; otherwise current missing marker'
            non_equivalent = int(values.eq(MISSING).sum())
        if not values.map(lambda value: value == MISSING or value in vocabulary).all():
            raise ValueError(f'{column} mapping is outside the supplied current B vocabulary')
        features[column] = values
        observed_mappings = Counter(zip(original.map(_category), values))
        mapping[column] = {
            'legacy_raw_field': raw_field, 'rule': rule,
            'missing_marker_rows': int(values.eq(MISSING).sum()),
            'non_equivalent_or_unmapped_rows': non_equivalent,
            'raw_values_retained_in_provenance': True,
            'observed_mapping_counts': [{'raw': left, 'mapped': right, 'rows': int(n)}
                                        for (left, right), n in sorted(observed_mappings.items())],
        }
    ages = pd.to_numeric(source.age_days_approx, errors='raise').astype(float)
    if not (ages.isna() | (np.isfinite(ages) & ages.ge(0))).all():
        raise ValueError('Reviewed numeric age is not finite nonnegative or missing')
    months = pd.to_numeric(source.intake_month, errors='raise')
    if source.intake_month.map(lambda x: isinstance(x, (bool, np.bool_))).any():
        raise ValueError('Month cannot be boolean')
    if not (months.notna() & np.isfinite(months) & months.between(1, 12) &
            months.eq(np.floor(months))).all():
        raise ValueError('Reviewed intake month must be an integer in 1..12')
    if not parsed.dt.month.eq(months).all():
        raise ValueError('Reviewed month is not the original Austin-local intake month')
    features['age_days_approx'] = ages
    features['intake_month'] = months.astype(np.int64)
    features = features[['episode_id', *AAC_FEATURES]]
    sizes = provenance.groupby('episode_id', sort=False).size()
    all_rows = provenance.groupby('episode_id', sort=False).source_intake_row.agg(
        lambda values: ','.join(map(str, sorted(values.tolist()))))
    result_provenance = pd.DataFrame({
        'episode_id': order, 'source_dataset': 'austin_legacy',
        'source_intake_file': 'wter-evkm.json',
        'source_intake_row': chosen.source_intake_row.to_numpy(),
        'source_intake_rows': [all_rows[episode] for episode in order],
        'exact_duplicate_source_rows': [int(sizes[episode]) - 1 for episode in order],
        'raw_animal_id': labels.animal_id.to_numpy(),
        'raw_intake_datetime': [record.get('datetime') for record in raw],
        'raw_sex_upon_intake': [record.get('sex_upon_intake') for record in raw],
        'raw_breed': [record.get('breed') for record in raw],
        'raw_color': [record.get('color') for record in raw],
        'raw_intake_condition': [record.get('intake_condition') for record in raw],
        'raw_intake_type': [record.get('intake_type') for record in raw],
        'raw_age_upon_intake': [record.get('age_upon_intake') for record in raw],
        'source_outcome_file': '9t4d-g238.json',
        'source_outcome_rows': chosen.source_outcome_rows.map(_outcome_rows).to_numpy(),
    })
    report = {
        'mapping_policy_version': 'legacy_to_current_B_conservative_v1',
        'rows': len(labels), 'feature_columns': ['episode_id', *AAC_FEATURES],
        'order': 'candidate_labels episode order', 'missing_marker': MISSING,
        'field_mappings': mapping,
        'age_rule': 'Reuse reviewed float days; no recomputation or imputation',
        'age_missing_rows': int(ages.isna().sum()),
        'month_rule': 'Reuse reviewed integer month and validate Austin-local source month',
        'source_provenance_rows': len(provenance),
        'source_episode_rows': len(chosen),
        'exact_duplicate_source_groups': duplicate_groups,
        'exact_duplicate_source_rows': len(provenance) - len(chosen),
        'duplicate_policy': 'Only raw dictionaries that are completely equal may share an episode; choose minimum source row and retain all references',
        'raw_animal_identifiers_preserved': True,
        'source_qualified_feature_values_exported': False,
        'breed_primary_equivalence_confirmed': False,
        'color_primary_equivalence_confirmed': False,
        'cross_source_animal_identity_confirmed': False,
        'preprocessor_fit_or_model_training': False,
        'episode_pairing_or_split_assignment': False,
        'scope': 'Independent B-layer schema alignment only; no authorization to add legacy animals to merged train',
    }
    return features, result_provenance, report
