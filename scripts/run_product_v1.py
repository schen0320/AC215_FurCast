"""Run the complete, deterministic current-data product_v1 pipeline."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import sys
from pathlib import Path
import platform
import subprocess
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import baseline_eda
from scripts import (check_early_exits, check_window_support, evaluate_product_outputs,
                     run_eval, run_landmark_eval, run_tier_snapshot_eval, train_baselines)
from src.paths import RESULTS_DIR, ROOT, load_config


PACKAGES = ('numpy', 'scipy', 'pandas', 'scikit-learn', 'scikit-survival', 'lifelines', 'matplotlib',
            'PyYAML', 'pytest')


def _run_metadata(config):
    try:
        commit = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
        dirty = bool(subprocess.check_output(['git', '-C', str(ROOT), 'status', '--porcelain'], text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    versions = {}
    for package in PACKAGES:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'git_commit': commit,
        'git_dirty': dirty,
        'python': platform.python_version(),
        'dependencies': versions,
        'config': config,
    }


def _write_run_log(path, metadata, steps):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**metadata, 'steps': steps}, indent=2, default=str) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    config_args = ['--config', args.config] if args.config else []
    output_dir = RESULTS_DIR / 'product_v1'
    log_path = output_dir / 'run_log.json'
    metadata = _run_metadata(config)
    steps = []
    actions = (
        ('eda', baseline_eda.main),
        ('check_window_support', check_window_support.main),
        ('check_early_exits', check_early_exits.main),
        ('train_baselines', train_baselines.main),
        ('run_eval', run_eval.main),
        ('evaluate_product_outputs', evaluate_product_outputs.main),
        ('run_landmark_eval', run_landmark_eval.main),
        ('run_tier_snapshot_eval', run_tier_snapshot_eval.main),
    )
    for name, action in actions:
        step = {'name': name, **_run_metadata(config), 'status': 'running'}
        steps.append(step)
        _write_run_log(log_path, metadata, steps)
        started = time.monotonic()
        try:
            action(config_args)
            step['status'] = 'completed'
        except Exception as error:
            step['status'] = 'failed'
            step['error'] = f'{type(error).__name__}: {error}'
            raise
        finally:
            step['duration_seconds'] = round(time.monotonic() - started, 3)
            step['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
            _write_run_log(log_path, metadata, steps)


if __name__ == '__main__':
    main()