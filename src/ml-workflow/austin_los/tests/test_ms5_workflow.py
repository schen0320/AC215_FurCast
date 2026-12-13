"""Behavior tests: no network, paid jobs, historical targets or deployments."""
import importlib.util
import json
from pathlib import Path
import sys

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from los_cox_data import ms5_data as data
import run_ms5 as workflow
from los_cox.promotion import gate
from los_cox_deploy.release import FILES, sha256, verify_release


def policy():
    return workflow.load_policy(HERE / 'configs/ms5.json')['cohorts']


@pytest.fixture
def fixture(tmp_path):
    raw = tmp_path / 'raw'
    workflow.simulate(raw)
    frames, _ = data.read_current(raw)
    ids = tmp_path / 'ids.csv'
    ids.write_text('episode_id\n')
    x, y, audit = data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    return raw, frames, ids, x, y, audit


def test_metadata_order_and_duplicates_do_not_retrain(fixture):
    raw, _, ids, x, y, _ = fixture
    path = raw / f'{data.INTAKES}.json'
    rows = json.loads(path.read_text())
    for row in rows:
        row['timestamp'] = 'updated'
        row['name_at_intake'] = 'irrelevant'
    path.write_text(json.dumps(list(reversed(rows)) + [rows[0]]))
    frames, audit = data.read_current(raw)
    xx, yy, _ = data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    assert data.effective_hash(x, y) == data.effective_hash(xx, yy)
    assert audit[data.INTAKES]['duplicates_removed'] == 1


def test_meaningful_update_changes_hash(fixture):
    raw, _, ids, x, y, _ = fixture
    path = raw / f'{data.INTAKES}.json'
    rows = json.loads(path.read_text())
    animal = y.loc[y.split.eq('train')].iloc[0].animal_id
    next(row for row in rows if row['animal_id'] == animal)['primary_color'] = 'White'
    path.write_text(json.dumps(rows))
    frames, _ = data.read_current(raw)
    xx, yy, _ = data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    assert data.effective_hash(x, y) != data.effective_hash(xx, yy)


def test_invalid_outcome_fails(fixture):
    raw, *_ = fixture
    path = raw / f'{data.OUTCOMES}.json'
    rows = json.loads(path.read_text())
    rows[0]['outcome_status'] = 'new unknown value'
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match='Unknown outcome'):
        data.read_current(raw)


def test_new_window_blocks_in_2026(fixture):
    _, frames, ids, *_ = fixture
    with pytest.raises(data.InsufficientData, match='no mature independent'):
        data.cohorts(frames, '2026-12-07T12:00:00-06:00', policy(), ids)


def test_historical_animals_excluded_and_p99_train_only(fixture):
    _, frames, ids, x, y, audit = fixture
    animal = y.iloc[0].animal_id
    ids.write_text(f'episode_id\naustin_current:{animal}:2026-08-01T00:00:00-05:00\n')
    xx, yy, _ = data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    assert animal not in set(yy.animal_id)
    assert yy.groupby('animal_id').split.nunique().max() == 1
    # A future outcome correction cannot influence train filtering or train p99.
    outcomes = frames[data.OUTCOMES].copy()
    changed = outcomes.animal_id.eq('sim-2-0')
    outcomes.loc[changed, 'outcome_date'] = '2027-12-29T00:00:00'
    frames = {**frames, data.OUTCOMES: outcomes}
    ids.write_text('episode_id\n')
    _, newer, report = data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    assert report['train_adoption_p99'] == audit['train_adoption_p99']
    pd.testing.assert_frame_equal(y.loc[y.split.eq('train')], newer.loc[newer.split.eq('train')])


def scores():
    old = {'cox_cs': {}, 'lgbm': {}}
    for day in (0, 30):
        old['cox_cs'].update({f'd{day}/c_index': .6, f'd{day}/median_exceed_rate': .45})
        old['lgbm'].update({f'd{day}/brier_adopt_30d': .18, f'd{day}/bss_adopt_30d': .2,
                            f'd{day}/citl_adopt_30d': .03})
    new = json.loads(json.dumps(old))
    new['lgbm']['d0/brier_adopt_30d'] = .17
    return new, old


def test_gate_pass_fail_missing_and_simulation():
    new, old = scores()
    assert gate(new, old, compatible=True, simulated=False)['eligible_for_deployment']
    assert not gate(new, old, compatible=True, simulated=True)['eligible_for_deployment']
    assert not gate(new, None, compatible=True, simulated=False)['policy_passed']
    new['lgbm']['d30/brier_adopt_30d'] = .19
    assert not gate(new, old, compatible=True, simulated=False)['policy_passed']
    new['lgbm']['d30/brier_adopt_30d'] = float('nan')
    assert not gate(new, old, compatible=True, simulated=False)['policy_passed']
    del new['cox_cs']['d0/c_index']
    assert not gate(new, old, compatible=True, simulated=False)['policy_passed']


