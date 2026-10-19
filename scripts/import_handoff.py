"""Normalize the existing authorized handoff into the Compose prepared-data layout.

Uses repository code only; never executes scripts or loads joblib from the handoff.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from baselines.run import digest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--starter-dir', type=Path, required=True, help='Extracted FurCast_Data_Starter directory')
    p.add_argument('--images-dir', type=Path, required=True, help='Restored Oxford Part_1/Part_2 ZIPs and Stanford ZIP')
    p.add_argument('--out', type=Path, required=True, help='New input root for DATA_ROOT')
    a = p.parse_args()
    required = [a.starter_dir/'raw/pyqf-r2dc.json', a.starter_dir/'raw/gsvs-ypi7.json']
    required += [a.starter_dir/'results'/name for name in ('oxford', 'stanford_dogs', 'petfinder_adoption', 'austin_legacy_arrays')]
    required += [a.images_dir/name for name in ('Oxford_Pet_Images_Part_1.zip', 'Oxford_Pet_Images_Part_2.zip', 'Stanford_Dogs_224_Preprocessed.zip')]
    missing = [str(f) for f in required if not f.exists()]
    if missing:
        raise FileNotFoundError('\n'.join(missing))
    a.out.mkdir(parents=True, exist_ok=False)
    prepared = a.out/'prepared'; prepared.mkdir()
    for name in ('oxford', 'stanford_dogs', 'petfinder_adoption', 'austin_legacy_arrays'):
        shutil.copytree(a.starter_dir/'results'/name, prepared/name)
    def run(script, *args):
        subprocess.run([sys.executable, str(ROOT/script), *map(str,args)], check=True)
    run('restore_oxford_images.py', '--parts', a.images_dir, '--out', a.out/'oxford_images.tar.gz')
    shutil.copy2(a.images_dir/'Stanford_Dogs_224_Preprocessed.zip', prepared/'Stanford_Dogs_224_Preprocessed.zip')
    # The actual v0.4 Drive handoff contains older binary current arrays. Rebuild
    # current labels from frozen snapshots, never silently reinterpret those files.
    run('furcast_data.py', 'austin', '--era', 'current', '--intakes', required[0], '--outcomes', required[1],
        '--cutoff', '2026-10-11T19:00:00-05:00', '--out', a.out/'current-label-rebuild')
    run('export_competing_arrays.py', '--input', a.out/'current-label-rebuild', '--out', prepared/'austin_current_arrays')
    files = [f for f in required if f.is_file()]
    (a.out/'handoff_import.json').write_text(json.dumps({'source_sha256': {str(f):digest(f) for f in files},
        'current_schema': 'Rebuilt competing-risk labels from frozen source snapshots',
        'pawpularity': 'excluded'}, indent=2))
    print('Set DATA_ROOT='+str(a.out.resolve()), flush=True)


if __name__ == '__main__':
    main()
