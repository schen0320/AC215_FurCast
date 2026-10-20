"""Train/evaluate reference baselines or evaluate a previously saved bundle."""
import argparse
import hashlib
import io
import json
import platform
import tarfile
import zipfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from PIL import Image, ImageOps
from scipy.sparse import load_npz
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, cohen_kappa_score, f1_score, mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SPLITS = ('train', 'validation', 'test')
TASKS = ('oxford', 'stanford', 'adoption', 'austin-legacy', 'austin-current')


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def image_features(raw):
    # Fixed deterministic features: spatial RGB plus per-channel histograms.
    with Image.open(io.BytesIO(raw)) as im:
        rgb = ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'), (32, 32))
        spatial = np.asarray(rgb.resize((8, 8)), dtype=np.float32).ravel() / 255
        pixels = np.asarray(rgb)
        hist = np.concatenate([np.histogram(pixels[:, :, c], bins=16, range=(0, 256))[0] for c in range(3)])
        return np.concatenate([spatial, hist / (32 * 32)]).astype(np.float32)


def horizon_labels(labels, horizon=30):
    """Long all-exit LOS > H; censoring at/before H leaves outcome unknown."""
    time = labels['time'].to_numpy(dtype=float)
    event = labels['event_type'].to_numpy(dtype=int)
    if not np.isfinite(time).all() or (time <= 0).any() or not np.isin(event, [0, 1, 2]).all():
        raise ValueError('Invalid competing-risk labels')
    known = (time > horizon) | ((event != 0) & (time <= horizon))
    return known, (time[known] > horizon).astype(int)


def tabular(root, task):
    data, sources = {}, []
    for split in SPLITS:
        xp, yp = root / f'X_{split}.npz', root / f'labels_{split}.csv'
        x, labels = load_npz(xp), pd.read_csv(yp)
        if len(labels) != x.shape[0] or labels.matrix_row.tolist() != list(range(len(labels))):
            raise ValueError(f'{split}: matrix/label alignment failed')
        if not np.isfinite(x.data).all():
            raise ValueError('Non-finite features')
        excluded = 0
        if task == 'austin-current':
            keep, y = horizon_labels(labels)
            excluded = int((~keep).sum())
            x, labels = x[keep], labels.loc[keep]
        else:
            target = 'AdoptionSpeed' if task == 'adoption' else 'long_stay_30d'
            if labels[target].isna().any():
                raise ValueError('Missing target')
            y = labels[target].to_numpy(dtype=int)
        if not len(y):
            raise ValueError(f'{split}: no eligible rows')
        data[split] = (x, y, labels, excluded)
        sources.extend([xp, yp])
    id_col = 'PetID' if task == 'adoption' else 'animal_id'
    for i, s in enumerate(SPLITS):
        for t in SPLITS[i+1:]:
            for key in (id_col, 'split_group', 'duplicate_component'):
                if key in data[s][2] and key in data[t][2]:
                    if set(data[s][2][key].dropna()) & set(data[t][2][key].dropna()):
                        raise ValueError(f'{key} crosses {s}/{t}')
    return data, sources


