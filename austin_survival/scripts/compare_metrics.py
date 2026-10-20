"""Compare a metrics_validation.json against the committed reference; exit 1 if any number differs by >= tol.

python scripts/compare_metrics.py [--new PATH] [--reference PATH] [--tol 1e-9]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data_io import results_dir  # noqa: E402


def diff(a, b, path, tol, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append(f'{path}/{key}: present in only one file')
            else:
                diff(a[key], b[key], f'{path}/{key}', tol, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f'{path}: length {len(a)} != {len(b)}')
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, f'{path}[{i}]', tol, out)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(a - b) >= tol:
            out.append(f'{path}: {a} vs {b}')
    elif a != b:
        out.append(f'{path}: {a!r} vs {b!r}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--new', type=Path, default=results_dir() / 'baseline_v1/metrics_validation.json')
    p.add_argument('--reference', type=Path, default=ROOT / 'reference/metrics_validation_baseline_v1.json')
    p.add_argument('--tol', type=float, default=1e-9)
    a = p.parse_args()
    problems = []
    diff(json.loads(a.reference.read_text()), json.loads(a.new.read_text()), '', a.tol, problems)
    if problems:
        print(f'{len(problems)} differences (tol {a.tol}):')
        print('\n'.join(problems[:50]))
        raise SystemExit(1)
    print(f'OK: {a.new} matches {a.reference} within {a.tol}')


if __name__ == '__main__':
    main()
