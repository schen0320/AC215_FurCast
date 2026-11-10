"""Export validation/test episode IDs (IDs only) for a data version and print their md5.

  uv run python scripts/export_split_ids.py --data-dir <dir with labels_*.csv> --version v1 --out splits

Only the episode_id column is parsed (pandas usecols); no test features or labels are read.
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

SPLITS = {'val': 'labels_validation.csv', 'test': 'labels_test.csv'}


def export(data_dir, version, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    for short, filename in SPLITS.items():
        ids = pd.read_csv(Path(data_dir) / filename, usecols=['episode_id'])
        if ids.episode_id.duplicated().any():
            raise ValueError(f'{filename}: duplicated episode_id')
        path = out_dir / f'{short}_ids_{version}.csv'
        ids.to_csv(path, index=False)
        result[path.name] = {'md5': hashlib.md5(path.read_bytes()).hexdigest(), 'n': len(ids)}
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--out', default='splits')
    a = p.parse_args(argv)
    print(json.dumps(export(a.data_dir, a.version, a.out), indent=2))


if __name__ == '__main__':
    main()
