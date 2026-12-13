"""Photo-only Pawpularity baseline. Never opens held-out test labels or images."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import subprocess
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageOps
import scipy
from scipy.stats import spearmanr
import sklearn
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler
import torch
import torchvision
from torchvision import transforms
from torchvision.models import efficientnet_b0, EfficientNet_B0_Weights

VERSION = 'pawpularity-v1-2026-10-16'
PHOTO_SHA256 = '5fe966d538969f897c31a6098f552810db6f58434be5fb5869fc1682afdfe923'
COUNTS = {'train': 4689, 'validation': 1562, 'test': 1560}
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def load_tables(bundle):
    """Validate frozen metadata, join labels by ID, and never read test targets."""
    p = Path(bundle) / 'processed'
    inputs = pd.read_csv(p / 'image_inputs.csv', dtype=str)
    if set(inputs.columns) != {'Id', 'source_file', 'prepared_member', 'split', 'duplicate_component'}:
        raise ValueError('Unexpected image-input schema; review data version')
    if inputs.isna().any().any() or inputs.Id.duplicated().any():
        raise ValueError('Missing metadata or duplicate IDs')
    if not inputs.Id.str.fullmatch('[0-9a-f]{32}').all():
        raise ValueError('Invalid image ID')
    if inputs.split.value_counts().to_dict() != COUNTS:
        raise ValueError('Frozen split counts changed')
    if inputs.groupby('duplicate_component').split.nunique().max() != 1:
        raise ValueError('Duplicate component crosses splits')
    if not inputs.prepared_member.eq(inputs.split + '/' + inputs.Id + '.jpg').all():
        raise ValueError('Unexpected image path')
    manifest = pd.read_csv(p / 'prepared_image_manifest.csv', dtype=str)
    if set(manifest.columns) != {'Id', 'prepared_member', 'sha256'}:
        raise ValueError('Unexpected manifest schema')
    inputs = inputs.merge(manifest, on=['Id', 'prepared_member'], how='left', validate='one_to_one')
    if len(manifest) != len(inputs) or inputs.sha256.isna().any():
        raise ValueError('Image manifest mismatch')
    tables = {}
    for split in ('train', 'validation'):
        labels = pd.read_csv(p / f'labels_{split}.csv', dtype={'Id': str})
        subset = inputs.loc[inputs.split.eq(split)].copy()
        if set(labels.columns) != {'Id', 'Pawpularity'} or set(labels.Id) != set(subset.Id):
            raise ValueError(f'{split} label IDs or schema mismatch')
        subset = subset.merge(labels, on='Id', validate='one_to_one').sort_values('Id').reset_index(drop=True)
        y = subset.Pawpularity.to_numpy(dtype=float)
        if not (np.isfinite(y).all() and ((y >= 1) & (y <= 100) & (y % 1 == 0)).all()):
            raise ValueError('Invalid Pawpularity labels')
        tables[split] = subset
    return tables


def tensor_transform():
    # Resize the entire letterboxed image, preserving composition; no center crop.
    return transforms.Compose([
        transforms.Resize((224, 224), interpolation=transforms.InterpolationMode.BICUBIC),
        transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])


class Photos(torch.utils.data.Dataset):
    def __init__(self, archive, rows):
        self.archive, self.rows = str(archive), rows
        self.transform = tensor_transform()
        self._zip = None

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        if self._zip is None:
            self._zip = zipfile.ZipFile(self.archive)
        row = self.rows.iloc[idx]
        data = self._zip.read(row.prepared_member)
        if hashlib.sha256(data).hexdigest() != row.sha256:
            raise ValueError('Prepared-image hash mismatch: ' + row.Id)
        with Image.open(io.BytesIO(data)) as im:
            if im.size != (300, 300) or im.mode != 'RGB':
                raise ValueError('Unexpected prepared image format')
            return self.transform(im)


def make_encoder(pretrained=True):
    model = efficientnet_b0(weights=EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None)
    model.classifier = torch.nn.Identity()
    model.requires_grad_(False)
    return model.eval()


def extract(model, archive, rows, batch_size, workers):
    loader = torch.utils.data.DataLoader(Photos(archive, rows), batch_size=batch_size,
                                       num_workers=workers, shuffle=False)
    batches, start = [], time.monotonic()
    with torch.inference_mode():
        for i, x in enumerate(loader):
            batches.append(model(x).numpy())
            if i % 20 == 0 or i + 1 == len(loader):
                print(f'{rows.split.iloc[0]} features: {min((i+1)*batch_size, len(rows))}/{len(rows)} '
                      f'({time.monotonic()-start:.1f}s)', flush=True)
    features = np.concatenate(batches)
    if features.shape != (len(rows), 1280) or not np.isfinite(features).all():
        raise ValueError('Invalid extracted features')
    return features


def metrics(y, pred):
    return {'rmse': float(np.sqrt(mean_squared_error(y, pred))),
            'mae': float(mean_absolute_error(y, pred)), 'r2': float(r2_score(y, pred)),
            'spearman': float(spearmanr(y, pred).statistic) if np.std(pred) > 1e-10 else None}


def train(args):
    out = Path(args.output).resolve()
    if out.exists():
        raise FileExistsError('Use a new output directory to preserve previous experiments')
    if args.threads < 1 or args.batch_size < 1 or args.workers < 0:
        raise ValueError('Invalid runtime parameters')
    torch.manual_seed(215)
    np.random.seed(215)
    torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    bundle = Path(args.bundle).resolve()
    archive = bundle / 'Pawpularity_Photos_300.zip'
    if sha(archive) != PHOTO_SHA256:
        raise ValueError('Photo archive does not match the frozen data version')
    rows = load_tables(bundle)
    out.mkdir(parents=True)
    started = time.monotonic()
    model = make_encoder()
    # Encoder weights are saved for offline inference; no training updates occur.
    torch.save(model.state_dict(), out / 'encoder.pt')
    features = {s: extract(model, archive, rows[s], args.batch_size, args.workers)
                for s in ('train', 'validation')}
    np.savez_compressed(out / 'features.npz', **features,
                        train_ids=rows['train'].Id.to_numpy(dtype=str),
                        validation_ids=rows['validation'].Id.to_numpy(dtype=str))
    ytrain = rows['train'].Pawpularity.to_numpy(dtype=float)
    yval = rows['validation'].Pawpularity.to_numpy(dtype=float)
    scaler = StandardScaler().fit(features['train'])
    xtrain = scaler.transform(features['train']).astype(np.float64)
    xval = scaler.transform(features['validation']).astype(np.float64)
    constant = np.full(len(yval), ytrain.mean())
    # This small grid is fixed before observing any validation result.
    candidates, best = [], None
    for alpha in (1., 10., 100., 1000., 10000.):
        reg = Ridge(alpha=alpha, solver='cholesky').fit(xtrain, ytrain)
        pred = reg.predict(xval)
        result = {'alpha': alpha, 'train': metrics(ytrain, reg.predict(xtrain)),
                  'validation': metrics(yval, pred)}
        candidates.append(result)
        print(json.dumps(result), flush=True)
        if best is None or result['validation']['rmse'] < best[0]['validation']['rmse']:
            best = (result, reg, pred)
    selected, reg, pred = best
    # Numeric arrays avoid arbitrary-object pickle loading for the regression head.
    np.savez(out / 'head.npz', mean=scaler.mean_, scale=scaler.scale_,
             coef=reg.coef_, intercept=np.asarray(reg.intercept_))
    predictions = rows['validation'][['Id', 'duplicate_component', 'Pawpularity']].copy()
    predictions['prediction_raw'] = pred
    predictions['prediction_clipped_1_100'] = np.clip(pred, 1, 100)
    predictions['constant_prediction'] = constant
    predictions.to_csv(out / 'validation_predictions.csv', index=False)
    # Descriptive paired group bootstrap; selection on this same validation set
    # makes this exploratory, not a confirmatory or held-out confidence interval.
    g = predictions.duplicate_component
    errors = pd.DataFrame({'group': g, 'model': (yval-pred)**2, 'baseline': (yval-constant)**2})
    sums = errors.groupby('group')[['model', 'baseline']].sum().to_numpy()
    counts = errors.groupby('group').size().to_numpy()
    rng = np.random.default_rng(215)
    differences = []
    for _ in range(1000):
        ix = rng.integers(0, len(sums), size=len(sums))
        rmses = np.sqrt(sums[ix].sum(axis=0) / counts[ix].sum())
        differences.append(rmses[0]-rmses[1])
    p = bundle / 'processed'
    versions = {n: m.__version__ for n, m in [('numpy', np), ('pandas', pd), ('scipy', scipy),
                ('scikit-learn', sklearn), ('torch', torch), ('torchvision', torchvision)]}
    try:
        git_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        git_commit = None
    report = {
        'status': 'completed_real_train_and_validation', 'data_version': VERSION,
        'target': 'Pawpularity photo/profile engagement proxy; not adoption probability or aesthetic truth',
        'model': 'ImageNet EfficientNet-B0 frozen encoder + train-only StandardScaler + Ridge',
        'pretrained_weights': 'EfficientNet_B0_Weights.IMAGENET1K_V1',
        'backbone_finetuned': False, 'features': 1280, 'inputs': 'photo pixels only',
        'seed': 215, 'split_counts': COUNTS, 'test_labels_opened': False, 'test_images_scored': False,
        'train_mean': float(ytrain.mean()), 'constant_validation': metrics(yval, constant),
        'candidates': candidates, 'selected_alpha': selected['alpha'],
        'selected_validation': selected['validation'],
        'selected_validation_clipped': metrics(yval, np.clip(pred, 1, 100)),
        'exploratory_group_bootstrap_rmse_difference_95pct': np.quantile(differences, [.025, .975]).tolist(),
        'bootstrap_caveat': 'Model selection used this validation set; interval is descriptive, not independent confirmation.',
        'preprocessing': 'Whole 300x300 prepared JPEG -> 224x224 bicubic -> ImageNet normalization; no crop/augmentation',
        'versions': versions, 'python': platform.python_version(), 'platform': platform.platform(),
        'device': 'cpu', 'threads': args.threads, 'batch_size': args.batch_size, 'workers': args.workers,
        'duration_seconds': time.monotonic()-started, 'git_base_commit': git_commit,
        'training_script_sha256': sha(__file__), 'photo_archive_sha256': PHOTO_SHA256,
        'input_sha256': {n: sha(p/n) for n in ('image_inputs.csv', 'prepared_image_manifest.csv',
                         'labels_train.csv', 'labels_validation.csv')},
        'artifact_sha256': {n: sha(out/n) for n in ('encoder.pt', 'head.npz', 'features.npz', 'validation_predictions.csv')},
        'limits': ['Unknown animal identity may cross splits despite photo deduplication.',
                   'Possible overlap with external ImageNet pretraining cannot be audited here.',
                   'Single fixed split; validation used for tuning; no held-out test evaluation.',
                   'Engagement scores reflect context beyond image appearance.',
                   'A score alone does not justify causal photo-editing recommendations.'],
    }
    save_json(out / 'metrics.json', report)
    print('COMPLETED ' + json.dumps({'constant': report['constant_validation'],
                                  'selected': report['selected_validation'], 'alpha': selected['alpha']}), flush=True)


def prepare_new_photo(im):
    """Mirror prepared-data geometry and JPEG encoding for a new uploaded image."""
    im = ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((300, 300), Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', (300, 300), (127, 127, 127))
    canvas.paste(im, ((300-im.width)//2, (300-im.height)//2))
    data = io.BytesIO()
    canvas.save(data, format='JPEG', quality=90)
    data.seek(0)
    with Image.open(data) as prepared:
        return prepared.copy()


class PhotoPredictor:
    """Verify and load the published encoder and Ridge head once."""

    def __init__(self, artifacts, threads):
        torch.set_num_threads(threads)
        artifacts = Path(artifacts)
        report = json.loads((artifacts/'metrics.json').read_text())
        for name in ('encoder.pt', 'head.npz'):
            if sha(artifacts/name) != report['artifact_sha256'][name]:
                raise ValueError('Model artifact hash mismatch')
        self.model = make_encoder(pretrained=False)
        self.model.load_state_dict(torch.load(artifacts/'encoder.pt', map_location='cpu', weights_only=True))
        self.transform = tensor_transform()
        with np.load(artifacts/'head.npz', allow_pickle=False) as head:
            self.mean = head['mean']
            self.scale = head['scale']
            self.coef = head['coef']
            self.intercept = head['intercept']

    def predict_image(self, image, prepared=False):
        if prepared:
            if image.mode != 'RGB' or image.size != (300, 300):
                raise ValueError('--prepared expects an existing 300x300 RGB bundle image')
        else:
            image = prepare_new_photo(image)
        x = self.transform(image).unsqueeze(0)
        with torch.inference_mode():
            feature = self.model(x).numpy()[0]
        # sklearn 1.8 casts mean/scale to the feature dtype before in-place math.
        z = feature.copy()
        z -= self.mean.astype(z.dtype)
        z /= self.scale.astype(z.dtype)
        score = float(z.astype(np.float64) @ self.coef + self.intercept)
        return {'pawpularity_prediction_raw': score, 'display_score_1_100': float(np.clip(score, 1, 100)),
                'meaning': 'Estimated photo/profile engagement; not adoption probability.'}


def predict(args):
    predictor = PhotoPredictor(args.artifacts, args.threads)
    with Image.open(args.image) as image:
        result = predictor.predict_image(image, prepared=args.prepared)
    print(json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('train')
    p.add_argument('--bundle', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--batch-size', type=int, default=32)
    p.add_argument('--workers', type=int, default=0)
    p.add_argument('--threads', type=int, default=4)
    p.set_defaults(func=train)
    p = sub.add_parser('predict')
    p.add_argument('--artifacts', required=True)
    p.add_argument('--image', required=True)
    p.add_argument('--prepared', action='store_true')
    p.add_argument('--threads', type=int, default=4)
    p.set_defaults(func=predict)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
