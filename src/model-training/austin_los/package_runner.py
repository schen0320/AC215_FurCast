"""Runtime entry point: download actual training code, verify and execute it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--package-uri', required=True)
    a, training_args = p.parse_known_args()
    with tempfile.TemporaryDirectory(prefix='austin-code-') as tmp:
        root = Path(tmp)
        archive = root/'trainer.tar.gz'
        if a.package_uri.startswith('gs://'):
            from google.cloud import storage
            bucket, key = a.package_uri[5:].split('/', 1)
            storage.Client().bucket(bucket).blob(key).download_to_filename(str(archive))
        else:
            import shutil
            shutil.copyfile(a.package_uri, archive)
        code = root/'code'
        code.mkdir()
        with tarfile.open(archive, 'r:gz') as tar:
            # Reject links as well as traversal before extracting executable source.
            for m in tar.getmembers():
                if not (m.isfile() or m.isdir()):
                    raise ValueError('Only regular package files/directories are allowed')
            tar.extractall(code, filter='data')
        manifest = json.loads((code/'package-manifest.json').read_text())
        for name, expected in manifest['files'].items():
            path = (code/name).resolve()
            if not path.is_relative_to(code.resolve()):
                raise ValueError('Unsafe package manifest path')
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError('Package checksum mismatch: ' + name)
        env = dict(os.environ, PYTHONPATH=str(code), GIT_SHA=manifest['git_commit'])
        subprocess.run([sys.executable, '-m', 'trainer.task', *training_args],
                       cwd=code, env=env, check=True)


if __name__ == '__main__':
    main()