def test_checksum_corruption_blocks_loading(tmp_path):
    models = {}
    for name in ('cox_cs', 'lgbm'):
        directory = tmp_path / name
        directory.mkdir()
        for file in FILES:
            (directory / file).write_text('not deserialized in this test')
        models[name] = {'directory': name, 'sha256': {f: sha256(directory / f) for f in FILES}}
    manifest = tmp_path / 'release.json'
    manifest.write_text(json.dumps({'models': models}))
    verify_release(manifest)
    (tmp_path / 'cox_cs/model.joblib').write_text('corrupt')
    with pytest.raises(ValueError, match='checksum'):
        verify_release(manifest)


def test_local_concurrency_lock(tmp_path):
    with workflow.lock(tmp_path):
        with pytest.raises(RuntimeError, match='Another'):
            with workflow.lock(tmp_path):
                pass


def test_collector_paginates_and_detects_truncation(monkeypatch):
    spec = importlib.util.spec_from_file_location('ms5_fetch', workflow.REPO / 'src/data-collector/austin_los/fetch_public.py')
    fetch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch)
    calls = []
    def get(url):
        calls.append(url)
        return b'[{}, {}]' if len(calls) < 3 else b'[{}]'
    monkeypatch.setattr(fetch, 'get', get)
    assert len(fetch.download_rows('https://example.invalid', 5, 2)) == 5
    assert '%24offset=2' in calls[1]
    monkeypatch.setattr(fetch, 'get', lambda url: b'[]')
    with pytest.raises(RuntimeError, match='Truncated'):
        fetch.download_rows('https://example.invalid', 5, 2)


def test_training_failure_preserves_state_and_approved(tmp_path, monkeypatch):
    from los_cox.scripts import train
    root = tmp_path / 'simulated'
    root.mkdir()
    for name in ('completed.json', 'approved.json'):
        (root / name).write_text('{"fingerprint":"old","run_id":"previous"}')
    before = {p.name: p.read_bytes() for p in root.glob('*.json')}
    def fail(*args, **kwargs):
        raise RuntimeError('injected training failure')
    monkeypatch.setattr(train, 'run', fail)
    with pytest.raises(RuntimeError, match='injected'):
        workflow.main(['--mode', 'simulated', '--workdir', str(tmp_path)])
    for name, content in before.items():
        assert (root / name).read_bytes() == content
    assert json.loads((root / 'latest.json').read_text())['status'] == 'failed'


def test_unrelated_code_is_outside_fingerprint():
    assert 'src/frontend-app' not in workflow.CODE_PATHS
    assert 'src/model-training/pawpularity' not in workflow.CODE_PATHS
    assert 'src/model-training/austin_los' in workflow.CODE_PATHS


def test_invalid_ingestion_does_not_advance_state(tmp_path, monkeypatch):
    root = tmp_path / 'simulated'
    root.mkdir()
    checkpoint = root / 'ingestion.json'
    checkpoint.write_text('{"run_id":"previous"}')
    def fail(*args, **kwargs):
        raise ValueError('invalid source')
    monkeypatch.setattr(workflow, 'read_current', fail)
    with pytest.raises(ValueError, match='invalid source'):
        workflow.main(['--mode', 'simulated', '--workdir', str(tmp_path)])
    assert json.loads(checkpoint.read_text()) == {'run_id': 'previous'}


def test_new_cohorts_reuse_legacy_adapter_without_changing_promotion(fixture, tmp_path):
    from los_cox_data.build_combined import build_combined
    raw, _, _, x, y, audit = fixture
    current = tmp_path / 'current'
    data.export_bundle(x, y, current, audit)
    intakes = [dict(animal_id='A000001', datetime='2024-01-01T12:00:00', animal_type='Dog',
                    intake_type='Stray', intake_condition='Normal', sex_upon_intake='Intact Male',
                    breed='Mixed', color='Black', age_upon_intake='2 years')]
    outcomes = [dict(animal_id='A000001', datetime='2024-01-12T12:00:00', outcome_type='Adoption')]
    (raw / 'wter-evkm.json').write_text(json.dumps(intakes))
    (raw / '9t4d-g238.json').write_text(json.dumps(outcomes))
    out = tmp_path / 'combined'
    report = build_combined(raw, current, out)
    assert report['plan']['train_origin_event_counts']['legacy']['rows'] == 1
    for split in ('validation', 'test'):
        assert (out / f'labels_{split}.csv').read_bytes() == (current / f'labels_{split}.csv').read_bytes()


