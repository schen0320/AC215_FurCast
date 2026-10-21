"""Push actual tracked payloads, then verify a fresh-cache pull from GCS.

Authenticate locally with gcloud auth application-default login first.
This script never prints or copies credentials and never changes bucket IAM.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
POINTERS=[
    'raw/pawpularity.zip.dvc',
    'results/pawpularity/delivery.dvc',
    'results/pawpularity/reference.dvc',
    'results/pawpularity/experiments/baseline_v1.dvc',
    'results/petfinder_adoption/preprocessing.dvc',
    'results/petfinder_adoption/experiments/baseline_v1.dvc',
]
PAYLOADS=[p[:-4] for p in POINTERS]

def hashes(root):
    result={}
    for name in PAYLOADS:
        path=root/name
        files=[path] if path.is_file() else sorted(p for p in path.rglob('*') if p.is_file())
        if not files:
            raise FileNotFoundError(f'Missing real payload: {name}')
        for p in files:
            with p.open('rb') as f:
                result[str(p.relative_to(root))]=hashlib.file_digest(f,'sha256').hexdigest()
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dvc',default='dvc',help='DVC executable with the gs extra installed')
    p.add_argument('--report',type=Path,default=Path('outputs/gcs_roundtrip.json'))
    a=p.parse_args()
    dvc=shutil.which(a.dvc)
    if not dvc:
        raise FileNotFoundError('Install dvc[gs] before running this script.')
    a.report.parent.mkdir(parents=True,exist_ok=True)
    report={'status':'running','started_at_utc':datetime.now(timezone.utc).isoformat(),
            'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'pointers':POINTERS, 'fresh_cache':True}
    try:
        before=hashes(ROOT)
        subprocess.run([dvc,'push',*POINTERS],cwd=ROOT,check=True)
        with tempfile.TemporaryDirectory(prefix='furcast-gcs-consumer-') as tmp:
            dest=Path(tmp)
            subprocess.run(['git','init','-q'],cwd=dest,check=True)
            subprocess.run([dvc,'init','-q'],cwd=dest,check=True)
            # Copy only versioned remote URLs, never config.local or credential files.
            shutil.copyfile(ROOT/'.dvc/config',dest/'.dvc/config')
            for name in POINTERS:
                target=dest/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,target)
            subprocess.run([dvc,'pull',*POINTERS],cwd=dest,check=True)
            after=hashes(dest)
            if before!=after:
                raise ValueError('Restored payload hashes differ from the upload source.')
        report.update(status='passed',files_verified=len(before),sha256=before,
                      gcs_push_verified=True,gcs_fresh_pull_verified=True)
    except Exception as error:
        report.update(status='failed',error_type=type(error).__name__,
                      gcs_roundtrip_verified=False)
        raise
    finally:
        report['finished_at_utc']=datetime.now(timezone.utc).isoformat()
        a.report.write_text(json.dumps(report,indent=2)+'\n')
    print(f'Verified {len(before)} files through GCS. Report: {a.report}')

if __name__=='__main__':
    main()
