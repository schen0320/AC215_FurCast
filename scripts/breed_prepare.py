"""Restore official Oxford bytes using the team's frozen split, then audit and transform."""
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

from breed_identification.audit_data import audit
from breed_identification.dataset import BreedDataset, VALID_SPLITS, load_manifest
from breed_identification.predict import BreedPredictor


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    archive = Path('/raw/oxford_images.tar.gz')
    manifest = Path('/app/breed_identification/data/oxford/image_splits.csv')
    model_dir = Path('/app/breed_identification/artifacts/oxford_b3_v1')
    provenance = json.loads((model_dir / 'provenance.json').read_text())
    if sha(archive) != '67195c5e1c01f1ab5f9b6a5d22b8c27a580d896ece458917e61d459337fa318d':
        raise ValueError('Oxford archive SHA-256 mismatch')
    if sha(manifest) != provenance['manifest_sha256'] or sha(model_dir/'best_model.pth') != provenance['model_sha256']:
        raise ValueError('Frozen split or checkpoint changed')
    frame, _ = load_manifest(manifest)
    required = set(frame.loc[frame.clean_split.isin(VALID_SPLITS), 'archive_member'])
    root = Path('/prepared'); images = root/'dataset'; images.mkdir(parents=True, exist_ok=True)
    found = set()
    with tarfile.open(archive, 'r:gz') as source:
        for member in source:
            if member.name not in required:
                continue
            destination = (images/member.name).resolve()
            if not destination.is_relative_to(images.resolve()) or not member.isfile() or member.name in found:
                raise ValueError(f'Invalid archive member: {member.name}')
            found.add(member.name)
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.extractfile(member) as src, destination.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
    if found != required:
        raise ValueError(f'Archive missing {len(required-found)} required images')
    report = audit(manifest, images, root/'audit.json')
    shutil.copyfile(manifest, root/'image_splits.csv')
    # Exercise the actual branch's augmentation and inference transformations.
    predictor = BreedPredictor(model_dir/'best_model.pth')
    samples = {}
    for split in sorted(VALID_SPLITS):
        data = BreedDataset(root/'image_splits.csv', images, split, image_size=300)
        tensor, label = data[0]
        if tuple(tensor.shape) != (3,300,300) or not tensor.isfinite().all():
            raise ValueError(f'Invalid transformed tensor: {split}')
        samples[split] = {'tensor_shape': list(tensor.shape), 'label': label,
                         'prediction': predictor.predict_path(images/str(data.frame.iloc[0].archive_member))}
    report.update(raw_archive_sha256=sha(archive), transformations=samples,
                  scope='Full active-image audit; one transform and saved-model inference per split. No retraining or full Oxford scoring.')
    (root/'preprocessing.json').write_text(json.dumps(report, indent=2))
    print('Oxford preprocessing and saved-model integration passed', flush=True)


if __name__ == '__main__':
    main()
