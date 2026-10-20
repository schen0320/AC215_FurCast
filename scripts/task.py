"""Resolve mounted paths and execute one baseline, preserving process exit status."""
import os
from pathlib import Path
import sys


def main():
    task = sys.argv[1]
    run_id = os.environ['RUN_ID']
    if Path(run_id).name != run_id or run_id in ('.', '..'):
        raise ValueError('Invalid RUN_ID')
    run = Path('/outputs')/run_id
    prepared = run/'prepared' if os.environ.get('DATA_MODE') == 'raw' else Path('/data/prepared')
    args = [sys.executable, '-m', 'baselines.run', '--task', task, '--output-dir', str(run/task)]
    if task in ('oxford', 'stanford'):
        folder = 'oxford' if task == 'oxford' else 'stanford_dogs'
        archive = Path('/data/oxford_images.tar.gz') if task == 'oxford' else prepared/'Stanford_Dogs_224_Preprocessed.zip'
        args += ['--manifest', str(prepared/folder/'image_splits.csv'), '--archive', str(archive),
                 '--joint-guard', str(prepared/'stanford_dogs/joint_duplicate_split_guard.csv')]
    else:
        folder = {'adoption': 'petfinder_adoption', 'austin-legacy': 'austin_legacy_arrays',
                  'austin-current': 'austin_current_arrays'}[task]
        args += ['--data-dir', str(prepared/folder)]
    mode = os.environ.get('MODEL_MODE', 'train')
    if mode == 'reuse':
        args += ['--model', str(Path('/data/models')/(task+'.joblib'))]
    elif mode != 'train':
        raise ValueError('MODEL_MODE must be train or reuse')
    os.execv(sys.executable, args)


if __name__ == '__main__':
    main()
