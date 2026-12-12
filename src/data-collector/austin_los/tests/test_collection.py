"""Offline snapshot validation; no public API or GCS calls."""
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from austin_los.ms5_task import acquire
from austin_los.snapshots import sha256


def snapshot(root):
    root.mkdir()
    tables = []
    for name in ('pyqf-r2dc', 'gsvs-ypi7', 'wter-evkm', '9t4d-g238'):
        path = root / (name + '.json')
        path.write_text('[]')
        tables.append({'dataset_id': name, 'sha256': sha256(path), 'retrieved_at': '2026-12-08T00:00:00Z'})
    (root / 'manifest.json').write_text(json.dumps({'complete': True, 'tables': tables}))
    (root / 'pyqf-r2dc_metadata.json').write_text('{"rowsUpdatedAt":123}')


def test_offline_snapshot_preserves_metadata(tmp_path):
    source = tmp_path / 'source'
    snapshot(source)
    acquire(tmp_path / 'out', raw_dir=source)
    assert (tmp_path / 'out/manifest.json').read_bytes() == (source / 'manifest.json').read_bytes()
    assert (tmp_path / 'out/pyqf-r2dc_metadata.json').is_file()


def test_offline_corruption_blocks_copy(tmp_path):
    source = tmp_path / 'source'
    snapshot(source)
    (source / 'gsvs-ypi7.json').write_text('[{}]')
    with pytest.raises(ValueError, match='checksum'):
        acquire(tmp_path / 'out', raw_dir=source)
    assert not (tmp_path / 'out').exists()


def test_incomplete_snapshot_blocks_copy(tmp_path):
    source = tmp_path / 'source'
    snapshot(source)
    (source / 'manifest.json').write_text('{"complete":false}')
    with pytest.raises(ValueError, match='incomplete'):
        acquire(tmp_path / 'out', raw_dir=source)
