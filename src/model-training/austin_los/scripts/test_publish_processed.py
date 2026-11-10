"""Isolated publisher tests: all git/uv/GCS commands are owned local stubs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest
from scipy import sparse
import yaml


SCRIPT = Path(__file__).with_name('publish_processed.sh')


@pytest.fixture
def publication(tmp_path):
    root = tmp_path / 'repo'
    package = root / 'src/model-training/austin_los'
    scripts = package / 'scripts'
    scripts.mkdir(parents=True)
    target_script = scripts / SCRIPT.name
    shutil.copyfile(SCRIPT, target_script)
    shutil.copyfile(SCRIPT.with_name('export_split_ids.py'), scripts / 'export_split_ids.py')
    (root / 'config').mkdir()
    (root / 'config/gcp.env').write_text('DATA_BUCKET=gs://ac215-furcast\n')
    (package / 'splits').mkdir()
    for short, episode in [('val', 'current-validation'), ('test', 'current-test')]:
        (package / f'splits/{short}_ids_v1.csv').write_text('episode_id\n' + episode + '\n')
    source = root / 'results/austin_los/combined-preview'
    source.mkdir(parents=True)
    for split in ('train', 'validation', 'test'):
        sparse.save_npz(source / f'X_{split}.npz', sparse.csr_matrix(np.ones((1, 86))))
        (source / f'labels_{split}.csv').write_text('episode_id\ncurrent-' + split + '\n')
    (source / 'intake_features.csv').write_text('episode_id,species\ncurrent-train,Dog\n')
    (source / 'labels_and_splits.csv').write_text('episode_id,split\ncurrent-train,train\n')
    (source / 'feature_names.json').write_text(json.dumps([f'column_{n}' for n in range(86)]))
    (source / 'train_fitted_preprocessor.joblib').write_bytes(b'not deserialized by publisher')
    (source / 'audit.json').write_text(json.dumps({'release_ready': False,
        'decision_confirmation': {'confirmed': False, 'reference': ''}}))
    current = source.with_name('austin_current_competing')
    shutil.copytree(source, current)
    bins = tmp_path / 'bin'
    bins.mkdir()
    log = tmp_path / 'commands.jsonl'
    for name, body in {
        'git': '''
import os,sys
a=sys.argv[1:]
if '--show-toplevel' in a: print(os.environ['STUB_REPO'])
elif 'rev-parse' in a: print('a'*40)
sys.exit(0)
''',
        'uv': '''
import json,os,sys
a=sys.argv[1:]
with open(os.environ['STUB_LOG'],'a') as f:f.write(json.dumps(['uv',*a])+'\\n')
a=a[3:]
if a[:2]==['dvc','status']:print('Data and pipelines are up to date.')
elif a and a[0]=='python':os.execv(sys.executable,[sys.executable,*a[1:]])
elif a[:2]!=['dvc','pull']:sys.exit('unexpected uv invocation')
''',
        'gsutil': '''
import json,os,sys
a=sys.argv[1:]
with open(os.environ['STUB_LOG'],'a') as f:f.write(json.dumps(['gsutil',*a])+'\\n')
if a and a[0]=='ls':
 mode=os.environ.get('STUB_DEST','absent')
 if mode=='exists':print('gs://existing/object');sys.exit(0)
 if mode=='error':print('AccessDeniedException: 403',file=sys.stderr);sys.exit(1)
 print('CommandException: One or more URLs matched no objects.',file=sys.stderr);sys.exit(1)
sys.exit('TEST GUARD: upload must never be reached')
''',
    }.items():
        path = bins / name
        path.write_text('#!' + sys.executable + '\n' + body)
        path.chmod(0o755)
    env = {**os.environ, 'PATH': str(bins) + os.pathsep + os.environ['PATH'],
           'STUB_REPO': str(root), 'STUB_LOG': str(log), 'STUB_DEST': 'absent'}
    return {'root': root, 'package': package, 'script': target_script, 'source': source,
            'current': current, 'log': log, 'env': env}


def calls(p):
    return [json.loads(line) for line in p['log'].read_text().splitlines()] if p['log'].exists() else []


def invoke(p, *args):
    return subprocess.run(['bash', str(p['script']), *args], env=p['env'], text=True,
                          capture_output=True, timeout=45)


def combined(p, *args):
    return invoke(p, 'v1', '--dataset', 'combined_competing', '--source-dir', str(p['source']), *args)


def approve(p, **extra):
    (p['source'] / 'audit.json').write_text(json.dumps({'release_ready': True,
        'decision_confirmation': {'confirmed': True, 'reference': 'SYNTHETIC FIXTURE ONLY', **extra}}))


def pointer(p, source=None):
    source = source or p['source']
    path = source.with_suffix('.dvc')
    path.write_text(yaml.safe_dump({'outs': [{'path': source.name, 'md5': 'f' * 32 + '.dir',
        'nfiles': len(list(source.iterdir())), 'size': sum(f.stat().st_size for f in source.iterdir())}]}))
    return path


def assert_no_upload(p):
    assert all(not (entry[0] == 'gsutil' and 'cp' in entry) for entry in calls(p))


def test_shell_syntax():
    assert subprocess.run(['bash', '-n', str(SCRIPT)], capture_output=True).returncode == 0


@pytest.mark.parametrize('args', [[], ['..'], ['v1', '--dataset', 'unknown'],
                                  ['v1', '--source-dir'], ['v2', '--dataset', 'combined_competing']])
def test_invalid_cli_fails_before_cloud(publication, args):
    assert invoke(publication, *args).returncode == 2
    assert calls(publication) == []


def test_old_current_one_argument_route_still_refuses_existing_destination(publication):
    publication['env']['STUB_DEST'] = 'exists'
    result = invoke(publication, 'v1')
    assert result.returncode != 0
    assert calls(publication) == [['gsutil', 'ls', 'gs://ac215-furcast/processed/austin_los/current_competing/v1/']]
    assert_no_upload(publication)


def test_explicit_current_source_requires_pointer_before_any_cloud_request(publication):
    result = invoke(publication, 'v1', '--source-dir', str(publication['source']))
    assert result.returncode == 2 and '--dvc-file' in result.stderr
    assert calls(publication) == []


def test_unconfirmed_combined_cannot_reach_cloud_or_dvc(publication):
    result = combined(publication, '--dvc-file', str(pointer(publication)))
    assert result.returncode != 0 and 'pending' in result.stderr
    assert all(entry[0] != 'gsutil' and 'dvc' not in entry for entry in calls(publication))
    assert_no_upload(publication)


def test_local_dry_run_prints_pending_manifest_and_split_ids_without_mutation(publication):
    p = publication
    before = {f.name: f.read_bytes() for f in p['source'].iterdir()}
    result = combined(p, '--dry-run')
    assert result.returncode == 2, result.stderr
    manifest = json.loads(result.stdout)
    assert manifest['dataset'] == 'austin_los/combined_competing'
    assert manifest['uri'] == 'gs://ac215-furcast/processed/austin_los/combined_competing/v1'
    assert manifest['upload_performed'] is False and manifest['dry_run'] is True
    assert 'published_at' not in manifest
    assert any('release_ready' in item for item in manifest['pending'])
    for short in ('val', 'test'):
        content = (p['package'] / f'splits/{short}_ids_v1.csv').read_bytes()
        assert manifest['split_ids'][f'splits/{short}_ids_v1.csv'] == {
            'md5': hashlib.md5(content).hexdigest(), 'sha256': hashlib.sha256(content).hexdigest(),
            'size': len(content), 'n': 1}
    assert manifest['dvc_nfiles'] == 11
    assert {'data_version', 'git_commit', 'dvc_md5', 'files', 'split_ids'} <= set(manifest)
    assert before == {f.name: f.read_bytes() for f in p['source'].iterdir()}
    assert all(entry[0] != 'gsutil' and 'dvc' not in entry for entry in calls(p))


@pytest.mark.parametrize('mode', ['exists', 'error'])
def test_approved_combined_requires_proven_destination_absence(publication, mode):
    p = publication
    approve(p)
    p['env']['STUB_DEST'] = mode
    result = combined(p, '--dvc-file', str(pointer(p)))
    assert result.returncode != 0
    assert 'refusing' in result.stderr if mode == 'exists' else 'cannot verify' in result.stderr
    assert_no_upload(p)


@pytest.mark.parametrize('corruption', ['extra', 'wrong_dimensions', 'wrong_frozen_ids'])
def test_invalid_bundle_or_frozen_ids_fail_without_upload(publication, corruption):
    p = publication
    if corruption == 'extra':
        (p['source'] / 'unexpected.json').write_text('{}')
    elif corruption == 'wrong_dimensions':
        sparse.save_npz(p['source'] / 'X_validation.npz', sparse.csr_matrix(np.ones((1, 85))))
    else:
        (p['source'] / 'labels_validation.csv').write_text('episode_id\nchanged-ID\n')
    result = combined(p, '--dry-run')
    assert result.returncode != 0
    assert 'exactly the 11' in result.stderr if corruption == 'extra' else (
        'matrix shape' in result.stderr if corruption == 'wrong_dimensions' else 'frozen v1' in result.stderr)
    assert_no_upload(p)


def test_changed_dimension_requires_explicit_record_even_when_decision_is_confirmed(publication):
    p = publication
    approve(p)
    (p['source'] / 'feature_names.json').write_text(json.dumps(['a', 'b', 'c']))
    for split in ('train', 'validation', 'test'):
        sparse.save_npz(p['source'] / f'X_{split}.npz', sparse.csr_matrix(np.ones((1, 3))))
    result = combined(p, '--dry-run')
    assert result.returncode == 2
    assert any('feature_dimension' in item for item in json.loads(result.stdout)['pending'])
    approve(p, feature_dimension=3)
    result = combined(p, '--dry-run')
    assert result.returncode == 2
    assert not any('feature_dimension' in item for item in json.loads(result.stdout)['pending'])
    assert_no_upload(p)


def test_dvc_pointer_must_address_selected_source(publication):
    p = publication
    result = combined(p, '--dry-run', '--dvc-file', str(pointer(p, p['current'])))
    assert result.returncode != 0 and 'does not address' in result.stderr
    assert_no_upload(p)


def test_preinstalled_python_selector_avoids_project_dependency_sync(publication):
    p = publication
    p['env']['PUBLISH_PYTHON'] = sys.executable
    result = combined(p, '--dry-run')
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)['upload_performed'] is False
    assert calls(p) == []


def test_formal_release_requires_its_provenance_before_cloud(publication):
    p = publication
    audit = {'release_ready': True, 'require_provenance_for_release': True,
             'decision_confirmation': {'confirmed': True, 'reference': 'SYNTHETIC ONLY'}}
    (p['source'] / 'audit.json').write_text(json.dumps(audit))
    result = combined(p, '--dvc-file', str(pointer(p)))
    assert result.returncode != 0 and 'requires provenance' in result.stderr
    assert all(entry[0] != 'gsutil' and 'dvc' not in entry for entry in calls(p))


def test_provenance_is_separate_versioned_manifest_companion(publication):
    p = publication
    source = p['source'].with_name('provenance')
    source.mkdir()
    (source / 'lineage.csv').write_text('episode_id,source\nsynthetic,fixture\n')
    dvc_file = pointer(p, source)
    result = combined(p, '--dry-run', '--provenance-dir', str(source),
                      '--provenance-dvc-file', str(dvc_file))
    assert result.returncode == 2, result.stderr
    companion = json.loads(result.stdout)['provenance']
    assert companion['dvc_nfiles'] == 1 and companion['prefix'] == 'provenance/'
    payload = (source / 'lineage.csv').read_bytes()
    assert companion['files']['lineage.csv']['sha256'] == hashlib.sha256(payload).hexdigest()
    assert companion['files']['lineage.csv']['md5'] == hashlib.md5(payload).hexdigest()
    assert companion['dvc_file'].endswith('provenance.dvc')
    assert_no_upload(p)