def images(manifest, archive, guard, task):
    table = pd.read_csv(manifest)
    if table.image_id.duplicated().any():
        raise ValueError('Duplicate image IDs')
    if guard:
        reviewed = pd.read_csv(guard)
        prefix = 'oxford:' if task == 'oxford' else 'stanford:'
        decisions = reviewed.set_index('key').clean_split
        if not decisions.index.is_unique:
            raise ValueError('Duplicate joint guard keys')
        keys = prefix + table.image_id.astype(str)
        if not keys.isin(decisions.index).all():
            raise ValueError('Joint guard does not cover every image')
        # Joint guard may remove additional development images, never restore excluded rows.
        allowed = keys.map(decisions)
        table = table.loc[(allowed == table.clean_split) & table.clean_split.isin(SPLITS)].copy()
    else:
        raise ValueError('Breed runs require joint duplicate guard for source isolation')
    for key in ('duplicate_component', 'pixel_sha256'):
        if key in table and table.groupby(key).clean_split.nunique().gt(1).any():
            raise ValueError(f'{key} crosses splits')
    is_zip = zipfile.is_zipfile(archive)
    source = zipfile.ZipFile(archive) if is_zip else tarfile.open(archive, 'r|*')
    features_by_id = {}
    try:
        if is_zip:
            for _, row in table.iterrows():
                features_by_id[row.image_id] = image_features(source.read(row.prepared_member))
        else:
            # A compressed tar must be read once in archive order. Random seeks
            # would repeatedly decompress hundreds of MB for each image.
            member_to_id = dict(zip(table.archive_member, table.image_id))
            if len(member_to_id) != len(table):
                raise ValueError('Multiple image IDs reference the same archive member')
            for member in source:
                if member.isfile() and member.name in member_to_id:
                    with source.extractfile(member) as f:
                        features_by_id[member_to_id[member.name]] = image_features(f.read())
        data = {}
        for split in SPLITS:
            rows = table.loc[table.clean_split.eq(split)].copy()
            if rows.empty:
                raise ValueError(f'{split}: no images')
            missing = set(rows.image_id) - features_by_id.keys()
            if missing:
                raise ValueError(f'Missing {len(missing)} images in archive')
            features = [features_by_id[image_id] for image_id in rows.image_id]
            data[split] = (np.stack(features), rows.class_id.to_numpy(dtype=int), rows, 0)
    finally:
        source.close()
    return data, [manifest, archive, guard]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task', choices=TASKS, required=True)
    p.add_argument('--data-dir', type=Path)
    p.add_argument('--manifest', type=Path)
    p.add_argument('--archive', type=Path)
    p.add_argument('--joint-guard', type=Path)
    p.add_argument('--output-dir', type=Path, required=True)
    p.add_argument('--model', type=Path, help='Evaluate existing trusted FurCast bundle; no fitting')
    p.add_argument('--seed', type=int, default=215)
    a = p.parse_args()
    if a.task in ('oxford', 'stanford'):
        if not a.manifest or not a.archive:
            p.error('Breed tasks require --manifest and --archive')
        data, sources = images(a.manifest, a.archive, a.joint_guard, a.task)
    else:
        if not a.data_dir:
            p.error('Tabular tasks require --data-dir')
        data, sources = tabular(a.data_dir, a.task)
    a.output_dir.mkdir(parents=True, exist_ok=False)
    record = {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()}
    record.update(python=platform.python_version(), sklearn=sklearn.__version__,
                  input_sha256={str(f): digest(f) for f in sources},
                  scope='Reference CPU baseline. No claim of task adequacy or teammate-model equivalence.')
    if a.model:
        bundle = joblib.load(a.model)  # Trusted team artifacts only.
        if bundle['task'] != a.task or bundle['feature_version'] != 1:
            raise ValueError('Model task/feature contract mismatch')
        model = bundle['model']
        record['model_sha256'] = digest(a.model)
    else:
        x, y, _, _ = data['train']
        if len(np.unique(y)) < 2:
            raise ValueError('Training requires at least two classes')
        model = make_pipeline(StandardScaler(with_mean=False), LogisticRegression(
            solver='lbfgs', max_iter=1000, random_state=a.seed))
        print(f'Training {a.task}: {x.shape}', flush=True)
        model.fit(x, y)
        bundle = {'model': model, 'task': a.task, 'feature_version': 1}
        joblib.dump(bundle, a.output_dir / 'model.joblib')
    metrics = {}
    # Test is reported once; no fitting or tuning uses validation/test.
    for split in ('validation', 'test'):
        x, y, rows, excluded = data[split]
        pred = model.predict(x)
        metrics[split] = dict(rows=len(y), excluded_early_censored=excluded,
            accuracy=float(accuracy_score(y, pred)), balanced_accuracy=float(balanced_accuracy_score(y, pred)),
            macro_f1=float(f1_score(y, pred, average='macro', zero_division=0)))
        if a.task == 'adoption':
            metrics[split].update(mae=float(mean_absolute_error(y, pred)),
                quadratic_weighted_kappa=float(cohen_kappa_score(y, pred, weights='quadratic')))
        pd.DataFrame({'matrix_row_or_manifest_index': rows.index, 'target': y, 'prediction': pred}).to_csv(
            a.output_dir / f'predictions_{split}.csv', index=False)
    if a.task == 'austin-current':
        record['target'] = 'All-exit LOS >30 days among horizon-known rows; early censoring excluded. Not a survival or adoption-time model; selection bias remains.'
    (a.output_dir / 'run_config.json').write_text(json.dumps(record, indent=2))
    (a.output_dir / 'metrics.json').write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == '__main__':
    main()
