"""Standalone collection task used by local users and the MS5 pipeline."""
import argparse
import json
from pathlib import Path
import shutil
from .snapshots import collect, sha256


def acquire(out, *, simulated=False, revision=0, raw_dir=None, legacy_cache=None):
    out = Path(out)
    if out.exists():
        if any(out.iterdir()):
            raise ValueError('Output must be new or empty')
        out.rmdir()
    if simulated:
        from .simulate import simulate
        simulate(out, revision)
    elif raw_dir:
        # Preserve source metadata as well as the four tables for offline replay.
        manifest = json.loads((Path(raw_dir) / 'manifest.json').read_text())
        if manifest.get('complete') is not True:
            raise ValueError('Offline snapshot is incomplete')
        for table in manifest['tables']:
            if sha256(Path(raw_dir) / (table['dataset_id'] + '.json')) != table['sha256']:
                raise ValueError('Offline snapshot checksum mismatch')
        shutil.copytree(raw_dir, out)
        for name in ('pyqf-r2dc', 'gsvs-ypi7', 'wter-evkm', '9t4d-g238'):
            if not (out / f'{name}.json').is_file():
                raise ValueError(f'Missing source table {name}')
    else:
        collect(out, Path(legacy_cache) if legacy_cache else out.parent / 'legacy')
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--mode', choices=['real', 'simulated'], required=True)
    parser.add_argument('--revision', type=int, default=0)
    parser.add_argument('--raw-dir', type=Path)
    args = parser.parse_args(argv)
    acquire(args.out, simulated=args.mode == 'simulated', revision=args.revision, raw_dir=args.raw_dir)


if __name__ == '__main__':
    main()
