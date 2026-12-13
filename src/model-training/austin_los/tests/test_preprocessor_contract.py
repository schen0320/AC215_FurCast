"""Real preprocessing regression cases; synthetic values are not deployed evidence."""
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from los_cox.scripts import audit_preprocessor as audit
from los_cox_data.furcast_data import AAC_FEATURES
from los_cox_data.train_only_preprocessing import fit_competing_preprocessor


@pytest.fixture
def prepared():
    # Frequent observed missing/unknown values, one observed rare category,
    # one NaN, and a category present exclusively in validation.
    conditions = ['Normal'] * 30 + ['__MISSING__'] * 20 + ['Unknown'] * 20 + ['Rare', np.nan]
    conditions += ['ValidationOnly', 'Normal']
    features = pd.DataFrame({
        'episode_id': [f'episode-{i}' for i in range(len(conditions))],
        'species': 'Dog', 'intake_type': 'Stray', 'intake_condition': conditions,
        'sex_at_intake': 'Male', 'breed_at_intake': 'Breed', 'color_at_intake': 'Black',
        'age_days_approx': np.arange(len(conditions), dtype=float) + 100,
        'intake_month': 6,
    })
    features.loc[0, 'age_days_approx'] = np.nan
    labels = pd.DataFrame({
        'episode_id': features.episode_id, 'animal_id': features.episode_id,
        'split': ['train'] * 72 + ['validation', 'test'],
    })
    processor, matrices = fit_competing_preprocessor(features, labels)
    return processor, matrices, features, labels


def test_actual_pipeline_distinguishes_missing_unknown_rare_and_unseen(prepared):
    processor, _, features, _ = prepared
    report = audit.inspect_preprocessor(processor, features.iloc[1].to_dict())
    variants = report['probes']['intake_condition']
    assert report['encoder']['handle_unknown'] == 'ignore'
    assert report['imputer']['strategy'] == 'most_frequent'
    assert variants['null']['after_imputation'] == 'Normal'
    assert variants['missing_marker']['after_imputation'] == '__MISSING__'
    assert variants['unknown_literal']['after_imputation'] == 'Unknown'
    assert variants['null']['active_features'] != variants['missing_marker']['active_features']
    assert variants['missing_marker']['active_features'] != variants['unknown_literal']['active_features']
    assert variants['unseen']['block_all_zero']
    rare = audit.raw_frame({**features.iloc[1].to_dict(), 'intake_condition': 'Rare'})
    transformed = audit._dense(processor.transform(rare))[0]
    names = processor.get_feature_names_out().tolist()
    assert transformed[names.index('cat__intake_condition_infrequent_sklearn')] == 1
    assert all(not item['changed_outside_column'] for field in report['probes'].values() for item in field.values())


def test_validation_categories_do_not_change_training_fit(prepared):
    processor, matrices, features, _ = prepared
    cats = processor.named_transformers_['cat'].named_steps['encode'].categories_[2]
    assert 'ValidationOnly' not in cats
    transformed = audit._dense(processor.transform(features.iloc[[72]][AAC_FEATURES]))
    np.testing.assert_allclose(transformed, audit._dense(matrices['validation']))
    indices = [i for i, name in enumerate(processor.get_feature_names_out())
               if name.startswith('cat__intake_condition_')]
    assert np.count_nonzero(transformed[:, indices]) == 0


def test_numeric_missing_age_remains_separate_from_category_markers(prepared):
    processor, _, features, _ = prepared
    raw = audit.raw_frame({**features.iloc[1].to_dict(), 'age_days_approx': None})
    assert np.isnan(raw.age_days_approx.iloc[0])
    assert np.isfinite(audit._dense(processor.transform(raw))).all()


