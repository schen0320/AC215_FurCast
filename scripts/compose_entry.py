"""Initialize named volumes and route batch stages to a fresh run directory."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

INPUTS = {
    'pawpularity': ['/data/raw/pawpularity.zip', '/data/results/pawpularity/reference'],
    'adoption': ['/data/results/petfinder_adoption/preprocessing'],
    'austin': ['/data/raw/austin_los/raw_austin'],
    'breed': ['/data/results/breed_identification/preprocessing',
              '/data/results/breed_identification/experiments/product_v1'],
}
TERMINAL = ['pawpularity-sample', 'adoption-evaluate', 'austin-evaluate', 'breed-evaluate']


def bootstrap(source=Path('/source'), storage=Path('/runs'), volumes=None):
    uid, gid = int(os.environ.get('FURCAST_UID', 1000)), int(os.environ.get('FURCAST_GID', 1000))
    for path in (volumes or [storage, Path('/data'), Path('/cache')]):
        path.mkdir(parents=True, exist_ok=True)
        os.chown(path, uid, gid)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    out = storage/run_id
    out.mkdir()
    for name in ('adoption', 'breed', 'austin', 'austin-workspace/results'):
        (out/name).mkdir(parents=True, exist_ok=True)
    (out/'austin-workspace/results/austin_los').symlink_to(out/'austin')
    files = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in source.rglob('*') if p.is_file()}
    pointers = {str(p.relative_to(source)): p.read_text() for p in source.rglob('*.dvc') if p.is_file()}
    (out/'request.json').write_text(json.dumps({'modules': list(INPUTS),
        'source_revision': 'sha256:'+hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
        'source_sha256': files, 'dvc_pointers': pointers, 'container_inputs': INPUTS,
        'data_source': 'dvc_remote', 'run_id': run_id}, indent=2)+'\n')
    for path in [out, *out.rglob('*')]:
        if not path.is_symlink():
            os.chown(path, uid, gid)
    temporary = storage/('.active-'+uuid.uuid4().hex)
    temporary.write_text(json.dumps({'run_id': run_id})+'\n')
    os.chown(temporary, uid, gid)
    temporary.replace(storage/'active.json')
    print(f'Initialized run {run_id}; outputs are in the runs volume.', flush=True)


def main():
    stage, *command = sys.argv[1:]
    if stage == 'bootstrap':
        bootstrap()
        return
    control = json.loads(Path('/runs/active.json').read_text())
    out = Path('/runs')/control['run_id']
    os.environ.update(FURCAST_STAGE_OUTPUT=str(out), FURCAST_ROOT=str(out/'austin-workspace'),
        ADOPTION_DATA_DIR=INPUTS['adoption'][0], AUSTIN_RAW_DIR=INPUTS['austin'][0],
        BREED_DATA_DIR=INPUTS['breed'][0], BREED_MODEL_DIR=INPUTS['breed'][1])
    log_path = out/(stage+'.log')
    status = {'stage': stage, 'started_at_utc': datetime.now(timezone.utc).isoformat()}
    if stage == 'restore':
        args = [sys.executable, '/pipeline/restore_dvc.py']
    elif stage == 'exec':
        stage = command.pop(0)
        status['stage'] = stage
        log_path = out/(stage+'.log')
        args = [x.replace('/run/', str(out)+'/') for x in command]
    else:
        args = [sys.executable, '/pipeline/e2e_stage.py', stage]
    code = 1
    try:
        with log_path.open('w') as log:
            process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                print(line, end='', flush=True)
                log.write(line); log.flush()
            code = process.wait()
    finally:
        status.update(exit_code=code, finished_at_utc=datetime.now(timezone.utc).isoformat())
        (out/(stage+'-status.json')).write_text(json.dumps(status, indent=2)+'\n')
    if code == 0 and stage == 'complete':
        for name in TERMINAL:
            record = json.loads((out/(name+'-status.json')).read_text())
            if record['exit_code'] != 0:
                raise RuntimeError(f'Unsuccessful stage: {name}')
        print(f'Pipeline passed. Run: {control["run_id"]}', flush=True)
    sys.exit(code)


if __name__ == '__main__':
    main()
