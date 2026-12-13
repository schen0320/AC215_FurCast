"""Build a source-only tar.gz; upload explicitly with cli.py --package."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile


def build_package(target):
    here = Path(__file__).resolve().parent
    src = here.parents[1]
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Only source/config/reference files: no credentials, datasets or model binaries.
        mappings = [(here, 'los_cox'), (src/'data-processor/austin_los', 'los_cox_data'),
                    (src/'common', 'common'), (here/'trainer', 'trainer')]
        for source, name in mappings:
            if not source.is_dir():
                raise FileNotFoundError('Required package source directory: ' + str(source))
            for path in source.rglob('*'):
                rel = path.relative_to(source)
                if any(part in {'tests', '.venv', '__pycache__', '.pytest_cache', 'dist', 'trainer'} for part in rel.parts):
                    continue
                if path.is_file() and (path.suffix in {'.py', '.yaml', '.json'} or (rel.parts[0] == 'splits' and path.suffix == '.csv')):
                    out = root/name/rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, out)
        files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted(root.rglob('*')) if p.is_file()}
        (root/'package-manifest.json').write_text(json.dumps({
            'version': 'v2', 'git_commit': os.getenv('GIT_SHA', 'unknown'), 'files': files}, indent=2))
        with tarfile.open(target, 'w:gz') as tar:
            for path in sorted(root.rglob('*')):
                if path.is_file():
                    tar.add(path, arcname=path.relative_to(root).as_posix())
    return target


def publish_package(project, uri, target):
    from google.cloud import storage
    archive = build_package(target)
    bucket, key = uri[5:].split('/', 1)
    storage.Client(project=project).bucket(bucket).blob(key).upload_from_filename(str(archive))
    print('Uploaded training SOURCE package: ' + uri)
    return uri