def test_approved_quarantine_removes_whole_animal_from_both_sources(fixture):
    raw, *_ = fixture
    path = raw / f'{data.OUTCOMES}.json'
    rows = json.loads(path.read_text())
    known = rows[0]['animal_id']
    conflict = rows[1]['animal_id']
    rows[0]['outcome_status'] = 'Unresolved File'
    rows.append({**rows[1], 'outcome_status': 'Transfer Out'})
    path.write_text(json.dumps(rows))
    frames, audit = data.read_current(raw)
    for frame in frames.values():
        assert known not in set(frame.animal_id)
        assert conflict not in set(frame.animal_id)
    assert audit['quarantined_animals'] == 2
    assert audit[data.OUTCOMES]['quarantined_status_counts'] == {'Unresolved File': 1}
    assert audit[data.OUTCOMES]['conflicting_episode_rows'] == 2


def test_bad_timeline_is_quarantined_not_clamped_into_a_label(fixture):
    raw, *_ = fixture
    path = raw / f'{data.OUTCOMES}.json'
    rows = json.loads(path.read_text())
    animal = rows[0]['animal_id']
    rows[0]['outcome_date'] = '2020-01-01T00:00:00'
    rows[0]['days_in_shelter'] = -1
    path.write_text(json.dumps(rows))
    frames, audit = data.read_current(raw)
    assert audit[data.OUTCOMES]['invalid_timeline_rows'] == 1
    assert audit[data.OUTCOMES]['invalid_duration_rows'] == 1
    assert all(animal not in set(frame.animal_id) for frame in frames.values())


def test_batch_is_fixed_across_days_and_blocks_source_corrections(fixture, tmp_path):
    from los_cox_data.batches import freeze, reserve, check_available
    _, frames, ids, x, y, audit = fixture
    xx, yy, newer = data.cohorts(frames, '2028-01-15T00:00:00-06:00', policy(), ids)
    assert newer['batch_id'] == audit['batch_id'] == '2027-09'
    assert data.effective_hash(x, y) == data.effective_hash(xx, yy)
    manifest = freeze(tmp_path / 'batches', x, y, audit)
    assert freeze(tmp_path / 'batches', xx, yy, newer) == manifest
    reserve(manifest, 'candidate-1')
    with pytest.raises(data.InsufficientData, match='consumed'):
        check_available(manifest)
    check_available(manifest, simulated=True)
    changed = y.copy()
    changed.loc[changed.split.eq('test'), 'time'] += 1
    with pytest.raises(data.InsufficientData, match='frozen_batch_changed'):
        freeze(tmp_path / 'batches', x, changed, audit)


def test_fit_provenance_blocks_overlap_and_missing(fixture, tmp_path):
    from los_cox.promotion import check_fit_overlap
    from los_cox.retrain import animal_token
    _, _, _, _, y, _ = fixture
    labels = y.loc[y.split.eq('test')]
    with pytest.raises(ValueError, match='provenance required'):
        check_fit_overlap({'cox_cs': tmp_path}, labels)
    file = tmp_path / 'fit_provenance.json'
    file.write_text(json.dumps({'complete': True, 'train_validation_animal_sha256': [animal_token(labels.iloc[0].animal_id)]}))
    with pytest.raises(ValueError, match='overlap'):
        check_fit_overlap({'cox_cs': tmp_path}, labels)
    file.write_text(json.dumps({'complete': True, 'train_validation_animal_sha256': [animal_token('different-animal')]}))
    check_fit_overlap({'cox_cs': tmp_path}, labels)


def test_ms5_pipeline_compiles_task_owned_modules(tmp_path):
    import subprocess
    import yaml
    out = tmp_path / 'pipeline.yaml'
    subprocess.run([sys.executable, str(HERE / 'cli.py'), '--pipeline', '--compile-only', '--output', str(out)], check=True)
    doc = yaml.safe_load(out.read_text())
    tasks = doc['root']['dag']['tasks']
    assert set(tasks) == {'collect-data', 'preprocess', 'train-models', 'validate-release', 'archive-release'}
    modules = {v['container']['command'][2] for v in doc['deploymentSpec']['executors'].values()}
    assert modules == {'austin_los.ms5_task', 'los_cox_data.ms5_task', 'los_cox.retrain',
                       'los_cox_deploy.release', 'los_cox_deploy.archive_task'}
    for spec in doc['deploymentSpec']['executors'].values():
        assert spec['container']['image'] == "{{$.inputs.parameters['image']}}"
    assert tasks['train-models']['inputs']['artifacts']['prepared']['taskOutputArtifact']['producerTask'] == 'preprocess'


def test_old_snapshot_cannot_gain_followup_by_advancing_clock(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({'complete': True, 'tables': [
        {'dataset_id': name, 'retrieved_at': '2026-10-01T12:00:00+00:00'}
        for name in (data.INTAKES, data.OUTCOMES)]}))
    assert data.source_asof(tmp_path).startswith('2026-10-01')
    with pytest.raises(ValueError, match='refresh the snapshot'):
        data.source_asof(tmp_path, '2026-12-01T12:00:00+00:00')


