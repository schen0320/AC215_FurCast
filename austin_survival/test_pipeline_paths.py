"""Repository handoff regressions. Fixtures are not acquired source data."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from furcast_data import CURRENT_CUTOFFS
from run_data_pipeline import main


def invoke(args):
    with patch('sys.argv', ['run_data_pipeline.py', *map(str, args)]):
        main()


def test_empty_clone_cannot_claim_completed_data(tmp_path, capsys):
    with pytest.raises(SystemExit):
        invoke(['--data-root', tmp_path/'raw', '--reference-results', tmp_path/'prior', '--out', tmp_path/'out'])
    status = json.loads((tmp_path/'out/run_status.json').read_text())
    assert status['completed_stages'] == 0
    assert not status['all_components_complete']
    assert status['components']['pawpularity']['execution'] == 'missing_input'


def test_partial_austin_snapshot_fails_before_output(tmp_path):
    (tmp_path/'wter-evkm.json').write_text('[]')
    with pytest.raises(SystemExit):
        invoke(['--data-root', tmp_path, '--out', tmp_path/'out'])
    assert not (tmp_path/'out').exists()


def test_current_uses_competing_export_legacy_keeps_binary_export(tmp_path, capsys):
    data = tmp_path/'raw'
    data.mkdir()
    for name in ('wter-evkm.json', '9t4d-g238.json', 'pyqf-r2dc.json', 'gsvs-ypi7.json'):
        (data/name).write_text('[]')
    with patch('run_data_pipeline.subprocess.run') as run:
        invoke(['--data-root', data, '--out', tmp_path/'out'])

    commands = [call.args[0] for call in run.call_args_list]
    exports = {Path(command[1]).name: command for command in commands
               if Path(command[1]).name in {'export_austin_arrays.py', 'export_competing_arrays.py'}}
    assert 'export_austin_arrays.py' in exports
    assert 'export_competing_arrays.py' in exports
    legacy_build = next(command for command in commands if Path(command[1]).name == 'furcast_data.py'
                        and 'legacy' in command)
    current_build = next(command for command in commands if Path(command[1]).name == 'furcast_data.py'
                         and 'current' in command)
    assert '--validation-start' in legacy_build
    assert '--validation-start' not in current_build
    assert current_build[current_build.index('--cutoff')+1] == CURRENT_CUTOFFS['test']
    output_path = exports['export_competing_arrays.py'][exports['export_competing_arrays.py'].index('--out')+1]
    assert Path(output_path).resolve() == (tmp_path/'out/austin_current_competing').resolve()


def test_paw_cannot_skip_missing_cross_source_fingerprints(tmp_path):
    (tmp_path/'train').mkdir()
    (tmp_path/'train.csv').write_text('Id,Pawpularity\n')
    with pytest.raises(SystemExit):
        invoke(['--skip-austin', '--data-root', tmp_path/'absent', '--pawpularity-raw', tmp_path,
                '--reference-results', tmp_path/'absent', '--out', tmp_path/'out'])
    assert not (tmp_path/'out').exists()


def test_joint_run_uses_new_breed_fingerprints(tmp_path, capsys):
    data = tmp_path/'data'
    data.mkdir()
    for name in ('oxford_annotations.tar.gz', 'oxford_images.tar.gz'):
        (data/name).touch()
    stanford = tmp_path/'stanford'
    stanford.mkdir()
    for name in ('images.tar', 'annotation.tar', 'lists.tar', 'download_manifest.json'):
        (stanford/name).touch()
    pf = tmp_path/'pf'
    pf.mkdir()
    for name in ('train', 'test', 'train_images', 'test_images'):
        (pf/name).mkdir()
    for name in ('train/train.csv', 'test/test.csv', 'breed_labels.csv', 'color_labels.csv', 'state_labels.csv'):
        (pf/name).touch()
    with patch('run_data_pipeline.subprocess.run') as run:
        invoke(['--skip-austin', '--data-root', data, '--out', tmp_path/'out',
                '--oxford-images', data/'oxford_images.tar.gz', '--stanford-raw', stanford,
                '--petfinder-raw', pf])
    command = next(c.args[0] for c in run.call_args_list if c.args[0][1].endswith('find_petfinder_duplicates.py'))
    manifest = command[command.index('--breed-manifest')+1]
    assert Path(manifest).resolve() == (tmp_path/'out/stanford_dogs/joint_duplicate_split_guard.csv').resolve()
