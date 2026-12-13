"""v2 artifact and orchestration contracts; no cloud mutations."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from unittest.mock import MagicMock, patch
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'src'))
from common import austin_artifacts as artifacts
WORKFLOW = ROOT/'src/ml-workflow/austin_los'
TRAINING = ROOT/'src/model-training/austin_los'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_three_stage_dag_calls_entrypoint_and_passes_outputs(tmp_path):
    target = tmp_path/'pipeline.yaml'
    subprocess.run([sys.executable, str(WORKFLOW/'cli.py'), '--legacy-v2', '--pipeline', '--compile-only',
                    '--output', str(target)], check=True)
    doc = yaml.safe_load(target.read_text())
    tasks = doc['root']['dag']['tasks']
    assert set(tasks) == {'data-collector', 'data-processor', 'submit-training'}
    assert tasks['data-processor']['inputs']['parameters']['raw_uri']['taskOutputParameter']['producerTask'] == 'data-collector'
    for parameter, output in [('data_uri', 'current_output_uri'), ('combined_data_uri', 'combined_output_uri')]:
        link = tasks['submit-training']['inputs']['parameters'][parameter]['taskOutputParameter']
        assert link == {'producerTask': 'data-processor', 'outputParameterKey': output}
    for name in ('data-collector', 'data-processor'):
        container = doc['deploymentSpec']['executors']['exec-'+name]['container']
        assert container['command'] == ['sh', '/app/docker-entrypoint.sh']
        assert container['args'][0] == 'cli.py'
        assert container['image'].endswith(':v2')
    assert not (WORKFLOW/'gcp').exists()


def test_zip_upload_replaces_single_object_after_complete_pack(tmp_path):
    (tmp_path/'manifest.json').write_text('{"complete":true}')
    (tmp_path/'payload.json').write_text('first')
    client = MagicMock()
    uploaded = []
    def capture(path):
        with zipfile.ZipFile(path) as z:
            uploaded.append(z.read('payload.json'))
            assert 'manifest.json' in z.namelist()
    blob = client.bucket.return_value.blob.return_value
    blob.upload_from_filename.side_effect = capture
    artifacts.publish_zip(client, tmp_path, 'gs://bucket/v2/raw.zip')
    (tmp_path/'payload.json').write_text('second')
    artifacts.publish_zip(client, tmp_path, 'gs://bucket/v2/raw.zip')
    assert uploaded == [b'first', b'second']
    assert blob.upload_from_filename.call_args.kwargs == {}  # overwrite is intentional
    client.bucket.return_value.blob.assert_called_with('v2/raw.zip')


def test_zip_blocks_path_traversal(tmp_path):
    archive = tmp_path/'bad.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('../escape', 'bad')
    with pytest.raises(ValueError, match='Unsafe'):
        artifacts.extract_zip(archive, tmp_path/'out')
    assert not (tmp_path/'escape').exists()


def test_zip_excludes_test_files_before_extraction(tmp_path):
    archive = tmp_path/'clean.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('X_train.npz', 'train')
        z.writestr('X_test.npz', 'test')
    artifacts.extract_zip(archive, tmp_path/'out', exclude=('X_test.npz',))
    assert (tmp_path/'out/X_train.npz').exists()
    assert not (tmp_path/'out/X_test.npz').exists()


def test_raw_hash_mismatch_blocks_processing(tmp_path):
    (tmp_path/'manifest.json').write_text(json.dumps({'complete':True,'tables':[
        {'dataset_id':'pyqf-r2dc','sha256':'bad'},{'dataset_id':'gsvs-ypi7','sha256':'bad'}]}))
    (tmp_path/'pyqf-r2dc.json').write_text('[]')
    with patch.object(artifacts, 'download_zip'):
        with pytest.raises(ValueError, match='checksum'):
            artifacts.fetch_raw(MagicMock(), 'gs://b/v2/raw.zip', tmp_path)


def test_collector_failure_never_replaces_previous_zip():
    sys.path.insert(0, str(ROOT/'src/data-collector'))
    collector = module('collector_v2', ROOT/'src/data-collector/austin_los/legacy_cli.py')
    with patch.object(collector, 'fetch_public', side_effect=RuntimeError('source changed')):
        with patch.object(collector, 'publish_zip') as upload:
            with pytest.raises(RuntimeError):
                collector.collect('p', 'gs://b/v2/raw.zip', MagicMock())
            upload.assert_not_called()


def test_collector_detects_changing_api(tmp_path):
    public = module('fetch_v2', ROOT/'src/data-collector/austin_los/fetch_public.py')
    replies = [b'{"rowsUpdatedAt":1}', b'[{"count":"1"}]', b'[{"id":1}]',
               b'{"rowsUpdatedAt":2}', b'[{"count":"1"}]']
    with patch.object(public, 'get', side_effect=replies):
        with pytest.raises(RuntimeError, match='snapshot changed'):
            public.main(['--out',str(tmp_path/'raw'),'--datasets','pyqf-r2dc'])


def test_source_package_contains_code_not_models_or_data(tmp_path):
    package = module('package_v2', TRAINING/'package.py')
    archive = package.build_package(tmp_path/'trainer.tar.gz')
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        assert 'trainer/task.py' in names
        assert 'los_cox/scripts/train.py' in names
        assert 'los_cox/configs/lgbm.yaml' in names
        assert 'los_cox/splits/val_ids_v1.csv' in names
        assert 'los_cox_data/train_only_preprocessing.py' in names
        assert not any(n.endswith(('.npz','.joblib','.env')) or '/tests/' in n for n in names)
        manifest = json.load(tar.extractfile('package-manifest.json'))
        assert manifest['version'] == 'v2'
        for name, digest in manifest['files'].items():
            assert hashlib.sha256(tar.extractfile(name).read()).hexdigest() == digest


def test_submission_executes_uploaded_source_with_flat_output():
    submit = module('submit_v2', TRAINING/'submit.py')
    with patch('google.cloud.aiplatform.init') as init, patch('google.cloud.aiplatform.CustomJob') as job:
        result = submit.submit_training('p','us-central1','sa','runtime:v2',
            'gs://b/v2/code/trainer.tar.gz','gs://b/v2/clean.zip','gs://b/v2/model',legacy_min_year='2020')
    init.assert_called_once_with(project='p', location='us-central1', staging_bucket='gs://b/vertex-staging')
    spec = job.call_args.kwargs['worker_pool_specs'][0]['container_spec']
    assert spec['command'] == ['python','/app/package_runner.py']
    assert '--flat-output' in spec['args']
    assert spec['args'][1] == 'gs://b/v2/code/trainer.tar.gz'
    assert spec['args'][-2:] == ['--legacy-min-year','2020']
    assert {'name':'WANDB_EXTRA_TAGS','value':'pipeline,furcast-austin-ml'} in spec['env']
    job.return_value.run.assert_called_once_with(service_account='sa',sync=True)
    assert result == 'gs://b/v2/model'


def test_processor_failure_never_uploads():
    processor = module('processor_v2', ROOT/'src/data-processor/austin_los/cli.py')
    with patch.object(processor, 'fetch_raw'), patch.object(processor, 'build_datasets', side_effect=RuntimeError('combined failed')):
        with patch.object(processor, 'publish_zip') as upload:
            with pytest.raises(RuntimeError, match='combined failed'):
                processor.process('p', 'gs://b/raw.zip', 'gs://b/current.zip', 'gs://b/combined.zip', MagicMock())
            upload.assert_not_called()


@pytest.mark.parametrize('model,expected', [('cox_cs','current'), ('km_baseline','current'), ('lgbm','combined')])
def test_training_selects_dataset_by_model(model, expected):
    submit = module('submit_dual', TRAINING/'submit.py')
    with patch('google.cloud.aiplatform.init'), patch('google.cloud.aiplatform.CustomJob') as job:
        submit.submit_training('p','us-central1','sa','runtime:v2','gs://b/code.tar.gz',
                               'gs://b/current.zip','gs://b/model/'+model, model=model,
                               combined_data_uri='gs://b/combined.zip')
    args = job.call_args.kwargs['worker_pool_specs'][0]['container_spec']['args']
    assert args[args.index('--data-uri')+1] == 'gs://b/'+expected+'.zip'


def test_raw_requires_legacy_for_dual_processing(tmp_path):
    (tmp_path/'manifest.json').write_text(json.dumps({'complete':True,'tables':[]}))
    with patch.object(artifacts,'download_zip'):
        with pytest.raises(ValueError, match='missing wter-evkm'):
            artifacts.fetch_raw(MagicMock(), 'gs://b/raw.zip', tmp_path, datasets=('wter-evkm',))


def test_processor_publishes_both_only_after_both_manifests(tmp_path):
    processor = module('processor_success', ROOT/'src/data-processor/austin_los/cli.py')
    bundles = {'current': tmp_path/'current', 'combined': tmp_path/'combined'}
    events = []
    with patch.object(processor, 'fetch_raw', return_value={'complete':True}) as fetch, \
         patch.object(processor, 'build_datasets', return_value=bundles), \
         patch.object(processor, 'add_manifest', side_effect=lambda directory,kind,*args: events.append('manifest:'+kind)), \
         patch.object(processor, 'publish_zip', side_effect=lambda client,directory,uri: events.append(uri)):
        result = processor.process('p','gs://b/raw.zip','gs://b/current.zip','gs://b/combined.zip',MagicMock())
    assert events == ['manifest:current','manifest:combined','gs://b/current.zip','gs://b/combined.zip']
    assert result == {'current':'gs://b/current.zip','combined':'gs://b/combined.zip'}
    assert set(fetch.call_args.kwargs['datasets']) == {'pyqf-r2dc','gsvs-ypi7','wter-evkm','9t4d-g238'}


@pytest.mark.parametrize('model,kind', [('cox_cs','current'),('km_baseline','current'),('lgbm','combined')])
def test_standalone_training_defaults_and_explicit_override(model,kind):
    import os
    import types
    package = types.ModuleType('package'); package.build_package=MagicMock(); package.publish_package=MagicMock()
    submit = types.ModuleType('submit'); submit.submit_training=MagicMock()
    with patch.dict(sys.modules, {'package':package,'submit':submit}), \
         patch.dict(os.environ, {'DATA_BUCKET':'gs://b','SERVICE_ACCOUNT':'sa'},clear=True):
        cli = module('standalone_training',TRAINING/'cli.py')
        cli.main(['--train','--model',model])
        args = submit.submit_training.call_args.args
        assert args[5] == 'gs://b/austin/v2/'+kind+'/clean.zip'
        assert args[6] == 'gs://b/austin/v2/model/'+model
        cli.main(['--train','--model',model,'--data-uri','gs://b/custom-data','--model-uri','gs://b/custom-model'])
        args = submit.submit_training.call_args.args
        assert args[5:7] == ('gs://b/custom-data','gs://b/custom-model')


@pytest.mark.parametrize('folder', ['data-collector','data-processor/austin_los',
                                   'model-training/austin_los','ml-workflow/austin_los'])
def test_entrypoint_shell_or_uv_task(folder, tmp_path):
    import os
    bins = tmp_path/'bin'; bins.mkdir()
    for name, body in [('bash','echo interactive-shell'),('uv', 'printf "%s\\n" "$@"')]:
        path = bins/name
        path.write_text('#!/bin/sh\n'+body+'\n'); path.chmod(0o755)
    env = dict(os.environ, PATH=str(bins)+':/usr/bin:/bin')
    entry = ROOT/'src'/folder/'docker-entrypoint.sh'
    shell = subprocess.check_output(['/bin/sh',str(entry)],env=env,text=True)
    assert shell.strip() == 'interactive-shell'
    task = subprocess.check_output(['/bin/sh',str(entry),'cli.py','--help'],env=env,text=True)
    assert task.splitlines()[-3:] == ['python','cli.py','--help']
    assert task.splitlines()[0] == 'run'
