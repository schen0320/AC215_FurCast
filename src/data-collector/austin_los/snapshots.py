"""Full current snapshots plus a hash-verified local legacy cache."""
import json
import shutil
from pathlib import Path
import hashlib

INTAKES, OUTCOMES = "pyqf-r2dc", "gsvs-ypi7"

def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2))

def collect(raw, legacy):
    from .fetch_public import main as fetch
    datasets = [INTAKES, OUTCOMES]
    if not legacy.exists():
        datasets += ['wter-evkm', '9t4d-g238']
    fetch(['--out', str(raw), '--datasets', *datasets])
    if not legacy.exists():
        stage = legacy.with_name(legacy.name + '-partial')
        if stage.exists():
            raise ValueError('Incomplete legacy cache; inspect and select a new workdir')
        stage.mkdir()
        for name in ('wter-evkm', '9t4d-g238'):
            shutil.copyfile(raw / f'{name}.json', stage / f'{name}.json')
        write_json(stage / 'manifest.json', {p.name: sha256(p) for p in stage.glob('*.json')})
        stage.rename(legacy)
    hashes = json.loads((legacy / 'manifest.json').read_text())
    for name, digest in hashes.items():
        if sha256(legacy / name) != digest:
            raise ValueError('Legacy cache integrity failure')
        if not (raw / name).exists():
            shutil.copyfile(legacy / name, raw / name)
