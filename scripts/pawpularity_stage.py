"""Thin adapters around the pinned photo branch, with offline model reuse."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, '/app')
from pawpularity_baseline import PHOTO_SHA256, VERSION, load_tables, sha


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True)


def validate_bundle(bundle):
    if sha(bundle/'Pawpularity_Photos_300.zip') != PHOTO_SHA256:
        raise ValueError('Photo archive does not match the frozen branch snapshot')
    load_tables(bundle)  # Train/validation only; never opens test labels.


def main():
    action=sys.argv[1]
    bundle=Path('/bundle')
    model=Path('/outputs/pawpularity/model')
    if action=='run':
        validate_bundle(bundle)
        mode=os.environ.get('PAWPULARITY_MODE','train')
        if mode=='train':
            run('pawpularity_baseline.py','train','--bundle',bundle,'--output',model,
                '--threads','4','--workers','0','--batch-size','32')
        elif mode=='reuse':
            source=Path('/saved-model')
            report=json.loads((source/'metrics.json').read_text())
            if report['data_version'] != VERSION or report['photo_archive_sha256'] != PHOTO_SHA256:
                raise ValueError('Saved model and requested dataset version differ')
            if report['training_script_sha256'] != sha('/app/pawpularity_baseline.py'):
                raise ValueError('Saved model was created by different training code')
            for name,expected in report['input_sha256'].items():
                if sha(bundle/'processed'/name) != expected:
                    raise ValueError('Saved model input hash mismatch: '+name)
            model.mkdir(parents=True,exist_ok=False)
            for name in ('metrics.json','encoder.pt','head.npz','features.npz','validation_predictions.csv'):
                shutil.copy2(source/name,model/name)
        else:
            raise ValueError('PAWPULARITY_MODE must be train or reuse')
        run('verify_saved_model.py','--artifacts',model,'--bundle',bundle)
        (model.parent/'container_run.json').write_text(json.dumps({
            'mode':mode,'source':json.loads(Path('/app/snapshot_source.json').read_text()),
            'model_refitted':mode=='train','test_evaluated':False},indent=2)+'\n')
    elif action=='predict':
        # Predict is independent of data access and requires only a deployable bundle.
        run('pawpularity_baseline.py','predict','--artifacts','/saved-model','--image','/input/photo', '--threads','4')
    else:
        raise ValueError(action)

if __name__=='__main__': main()
