"""Pull reviewed DVC snapshots into a Docker volume; never publish data."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

TARGETS = [
    'raw/pawpularity.zip.dvc', 'results/pawpularity/reference.dvc',
    'results/petfinder_adoption/preprocessing.dvc', 'raw/austin_los/raw_austin.dvc',
    'results/breed_identification/preprocessing.dvc',
    'results/breed_identification/experiments/product_v1.dvc',
]


def restore(source=Path('/source'), data=Path('/data'), cache=Path('/cache')):
    credentials = Path('/gcp/application_default_credentials.json')
    if credentials.is_file():
        os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = str(credentials)
    # Without a credential file, ADC can use the VM's attached service account.
    def run(*args):
        subprocess.run(list(args), cwd=data, check=True)
    if not (data/'.git').exists():
        run('git', 'init', '-q')
    if not (data/'.dvc').exists():
        run('dvc', 'init', '-q')
    metadata = {}
    for name in ['.dvc/config', *TARGETS]:
        payload = (source/name).read_bytes()
        destination = data/name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)
        metadata[name] = hashlib.sha256(payload).hexdigest()
    run('dvc', 'cache', 'dir', '--local', str(cache))
    run('dvc', 'config', '--local', 'cache.type', 'copy')
    # Force checkout of exactly these snapshots; the volume is owned by this service.
    run('dvc', 'pull', '--force', *TARGETS)
    state = subprocess.check_output(['dvc', 'status', '--json', *TARGETS], cwd=data, text=True)
    if json.loads(state):
        raise RuntimeError('Restored snapshots do not match their DVC pointers')
    output = Path(os.environ['FURCAST_STAGE_OUTPUT'])/'dvc-restore.json'
    output.write_text(json.dumps({'status': 'passed', 'targets': TARGETS,
        'metadata_sha256': metadata, 'cache_type': 'copy',
        'authentication': 'ADC file or attached VM service account'}, indent=2)+'\n')
    print('All selected DVC snapshots restored and locally verified.', flush=True)


if __name__ == '__main__':
    try:
        restore()
    except Exception:
        print('DVC restore failed. Check remote access and ADC credentials; no downstream stages may run.', file=sys.stderr)
        raise
