"""Strict four-source preprocessing stage. Pawpularity is not requested."""
import json
import os
from pathlib import Path
import subprocess
import sys
import csv


def main():
    mode = os.environ.get('DATA_MODE', 'prepared')
    run_id = os.environ['RUN_ID']
    if Path(run_id).name != run_id or run_id in ('.', '..'):
        raise ValueError('RUN_ID must be one directory name')
    root = Path('/data')
    output = Path('/outputs') / run_id
    output.mkdir(parents=True, exist_ok=False)
    if mode == 'raw':
        command = [sys.executable, 'run_data_pipeline.py', '--data-root', str(root/'raw'),
                   '--reference-results', str(root/'reference-results'), '--oxford-images', str(root/'oxford_images.tar.gz'),
                   '--stanford-raw', str(root/'stanford'), '--petfinder-raw', str(root/'petfinder'),
                   '--out', str(output/'prepared')]
        subprocess.run(command, check=True)
        status = json.loads((output/'prepared/run_status.json').read_text())
        required = ('austin_legacy', 'austin_current', 'austin_legacy_arrays', 'austin_current_arrays',
                    'oxford', 'stanford_dogs', 'petfinder_images', 'petfinder_duplicates', 'petfinder_adoption')
        if any(status['components'].get(k, {}).get('execution') != 'completed' for k in required):
            raise RuntimeError('Required preprocessing stage incomplete; inspect run_status.json')
        prepared = output/'prepared'
    elif mode == 'prepared':
        prepared = root/'prepared'
    else:
        raise ValueError('DATA_MODE must be prepared or raw')
    expected = ['oxford/image_splits.csv', 'stanford_dogs/image_splits.csv',
                'stanford_dogs/joint_duplicate_split_guard.csv']
    for name in ('petfinder_adoption', 'austin_legacy_arrays', 'austin_current_arrays'):
        expected += [f'{name}/{kind}_{split}.{ext}' for split in ('train', 'validation', 'test')
                     for kind, ext in [('X', 'npz'), ('labels', 'csv')]]
    expected += ['Stanford_Dogs_224_Preprocessed.zip']
    missing = [str(prepared/f) for f in expected if not (prepared/f).is_file()]
    if not (root/'oxford_images.tar.gz').is_file():
        missing.append(str(root/'oxford_images.tar.gz'))
    if missing:
        raise FileNotFoundError('Missing required inputs:\n'+'\n'.join(missing))
    model_mode = os.environ.get('MODEL_MODE', 'train')
    if model_mode == 'reuse':
        for task in ('oxford', 'stanford', 'adoption', 'austin-legacy', 'austin-current'):
            if not (root/'models'/(task+'.joblib')).is_file():
                raise FileNotFoundError(f'Missing /data/models/{task}.joblib')
    elif model_mode != 'train':
        raise ValueError('MODEL_MODE must be train or reuse')
    for split in ('train', 'validation', 'test'):
        path = prepared/'austin_current_arrays'/f'labels_{split}.csv'
        with path.open() as f:
            fields = next(csv.reader(f))
        if not {'time', 'event_type', 'matrix_row'}.issubset(fields):
            raise ValueError('Austin current uses older labels. Run scripts/import_handoff.py or rebuild with export_competing_arrays.py.')
    (output/'preflight.json').write_text(json.dumps(dict(mode=mode, model_mode=model_mode, prepared=str(prepared),
        required_files=expected, scope='Four sources; Pawpularity excluded'), indent=2))
    print('Preprocessing/preflight complete:', prepared, flush=True)


if __name__ == '__main__':
    main()
