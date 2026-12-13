"""Unified Austin LOS training entry point (local or gs:// data and outputs, optional W&B tracking).

Test files are neither downloaded nor opened unless --eval-test is given.
Outputs: {output_uri}/{model}/{run_id}/{model.joblib, preprocessor.joblib, metrics.json, config.yaml, schema.json}
"""
import argparse
import hashlib
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml

from los_cox import io_utils, tracking
from los_cox.data import SPLIT_FILES, filter_legacy, load_splits, materialize_data
from los_cox.evaluate import (calibration_figure, curves_figure, evaluate_detailed, landmark_calibration_figure,
                              rmst_calibration_figure)
from los_cox.models import MODEL_REGISTRY

EVAL_DEFAULTS = {'horizon_days': 30, 'landmarks': [0, 30], 'rmst_tau': 180}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--model', required=True, choices=sorted(MODEL_REGISTRY))
    p.add_argument('--config', required=True, help='YAML config (local path or gs://)')
    p.add_argument('--data-uri', required=True, help='directory with X_*.npz / labels_*.csv (local or gs://)')
    p.add_argument('--output-uri', required=True, help='root for outputs (local or gs://)')
    p.add_argument('--flat-output', action='store_true', help='Write directly to output-uri, replacing v2 files')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--run-name', default=None)
    p.add_argument('--no-wandb', action='store_true', help='disable W&B (no network calls for local data/output)')
    p.add_argument('--eval-test', action='store_true', help='also load and score the TEST split')
    p.add_argument('--legacy-min-year', default=None,
                   help="drop legacy TRAIN rows admitted before this year (overrides config legacy_min_year; "
                        "'null' = keep all)")
    return p.parse_args(argv)


def load_cfg(uri):
    text = (io_utils._fs().cat_file(str(uri)).decode() if io_utils.is_gcs(uri)
            else io_utils.resolve_local(uri).read_text())
    cfg = yaml.safe_load(text) or {}
    if not isinstance(cfg, dict):
        raise ValueError(f'config must be a YAML mapping: {uri}')
    return cfg


PREPROCESSOR = 'train_fitted_preprocessor.joblib'


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def serving_schema(model, data_dir, data_uri, manifest):
    """Model schema plus the preprocessor contract, so an API can load both from the model directory.

    The preprocessor is checked before it is shipped: its output columns must equal feature_names.json, and
    feature_names.json must match the data manifest's feature_names_sha256 when the manifest records one.
    """
    from los_cox.artifacts import load_artifact
    data_dir = Path(data_dir)
    names_path, prep_path = data_dir / 'feature_names.json', data_dir / PREPROCESSOR
    names = json.loads(names_path.read_text())
    names_sha = sha256_file(names_path)
    expected = (manifest or {}).get('feature_names_sha256')
    if expected and expected != names_sha:
        raise ValueError(f'feature_names.json sha256 {names_sha} != manifest feature_names_sha256 {expected}')
    preprocessor = load_artifact(prep_path)
    if hasattr(preprocessor, 'get_feature_names_out') and list(preprocessor.get_feature_names_out()) != names:
        raise ValueError('preprocessor output columns differ from feature_names.json')
    schema = model.feature_schema()
    schema['feature_names'] = names
    schema['feature_names_sha256'] = names_sha
    schema['preprocessor'] = {
        'file': 'preprocessor.joblib', 'sha256': sha256_file(prep_path),
        'source': f"{str(data_uri).rstrip('/')}/{PREPROCESSOR}", 'type': type(preprocessor).__name__,
        'load_with': 'los_cox.artifacts.load_artifact (maps legacy pickle module names; requires the los_cox package)',
        'output_columns': 'feature_names, in order'}
    return schema


def data_identity(data_dir, include_test):
    """(data_md5, manifest_or_None, per-file md5 of the files actually used)."""
    used = list(SPLIT_FILES) + [PREPROCESSOR] + (['X_test.npz', 'labels_test.csv'] if include_test else [])
    files = io_utils.file_md5s(data_dir, used)
    manifest_path = Path(data_dir) / 'manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    if manifest:
        bad = [n for n, md5 in files.items() if manifest['files'].get(n, {}).get('md5') != md5]
        if bad:
            raise ValueError(f'files do not match manifest.json: {bad}')
        return manifest['dvc_md5'], manifest, files
    combined = hashlib.md5(''.join(f'{n}:{files[n]};' for n in sorted(files)).encode()).hexdigest()
    return combined, None, files