def _save_bundle(tmp_path, prepared):
    processor, matrices, features, _ = prepared
    bundle = tmp_path / 'bundle'
    bundle.mkdir()
    path = bundle / 'train_fitted_preprocessor.joblib'
    joblib.dump(processor, path)
    features.to_csv(bundle / 'intake_features.csv', index=False)
    pd.DataFrame({'episode_id': ['episode-72'], 'matrix_row': [0]}).to_csv(
        bundle / 'labels_validation.csv', index=False)
    sparse.save_npz(bundle / 'X_validation.npz', sparse.csr_matrix(matrices['validation']))
    (bundle / 'feature_names.json').write_text(json.dumps(processor.get_feature_names_out().tolist()))
    # A malformed test file is a canary: this command has no reason to read it.
    (bundle / 'labels_test.csv').write_text('DO NOT READ')
    (bundle / 'X_test.npz').write_bytes(b'DO NOT READ')
    return bundle, path


def test_artifact_cli_validates_matrix_parity_without_test_reads(tmp_path, prepared, monkeypatch):
    bundle, path = _save_bundle(tmp_path, prepared)
    original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    opened = []
    read_csv = pd.read_csv

    def record_read(file, *args, **kwargs):
        opened.append(str(file))
        assert 'labels_test' not in str(file) and 'labels_and_splits' not in str(file)
        return read_csv(file, *args, **kwargs)

    monkeypatch.setattr(pd, 'read_csv', record_read)
    output = tmp_path / 'report.json'
    assert audit.main(['--preprocessor', str(path), '--data-dir', str(bundle),
                       '--feature-names', str(bundle / 'feature_names.json'), '--output', str(output)]) == 0
    report = json.loads(output.read_text())
    assert report['evidence_scope'] == 'supplied_local_preprocessor_inspected'
    assert report['validation_matrix_parity']['passed']
    assert report['artifact']['sha256'] == original_hash
    assert report['artifact']['feature_names_verified']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == original_hash
    assert {p.rsplit('/', 1)[-1] for p in opened} == {'labels_validation.csv', 'intake_features.csv'}


def test_wrong_preprocessor_hash_is_rejected_before_joblib_load(tmp_path, prepared, monkeypatch):
    _, path = _save_bundle(tmp_path, prepared)
    schema = tmp_path / 'schema.json'
    schema.write_text(json.dumps({'preprocessor': {'sha256': '0' * 64}}))
    monkeypatch.setattr(audit, 'load_artifact', lambda _: pytest.fail('Unverified artifact was loaded'))
    with pytest.raises(ValueError, match='SHA-256'):
        audit.audit_artifact(path, prepared[2].iloc[1].to_dict(), schema_path=schema)


def test_wrong_feature_order_and_matrix_mismatch_are_reported(tmp_path, prepared):
    bundle, path = _save_bundle(tmp_path, prepared)
    names = bundle / 'feature_names.json'
    names.write_text(json.dumps(list(reversed(prepared[0].get_feature_names_out().tolist()))))
    with pytest.raises(ValueError, match='feature order'):
        audit.audit_artifact(path, prepared[2].iloc[1].to_dict(), feature_names_path=names)
    matrix = sparse.load_npz(bundle / 'X_validation.npz').toarray()
    matrix[0, 0] += 1
    sparse.save_npz(bundle / 'X_validation.npz', sparse.csr_matrix(matrix))
    output = tmp_path / 'mismatch.json'
    assert audit.main(['--preprocessor', str(path), '--data-dir', str(bundle), '--output', str(output)]) == 2
    assert json.loads(output.read_text())['validation_matrix_parity']['passed'] is False


def test_explicit_json_input_and_no_input_overwrite(tmp_path, prepared):
    _, path = _save_bundle(tmp_path, prepared)
    source = tmp_path / 'intake.json'
    source.write_text(json.dumps(prepared[2].iloc[1].to_dict()))
    output = tmp_path / 'explicit.json'
    assert audit.main(['--preprocessor', str(path), '--input-json', str(source), '--output', str(output)]) == 0
    report = json.loads(output.read_text())
    assert report['input_source']['kind'] == 'explicit_input_json'
    assert 'validation_matrix_parity' not in report
    with pytest.raises(ValueError, match='overwrite'):
        audit.main(['--preprocessor', str(path), '--input-json', str(source), '--output', str(source)])
