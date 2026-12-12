"""Capture Austin executable source, configs and lockfiles for replay."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
CODE_PATHS = ['src/data-collector', 'src/data-processor/austin_los', 'src/model-training/austin_los',
              'src/model-deploy/austin_los', 'src/ml-workflow/austin_los',
              'src/deploy/cloud-run/austin', 'src/common/austin_artifacts.py']


def files():
    paths = []
    for name in CODE_PATHS:
        root = ROOT / name
        paths.extend(root.rglob('*') if root.is_dir() else [root])
    excluded = {'tests', '.venv', '__pycache__', 'outputs', 'wandb', 'build', 'dist'}
    return sorted(p for p in paths if p.is_file() and not p.name.startswith('test_') and not excluded.intersection(p.relative_to(ROOT).parts)
                  and not any(part.endswith('.egg-info') for part in p.parts)
                  and (p.suffix in {'.py', '.json', '.yaml', '.toml', '.lock', '.txt', '.sh'}
                       or (p.suffix == '.csv' and p.parent.name == 'splits') or p.name.startswith('Dockerfile')))


def code_identity():
    hashes = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files()}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def capture(out):
    out = Path(out)
    for path in files():
        target = out / 'source' / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    try:
        sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        sha = os.getenv('GIT_SHA', 'unknown')
    metadata = {'git_sha': sha, 'code_hash': code_identity(),
                'packages': sorted(f'{d.metadata["Name"]}=={d.version}' for d in importlib.metadata.distributions())}
    (out / 'environment.json').write_text(json.dumps(metadata, indent=2))
    return metadata
