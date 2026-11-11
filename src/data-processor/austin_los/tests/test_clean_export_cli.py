"""CLI guard/exit tests only; mocked preflight is not a real identity approval."""
import json
import sys

import pytest

from los_cox_data import export_clean_competing as cli


@pytest.fixture
def invocation(tmp_path, monkeypatch):
    legacy, frozen, history_dir = [tmp_path / name for name in ('legacy', 'frozen', 'history')]
    for path in (legacy, frozen, history_dir):
        path.mkdir()
    history = history_dir / 'reference.csv'
    history.write_text('read-only history sentinel')
    config = tmp_path / 'config.json'
    config.write_text('{}')
    paths = {'legacy': legacy, 'frozen': frozen, 'history': history,
             'out': tmp_path / 'new-C', 'config': config, 'report': tmp_path / 'receipt.json'}
    args = ['export_clean_competing', '--legacy-dir', str(legacy), '--frozen-dir', str(frozen),
            '--history', str(history), '--out', str(paths['out']),
            '--config', str(config), '--report', str(paths['report'])]
    monkeypatch.setattr(sys, 'argv', args)
    return paths


def blocked_result():
    return {'status': 'needs_identity_rule', 'training_ready': False,
            'included_legacy_train': 0, 'legacy_assignment_counts': {'unassigned': 1},
            'preprocessor_fit_called': False, 'new_C_artifact_generated': False}


def replace_option(monkeypatch, name, value):
    args = sys.argv.copy()
    args[args.index(name) + 1] = str(value)
    monkeypatch.setattr(sys, 'argv', args)


def test_help_is_parser_only_and_does_not_start_export(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['export_clean_competing', '--help'])
    monkeypatch.setattr(cli, 'export_training_bundle', lambda *a, **k: pytest.fail('export was called'))
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 0
    help_text = capsys.readouterr().out
    assert '--identity-links' in help_text and '--report' in help_text


def test_missing_required_argument_has_parser_exit_two(invocation, monkeypatch):
    args = sys.argv.copy()
    del args[args.index('--report'):]
    monkeypatch.setattr(sys, 'argv', args)
    monkeypatch.setattr(cli, 'export_training_bundle', lambda *a, **k: pytest.fail('export was called'))
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    assert not invocation['out'].exists()


@pytest.mark.parametrize('location', ['existing', 'legacy', 'frozen', 'history', 'output'])
def test_report_guard_runs_before_input_or_config_read(invocation, monkeypatch, location):
    paths = invocation
    if location == 'existing':
        report = paths['report']
        report.write_bytes(b'keep existing receipt')
    else:
        parent = paths['history'].parent if location == 'history' else paths[location if location != 'output' else 'out']
        report = parent / 'new-receipt.json'
    replace_option(monkeypatch, '--report', report)
    paths['config'].unlink()  # A path error must precede even config parsing.
    monkeypatch.setattr(cli, 'export_training_bundle', lambda *a, **k: pytest.fail('export was called'))
    with pytest.raises(ValueError, match='Report must be'):
        cli.main()
    if location == 'existing':
        assert report.read_bytes() == b'keep existing receipt'
    else:
        assert not report.exists()
    assert not paths['out'].exists()
    assert paths['history'].read_text() == 'read-only history sentinel'


def test_dangling_report_symlink_is_rejected_before_export(invocation, tmp_path, monkeypatch):
    target = tmp_path / 'uncreated-external-receipt.json'
    invocation['report'].symlink_to(target)
    monkeypatch.setattr(cli, 'export_training_bundle', lambda *a, **k: pytest.fail('export was called'))
    with pytest.raises(ValueError, match='Report must be'):
        cli.main()
    assert invocation['report'].is_symlink()
    assert not target.exists()


def test_dangling_output_symlink_is_rejected_before_reading_sources(invocation, tmp_path, monkeypatch):
    target = tmp_path / 'uncreated-output'
    invocation['out'].symlink_to(target)
    monkeypatch.setattr(cli, 'verify_clean_inputs', lambda *a, **k: pytest.fail('inputs were read'))
    with pytest.raises(ValueError, match='Output already exists'):
        cli.main()
    assert invocation['out'].is_symlink()
    assert not target.exists()
    assert not invocation['report'].exists()


def test_blocked_preflight_writes_truthful_receipt_and_returns_exit_two(invocation, monkeypatch, capsys):
    observed = {}
    def preflight(*args, **kwargs):
        observed.update(args=args, kwargs=kwargs)
        return blocked_result()
    monkeypatch.setattr(cli, 'export_training_bundle', preflight)
    assert cli.main() == 2
    receipt = json.loads(invocation['report'].read_text())
    assert receipt['result'] == blocked_result()
    assert receipt['wall_seconds'] >= 0
    assert observed['kwargs']['config'] == {}
    assert observed['kwargs']['identity_links'] is None
    assert observed['kwargs']['identity_evidence'] is None
    assert not invocation['out'].exists()
    assert json.loads(capsys.readouterr().out)['training_ready'] is False


def test_exception_is_not_converted_to_success_or_a_success_receipt(invocation, monkeypatch):
    def failure(*args, **kwargs):
        raise ValueError('invalid source contract')
    monkeypatch.setattr(cli, 'export_training_bundle', failure)
    with pytest.raises(ValueError, match='invalid source contract'):
        cli.main()
    assert not invocation['report'].exists()
    assert not invocation['out'].exists()


def test_receipt_created_during_export_is_never_overwritten(invocation, monkeypatch):
    def preflight(*args, **kwargs):
        invocation['report'].write_bytes(b'concurrent-owner receipt')
        return blocked_result()
    monkeypatch.setattr(cli, 'export_training_bundle', preflight)
    with pytest.raises(FileExistsError):
        cli.main()
    assert invocation['report'].read_bytes() == b'concurrent-owner receipt'
    assert not invocation['out'].exists()