SPLITS_DIR = Path(__file__).resolve().parents[1] / 'splits'


def split_ids(manifest, data_version):
    """md5 of the frozen val/test episode-ID files for this data version, plus the val-ID file path if in the repo.

    Newer data versions carry them in manifest['split_ids']; v1 does not (its manifest is immutable), so they are
    read from the git-versioned splits/{val,test}_ids_<version>.csv. Only md5s are computed here: the test-ID file
    is never parsed.
    """
    if manifest and manifest.get('split_ids'):
        md5 = {Path(k).name: v['md5'] for k, v in manifest['split_ids'].items()}
    else:
        paths = [SPLITS_DIR / f'{s}_ids_{data_version}.csv' for s in ('val', 'test')]
        md5 = io_utils.file_md5s(SPLITS_DIR, [p.name for p in paths if p.exists()]) if SPLITS_DIR.exists() else {}
    val_path = SPLITS_DIR / f'val_ids_{data_version}.csv'
    return md5, (val_path if val_path.exists() else None)


def run(argv=None):
    """Train, evaluate, save; returns the output directory URI."""
    args = parse_args(argv)
    cfg = load_cfg(args.config)
    if cfg.get('model', args.model) != args.model:
        raise SystemExit(f"--model {args.model} does not match config model {cfg['model']}")
    params = dict(cfg.get('params') or {})
    legacy_min_year = cfg.get('legacy_min_year')
    if args.legacy_min_year is not None:
        legacy_min_year = None if args.legacy_min_year.lower() in ('null', 'none', '') else int(args.legacy_min_year)
    eval_cfg = {**EVAL_DEFAULTS, **(cfg.get('eval') or {})}
    random.seed(args.seed)
    np.random.seed(args.seed)
    if args.eval_test:
        print('[train] WARNING: --eval-test given; the TEST split will be loaded and scored', file=sys.stderr)

    data_dir = materialize_data(args.data_uri, include_test=args.eval_test)
    data_md5, manifest, file_md5 = data_identity(data_dir, args.eval_test)
    # W&B silently drops empty dicts and None, so a model without hyperparameters logs the string '{}'.
    extra = {'params': params or '{}', 'eval': eval_cfg, 'data_md5': data_md5, 'data_files_md5': file_md5,
             'data_manifest': {k: v for k, v in (manifest or {}).items() if k != 'files'} or None,
             'data_version': (manifest or {}).get('data_version', 'unversioned')}
    extra['metric_notes'] = {
        'rmst_mae_180': 'uses only animals with an observed exit (censored, often long stays, are dropped); '
                        'favours models that predict short stays. Use rmst_calib_bias_180 for LOS calibration.',
        'rmst_calib_bias_180': 'mean predicted RMST(180) minus Kaplan-Meier RMST(180) of the scored split; all animals.'}
    split_md5, val_ids_path = split_ids(manifest, extra['data_version'])
    extra['split_ids_md5'] = split_md5 or 'unavailable'  # W&B drops empty dicts
    tags = list(MODEL_REGISTRY[args.model].tags)  # e.g. alpha_on_val (cox_cs), hparams_on_val (lgbm)
    run = tracking.start_run(args, {**params}, enabled=not args.no_wandb, extra_config=extra, extra_tags=tags)
    try:
        train, val, test = load_splits(data_dir, seed=args.seed, include_test=args.eval_test)
        if val_ids_path is not None:
            frozen = pd.read_csv(val_ids_path).episode_id.to_numpy()
            if not np.array_equal(frozen, val.labels.episode_id.to_numpy()):
                raise ValueError(f'validation episodes differ from the frozen {val_ids_path.name}')
        train, legacy_stats = filter_legacy(train, legacy_min_year)
        run.config.update(legacy_stats, allow_val_change=True)
        print(f'[train] legacy_min_year={legacy_min_year}: train rows current={legacy_stats["train_rows_current"]}, '
              f'legacy kept {legacy_stats["train_rows_legacy_kept"]}/{legacy_stats["train_rows_legacy_total"]}')
        print(f'[train] train n={len(train)}, validation n={len(val)}'
              + (f', test n={len(test)}' if test is not None else ' (test not loaded)'))

        model = MODEL_REGISTRY[args.model](seed=args.seed, **params).fit(train, val)
        info = model.tracking_info()
        run.config.update(info['config'], allow_val_change=True)
        for key, table in info['tables'].items():
            tracking.log_table(run, f'val/{key}', table)
        for key, fig in info.get('figures', {}).items():
            tracking.log_figure(run, f'model/{key}', fig)

        ekw = dict(horizon_days=int(eval_cfg['horizon_days']), landmarks=tuple(eval_cfg['landmarks']),
                   rmst_tau=int(eval_cfg['rmst_tau']))
        metrics = {}
        diagnostic_tables = {}
        for prefix, split in (('val', val), ('test', test)):
            if split is None:
                continue
            metrics[prefix], extras = evaluate_detailed(model, split, train, **ekw)
            tracking.log_metrics(run, metrics[prefix], prefix)
            if model.provides_curves:
                tracking.log_figure(run, f'{prefix}/curves_vs_aj', curves_figure(extras, f'{args.model} on {prefix}'))
                tracking.log_figure(run, f'{prefix}/calibration_90',
                                    calibration_figure(extras, f'{args.model} on {prefix}, CITL={metrics[prefix]["citl_90"]:+.3f}'))
            h = ekw['horizon_days']
            for d, table in extras.get('rmst_calibration', {}).items():
                tracking.log_figure(run, f'{prefix}/d{d}/rmst_calibration_{ekw["rmst_tau"]}',
                                    rmst_calibration_figure(table, d, ekw['rmst_tau'], f'{args.model} on {prefix}'))
            for d, table in extras['landmark_calibration'].items():
                diagnostic_tables[f'{prefix}_landmark_calibration_d{d}_{h}d.csv'] = table
                tracking.log_figure(run, f'{prefix}/d{d}/calibration_{h}d',
                                    landmark_calibration_figure(table, d, h, f'{args.model} on {prefix}'))
            shown = ('brier_30', 'brier_90', 'bss_90', 'c_index', 'ibs_adopt_0_90', 'auc_at_30d', 'rmst_mae_180',
                     *(f'd{d}/{k}_{h}d' for d in ekw['landmarks'] for k in ('brier_adopt', 'c_index_adopt', 'auc_adopt')))
            print(f'[{prefix}] ' + ', '.join(f'{k}={metrics[prefix][k]:.4f}' for k in shown if k in metrics[prefix]))

        run_id = 'local' if run.disabled else run.id
        dest = (str(args.output_uri).rstrip('/') if args.flat_output else
                f"{str(args.output_uri).rstrip('/')}/{args.model}/{run_id}")
        resolved = {'model': args.model, 'seed': args.seed, 'params': params, 'eval': eval_cfg,
                    'data_uri': args.data_uri, 'data_md5': data_md5, 'data_version': extra['data_version'],
                    'split_ids_md5': extra['split_ids_md5'], **legacy_stats,
                    'git_sha': tracking.git_sha(), 'run_id': run_id, 'run_name': args.run_name,
                    'eval_test': bool(args.eval_test), **info['config']}
        with tempfile.TemporaryDirectory(prefix='los_cox_out_') as tmp:
            tmp = Path(tmp)
            joblib.dump(model, tmp / 'model.joblib')
            (tmp / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
            (tmp / 'config.yaml').write_text(yaml.safe_dump(resolved, sort_keys=False))
            for name, table in diagnostic_tables.items():
                table.to_csv(tmp / name, index=False)
            shutil.copyfile(Path(data_dir) / PREPROCESSOR, tmp / 'preprocessor.joblib')
            (tmp / 'schema.json').write_text(json.dumps(serving_schema(model, data_dir, args.data_uri, manifest),
                                                        indent=2) + '\n')
            saved = io_utils.upload_dir(tmp, dest)
            tracking.log_model_dir(run, tmp, f'austin_los-{args.model}',
                                   metadata={'uri': saved, 'data_md5': data_md5, **{f'val/{k}': v for k, v in metrics['val'].items()}})
        run.summary['output_uri'] = saved
    finally:
        run.finish()
    print(f'[train] saved to {saved}')
    return saved


def main(argv=None):
    run(argv)  # console scripts call sys.exit(main()), so return None


if __name__ == '__main__':
    main()
