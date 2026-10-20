"""Select training/reuse only when source commits and input hashes match."""
import hashlib
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def main():
    output=Path(os.environ['TEAM_OUTPUT_ROOT'])
    data=Path(os.environ.get('ADOPTION_DATA_DIR',str(Path(os.environ['DATA_ROOT'])/'prepared/petfinder_adoption')))
    source=Path(os.environ['SOURCE_ROOT'])/'raw'
    snapshot=json.loads((ROOT/'team_components/adoption/src/model-training/adoption_training/snapshot.json').read_text())
    files={f'adoption/{name}':data/name for name in snapshot['input_sha256']}
    files.update({f'austin/{name}':source/name for name in ('pyqf-r2dc.json','gsvs-ypi7.json')})
    identity={'sources':{k:v for k,v in json.loads((ROOT/'team_sources.json').read_text()).items() if k in ('breed','adoption','austin')},
              'input_sha256':{name:sha(path) for name,path in files.items()}}
    latest_path=ROOT/'artifacts/team-latest.json'
    latest=json.loads(latest_path.read_text()) if latest_path.exists() else None
    requested=os.environ.get('TEAM_MODE','auto')
    match=latest and latest['identity']==identity and Path(latest['output']).is_dir()
    if requested=='auto': mode='reuse' if match else 'train'
    elif requested in ('train','reuse'): mode=requested
    else: raise ValueError('TEAM_MODE must be auto, train or reuse')
    if mode=='reuse' and not match:
        raise ValueError('No matching saved team run. Use TEAM_MODE=train first or provide the matching model artifacts.')
    output.mkdir(parents=True,exist_ok=False)
    model_root=latest['output'] if mode=='reuse' else str(output.resolve())
    (output/'team_run.json').write_text(json.dumps(dict(identity=identity, mode=mode,
        models_root=model_root, output=str(output.resolve())),indent=2))
    print(mode)

if __name__=='__main__': main()
