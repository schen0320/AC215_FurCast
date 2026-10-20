"""Austin pipeline regressions. Fixtures are not acquired source data."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from los_cox_data.furcast_data import CURRENT_CUTOFFS
from los_cox_data.run_data_pipeline import main


def invoke(args):
    with patch('sys.argv', ['run_data_pipeline.py', *map(str, args)]):
        main()


def test_empty_clone_cannot_claim_completed_data(tmp_path, capsys):
    with pytest.raises(SystemExit):
        invoke(['--data-root', tmp_path/'raw', '--reference-results', tmp_path/'prior', '--out', tmp_path/'out'])
    status = json.loads((tmp_path/'out/run_status.json').read_text())
    assert status['completed_stages'] == 0
    assert not status['all_components_complete']
    for era in ('legacy', 'current'):
        assert status['components'][f'austin_{era}']['execution'] == 'missing_input'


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
    with patch('los_cox_data.run_data_pipeline.subprocess.run') as run:
        invoke(['--data-root', data, '--out', tmp_path/'out'])

    commands = [call.args[0] for call in run.call_args_list]
    exports = {command[2].rsplit('.', 1)[-1] + '.py': command for command in commands
               if command[2] in {'los_cox_data.export_austin_arrays', 'los_cox_data.export_competing_arrays'}}
    assert 'export_austin_arrays.py' in exports
    assert 'export_competing_arrays.py' in exports
    assert all(command[1] == '-m' for command in commands)
    legacy_build = next(command for command in commands if command[2] == 'los_cox_data.furcast_data'
                        and 'legacy' in command)
    current_build = next(command for command in commands if command[2] == 'los_cox_data.furcast_data'
                         and 'current' in command)
    assert '--validation-start' in legacy_build
    assert '--validation-start' not in current_build
    assert current_build[current_build.index('--cutoff')+1] == CURRENT_CUTOFFS['test']
    output_path = exports['export_competing_arrays.py'][exports['export_competing_arrays.py'].index('--out')+1]
    assert Path(output_path).resolve() == (tmp_path/'out/austin_current_competing').resolve()
