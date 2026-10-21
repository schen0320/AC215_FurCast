"""Offline batch stages; inputs are read-only and outputs belong to one run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile


def run(*args, cwd=None):
    subprocess.run([sys.executable, *map(str, args)], check=True, cwd=cwd)


def inventory(root):
    root = Path(root)
    paths = [root] if root.is_file() else sorted(p for p in root.rglob('*') if p.is_file())
    if not paths:
        raise FileNotFoundError(f'Empty or missing input: {root}')
    result = {}
    for path in paths:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        result[str(path.relative_to(root.parent if root.is_file() else root))] = digest
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage')
    args = parser.parse_args()
    out = Path(os.environ.get('FURCAST_STAGE_OUTPUT', '/run'))
    adoption = os.environ.get('ADOPTION_DATA_DIR', '/inputs/adoption')
    austin = os.environ.get('AUSTIN_RAW_DIR', '/inputs/austin')
    breed = Path(os.environ.get('BREED_DATA_DIR', '/inputs/breed'))
    breed_model = Path(os.environ.get('BREED_MODEL_DIR', '/inputs/breed-model'))
    if args.stage == 'ingest':
        request = json.loads((out/'request.json').read_text())
        records = {}
        for module, paths in request['container_inputs'].items():
            records[module] = {path: inventory(path) for path in paths}
        (out/'input-versions.json').write_text(json.dumps(records, indent=2)+'\n')
    elif args.stage == 'adoption-prepare':
        sys.path.insert(0, '/app')
        from data import load_prepared
        data = load_prepared(Path(adoption))
        (out/'adoption').mkdir(exist_ok=True)
        (out/'adoption/prepared-validation.json').write_text(json.dumps({
            'snapshot_sha256': data.snapshot_sha256,
            'preprocessing_mode': 'reuse_frozen_prepared_matrices',
            'raw_preprocessing_rebuilt': False}, indent=2)+'\n')
    elif args.stage == 'adoption-train':
        run('/app/train.py', '--data-dir', adoption, '--run-dir', out/'adoption/model')
        run('/app/evaluate_test.py', '--data-dir', adoption, '--run-dir', out/'adoption/model')
    elif args.stage == 'austin-prepare':
        run('-m', 'los_cox_data.run_data_pipeline', '--data-root', austin,
            '--out', str(out/'austin') if os.environ.get('FURCAST_STAGE_OUTPUT') else '/workspace/results/austin_los')
    elif args.stage == 'austin-workflow':
        run('-m', 'los_cox_workflow.run_product_v1')
    elif args.stage == 'breed-prepare':
        run('-m', 'breed_identification.audit_data', '--manifest', breed/'splits_v1/image_splits.csv',
            '--image-root', breed/'images_v1', '--output', out/'breed/data-audit.json')
    elif args.stage == 'breed-evaluate':
        run('-m', 'breed_identification.evaluate', '--manifest', breed/'splits_v1/image_splits.csv',
            '--image-root', breed/'images_v1', '--checkpoint', breed_model/'best_model.pth',
            '--output-dir', out/'breed/evaluation')
    elif args.stage == 'pawpularity-sample':
        archive = out/'pawpularity/bundle/Pawpularity_Photos_300.zip'
        with zipfile.ZipFile(archive) as source:
            member = next(n for n in source.namelist() if n.lower().endswith('.jpg'))
            sample = out/'pawpularity/sample.jpg'
            sample.write_bytes(source.read(member))
        result = subprocess.run([sys.executable, '/app/pawpularity_baseline.py', 'predict',
            '--artifacts', str(out/'pawpularity/model'), '--image', str(sample), '--prepared'],
            check=True, text=True, capture_output=True)
        (out/'pawpularity/sample-prediction.json').write_text(json.dumps({
            'source_member': member, 'prediction': json.loads(result.stdout)}, indent=2)+'\n')
    elif args.stage == 'complete':
        request = json.loads((out/'request.json').read_text())
        records = json.loads((out/'input-versions.json').read_text())
        for paths in records.values():
            for path, expected in paths.items():
                if inventory(path) != expected:
                    raise ValueError(f'Input changed during execution: {path}')
        (out/'result.json').write_text(json.dumps({'status': 'passed',
            'modules': request['modules'], 'source_revision': request['source_revision'],
            'input_versions': 'input-versions.json',
            'outputs': {module: inventory(out/module) for module in request['modules']}}, indent=2)+'\n')
    else:
        raise ValueError(f'Unknown stage: {args.stage}')


if __name__ == '__main__':
    main()