def test_compact_batch_state_survives_ci_without_individual_ids(fixture, tmp_path):
    from los_cox_data.batches import freeze
    _, _, _, x, y, audit = fixture
    manifest = freeze(tmp_path, x, y, audit)
    state = json.loads(manifest.with_name('state.json').read_text())
    assert set(state) == {'batch_id', 'manifest_hash'}
    manifest.unlink()  # emulate CI restoring compact state only
    changed = y.copy()
    changed.loc[changed.split.eq('test'), 'time'] += 1
    with pytest.raises(data.InsufficientData, match='frozen_batch_changed'):
        freeze(tmp_path, x, changed, audit)


def test_archive_failure_does_not_advance_completed_or_approved(tmp_path, monkeypatch):
    root = tmp_path / 'simulated'
    root.mkdir()
    for name in ('completed.json', 'approved.json'):
        (root / name).write_text('{"run_id":"previous"}')
    monkeypatch.setattr(workflow, 'train_pair', lambda *args: {})
    def evaluate(current, models, run, **kwargs):
        (run / 'release.json').write_text('{}')
        return {'eligible_for_deployment': False}, {'production_deployed': False}, {'passed': True}
    monkeypatch.setattr(workflow, 'evaluate', evaluate)
    def fail(*args):
        raise RuntimeError('injected upload failure')
    monkeypatch.setattr(workflow, 'publish', fail)
    with pytest.raises(RuntimeError, match='upload failure'):
        workflow.main(['--mode', 'simulated', '--workdir', str(tmp_path), '--gcs-prefix', 'gs://unused/austin'])
    assert json.loads((root / 'completed.json').read_text()) == {'run_id': 'previous'}
    assert json.loads((root / 'approved.json').read_text()) == {'run_id': 'previous'}
    assert json.loads((root / 'latest.json').read_text())['status'] == 'archive_failed'


def test_replay_uses_past_window_without_reclassifying_history(fixture):
    _, frames, ids, _, y, _ = fixture
    animal = y.loc[y.split.eq('test')].iloc[0].animal_id
    ids.write_text(f'episode_id\naustin_current:{animal}:2027-09-01\n')
    config = {**policy(), 'promotion_not_before': '2028-02-01T00:00:00-06:00'}
    with pytest.raises(data.InsufficientData):
        data.cohorts(frames, '2028-01-01T00:00:00-06:00', config, ids)
    config['evaluation_purpose'] = 'historical-replay'
    _, labels, audit = data.cohorts(frames, '2028-01-01T00:00:00-06:00', config, ids)
    assert animal in set(labels.loc[labels.split.eq('test')].animal_id)
    assert animal not in set(labels.loc[~labels.split.eq('test')].animal_id)
    assert 'HISTORICAL' in audit['split_roles']['test']
    assert pd.Timestamp(audit['as_of']) <= pd.Timestamp('2028-01-01T00:00:00-06:00')
    config['batch_month'] = '2028-01'
    with pytest.raises(data.InsufficientData):
        data.cohorts(frames, '2028-01-01T00:00:00-06:00', config, ids)


def test_historical_reference_incomplete_provenance_still_checks_overlap(fixture, tmp_path):
    from los_cox.promotion import check_fit_overlap
    from los_cox.retrain import animal_token
    labels = fixture[4].loc[fixture[4].split.eq('test')]
    path = tmp_path / 'fit_provenance.json'
    path.write_text(json.dumps({'complete': False, 'train_validation_animal_sha256': []}))
    with pytest.raises(ValueError, match='incomplete'):
        check_fit_overlap({'cox_cs': tmp_path}, labels)
    check_fit_overlap({'cox_cs': tmp_path}, labels, allow_incomplete=True)
    path.write_text(json.dumps({'complete': False, 'train_validation_animal_sha256': [animal_token(labels.iloc[0].animal_id)]}))
    with pytest.raises(ValueError, match='overlap'):
        check_fit_overlap({'cox_cs': tmp_path}, labels, allow_incomplete=True)


def test_support_error_explains_historical_exclusions(fixture):
    _, frames, ids, _, y, _ = fixture
    animals = sorted(set(y.loc[y.split.eq('test')].animal_id))
    ids.write_text('episode_id\n' + ''.join(f'austin_current:{a}:2027-09-01\n' for a in animals))
    with pytest.raises(data.InsufficientData, match='test: missing rows') as caught:
        data.cohorts(frames, '2028-01-01T00:00:00-06:00', policy(), ids)
    detail = caught.value.details['test']
    assert detail['historical_test_rows_removed'] > 0
    assert detail['rows_after_animal_isolation'] < policy()['minimum_rows']
    assert 'event_counts' in detail
