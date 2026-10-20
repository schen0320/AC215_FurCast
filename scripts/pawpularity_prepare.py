"""Rebuild the frozen photo delivery from original ZIP and verified fingerprints."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

EXPECTED_RAW='6b57735ba5e6041c79b73833fff267db54e425134efbab42728e3025c712153c'
EXPECTED_PHOTOS='5fe966d538969f897c31a6098f552810db6f58434be5fb5869fc1682afdfe923'
EXPECTED_REFS={'breed.csv':'d7c15280450783724119068e668574f65ad1884d1770181b2f0ff9d7b28ba30d',
               'petfinder.csv':'0dc2e76058f046d8b646c8e0e8f21f79d885554d41f34285e69c71443f6b25ff'}


def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    archive=Path('/source/pawpularity.zip')
    if sha(archive)!=EXPECTED_RAW: raise ValueError('Original ZIP hash mismatch')
    for name,expected in EXPECTED_REFS.items():
        if sha(Path('/reference')/name)!=expected: raise ValueError('Reference fingerprint hash mismatch: '+name)
    raw=Path('/tmp/pawpularity-original');raw.mkdir()
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            dest=(raw/member.filename).resolve()
            if not dest.is_relative_to(raw) or ((member.external_attr>>16)&0o170000)==0o120000:
                raise ValueError('Unsafe original archive member')
            if member.is_dir(): dest.mkdir(parents=True,exist_ok=True)
            else:
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(member) as source,dest.open('wb') as output: shutil.copyfileobj(source,output)
    bundle=Path('/outputs/bundle');bundle.mkdir(exist_ok=False)
    photos=bundle/'Pawpularity_Photos_300.zip'
    zip_tmp=Path('/outputs/zip-tmp');zip_tmp.mkdir()
    subprocess.run([sys.executable,'/preprocessing/prepare_pawpularity.py','--raw',str(raw),
        '--external-manifest','/reference/breed.csv','--external-manifest','/reference/petfinder.csv',
        '--out',str(bundle/'processed'),'--export-images',str(photos),'--size','300','--workers','4'],
        check=True,env={**os.environ,'TMPDIR':str(zip_tmp)})
    zip_tmp.rmdir()
    actual=sha(photos)
    if actual!=EXPECTED_PHOTOS:
        raise ValueError('Rebuilt image archive differs from frozen model input: '+actual)
    subprocess.run([sys.executable,'/preprocessing/validate_pawpularity_outputs.py',
        '--out',str(bundle/'processed'),'--photos',str(photos)],check=True)
    result={'status':'passed','source_sha256':EXPECTED_RAW,'photo_archive_sha256':actual,
        'same_frozen_photo_archive':True,'preprocessing_source':json.loads(Path('/preprocessing/snapshot_source.json').read_text())}
    (bundle/'container_rebuild.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)

if __name__=='__main__': main()
