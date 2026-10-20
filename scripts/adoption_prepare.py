"""Run original raw PetFinder preparation, or explicitly validate existing matrices."""
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

sys.path.insert(0, '/team/adoption/src/model-training')
from adoption_training.data import load_prepared


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True)


def validate(raw):
    required = ['train/train.csv','test/test.csv','breed_labels.csv','color_labels.csv','state_labels.csv']
    missing = [name for name in required if not (raw/name).is_file()]
    missing += [name for name in ('train_images','test_images') if not any((raw/name).glob('*.jpg'))]
    if missing:
        raise ValueError(f'Full original PetFinder input required; missing: {missing}. Processed default-photo parts are insufficient.')


def main():
    mode = os.environ.get('ADOPTION_PREPROCESS_MODE', 'prepared')
    output = Path('/outputs'); output.mkdir(parents=True, exist_ok=True)
    report = output/'preprocessing.json'
    if report.exists():
        raise FileExistsError('Choose a fresh preprocessing output directory')
    if mode == 'raw':
        raw = Path('/raw')
        archive = raw/'petfinder-adoption-prediction.zip'
        if archive.is_file():
            raw = Path('/tmp/petfinder'); raw.mkdir()
            # Accept only regular files; reject escaping paths and symlinks.
            with zipfile.ZipFile(archive) as source:
                for member in source.infolist():
                    target = (raw/member.filename).resolve()
                    if not target.is_relative_to(raw.resolve()) or (member.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ValueError(f'Unsafe archive member: {member.filename}')
                source.extractall(raw)
        validate(raw)
        run('/code/audit_petfinder_images.py','--raw',raw,'--out',output/'image_audit','--workers','4')
        run('/code/find_petfinder_duplicates.py','--petfinder-manifest',output/'image_audit/image_manifest.csv',
            '--breed-manifest','/reference/joint_duplicate_split_guard.csv','--out',output/'duplicates')
        run('/code/prepare_petfinder_real.py','--raw',raw,'--images',output/'image_audit/image_manifest.csv',
            '--edges',output/'duplicates/petfinder_image_candidates.csv','--out',output/'petfinder_adoption',
            '--export-images',output/'default_photos_224.zip')
        data_dir = output/'petfinder_adoption'
    elif mode == 'prepared':
        data_dir = Path('/prepared')
    else:
        raise ValueError('ADOPTION_PREPROCESS_MODE must be raw or prepared')
    # Never bypass the original model's nine-file snapshot contract.
    data = load_prepared(data_dir)
    result = {'status':'passed', 'mode':mode, 'raw_rebuilt':mode=='raw',
              'data_dir':str(data_dir), 'snapshot_sha256':data.snapshot_sha256,
              'input_sha256':data.input_hashes, 'train_shape':list(data.x_train.shape),
              'validation_shape':list(data.x_validation.shape),
              'note':'Prepared mode validates existing data; it does not rebuild raw inputs.'}
    report.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
