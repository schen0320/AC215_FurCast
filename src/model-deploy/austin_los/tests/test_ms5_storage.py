"""Storage protocol tests use a stateful in-memory GCS double, never credentials."""
import json
from pathlib import Path
from google.api_core.exceptions import PreconditionFailed
import pytest
from los_cox_deploy.storage import publish, restore, seal, claim_batch


class Blob:
    def __init__(self, store, name):
        self.store, self.name, self.generation = store, name, None
    def upload_from_filename(self, path, **kwargs):
        self.upload_from_string(Path(path).read_bytes(), **kwargs)
    def upload_from_string(self, payload, **kwargs):
        assert kwargs['if_generation_match'] == 0
        if self.name in self.store:
            raise PreconditionFailed('exists')
        self.store[self.name] = payload.encode() if isinstance(payload, str) else payload
        self.generation = 1
    def reload(self):
        assert self.name in self.store
        self.generation = 1
    def download_as_bytes(self, **kwargs):
        assert kwargs['if_generation_match'] == 1
        return self.store[self.name]
    def download_to_file(self, stream, **kwargs):
        stream.write(self.download_as_bytes(**kwargs))
    def download_to_filename(self, path, **kwargs):
        Path(path).write_bytes(self.download_as_bytes(**kwargs))


class Client:
    def __init__(self):
        self.objects = {}
    def bucket(self, name):
        assert name == 'test-bucket'
        return self
    def blob(self, name):
        return Blob(self.objects, name)


def test_archive_roundtrip_retry_conflict_and_commit_marker(tmp_path):
    client = Client()
    run = tmp_path / 'run'
    (run / 'raw').mkdir(parents=True)
    (run / 'raw/data.json').write_text('[{"source":"fictional"}]')
    (run / 'run.json').write_text('{"status":"blocked"}')
    uri = 'gs://test-bucket/austin/ms5/simulated/runs/one'
    result = publish(run, uri, client)
    assert result['status'] == 'gcs_roundtrip_verified'
    assert list(client.objects)[-1].endswith('/archive-manifest.json')
    publish(run, uri, client)  # idempotent only when all bytes match
    out = restore(uri, tmp_path / 'restored', client)
    assert (out / 'raw/data.json').read_bytes() == (run / 'raw/data.json').read_bytes()
    client.objects['austin/ms5/simulated/runs/one/raw/data.json'] = b'corrupted'
    with pytest.raises(ValueError, match='conflict or corruption'):
        publish(run, uri, client)
    with pytest.raises(ValueError, match='checksum'):
        restore(uri, tmp_path / 'bad', client)


def test_partial_upload_has_no_commit_marker(tmp_path):
    client = Client()
    run = tmp_path / 'run'
    run.mkdir()
    (run / 'data.json').write_text('new')
    client.objects['archive/data.json'] = b'conflict'
    with pytest.raises(ValueError):
        publish(run, 'gs://test-bucket/archive', client)
    assert 'archive/archive-manifest.json' not in client.objects


def test_sealed_archive_detects_local_edits(tmp_path):
    (tmp_path / 'data.json').write_text('first')
    seal(tmp_path)
    (tmp_path / 'data.json').write_text('changed')
    with pytest.raises(ValueError, match='Sealed'):
        seal(tmp_path)


def test_remote_claim_is_exclusive():
    client = Client()
    claim_batch('gs://test-bucket/austin/ms5/real', '2027-01', 'first', client)
    with pytest.raises(ValueError, match='already consumed'):
        claim_batch('gs://test-bucket/austin/ms5/real', '2027-01', 'second', client)


def test_restore_rejects_path_escape(tmp_path):
    client = Client()
    client.objects['archive/archive-manifest.json'] = json.dumps({'files': {'../escape': {}}}).encode()
    with pytest.raises(ValueError, match='Unsafe'):
        restore('gs://test-bucket/archive', tmp_path / 'out', client)
    assert not (tmp_path / 'escape').exists()


def test_release_gate_includes_uncertainty_and_reserves_before_scoring(tmp_path, monkeypatch):
    from los_cox_deploy import release
    from los_cox import promotion
    models = {}
    for name in ('cox_cs', 'lgbm'):
        path = tmp_path / name
        path.mkdir()
        for file in release.FILES:
            (path / file).write_text('{}')
        models[name] = path
    baseline = tmp_path / 'baseline.json'
    baseline.write_text(json.dumps({'simulated': False, 'baseline_verified': True, 'models': {
        name: {'directory': name, 'sha256': {f: release.sha256(path / f) for f in release.FILES}}
        for name, path in models.items()}}))
    current = tmp_path / 'current'
    current.mkdir()
    (current / 'labels_test.csv').write_text('animal_id\nnew-animal\n')
    monkeypatch.setattr(release, 'smoke', lambda models: {'passed': True})
    monkeypatch.setattr(promotion, 'check_fit_overlap', lambda *args: None)
    new, old = {'cox_cs': {}, 'lgbm': {}}, {'cox_cs': {}, 'lgbm': {}}
    for day in (0, 30):
        for scores in (new, old):
            scores['cox_cs'].update({f'd{day}/c_index': .7, f'd{day}/median_exceed_rate': .5})
            scores['lgbm'].update({f'd{day}/brier_adopt_30d': .2, f'd{day}/bss_adopt_30d': .1, f'd{day}/citl_adopt_30d': .01})
        new['lgbm'][f'd{day}/brier_adopt_30d'] = .18
    for passed, replay in ((False, False), (True, False), (True, True)):
        events = []
        values = iter([new, old])
        def score(*args, **kwargs):
            assert events == ['reserved']
            return next(values)
        monkeypatch.setattr(promotion, 'score', score)
        monkeypatch.setattr(promotion, 'paired_brier_uncertainty', lambda *a, **k: {'passed': passed})
        out = tmp_path / f'{passed}-{replay}'
        decision, deployment, _ = release.evaluate(current, models, out,
            metadata={'simulated': False, 'evaluation_purpose': 'historical-replay' if replay else 'promotion'}, incumbent_path=baseline,
            before_score=lambda: events.append('reserved'))
        assert decision['eligible_for_deployment'] is (passed and not replay)
        assert deployment['production_deployed'] is False
