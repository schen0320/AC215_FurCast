"""Connect two authorized local ZIPs to the frozen DVC pipeline.

Run in a clean, fresh checkout with the pinned Python environment. No network,
credentials, git commit/push or DVC remote/push is used by this entry point.
"""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from pawpularity_inputs import check_hash, expect, import_delivery
from prepare_pawpularity import sha

ROOT = Path(__file__).resolve().parent
DELIVERY_ONLY = {'provenance.json', 'output_validation.json'}
POINTERS = ['artifacts/delivery.dvc', 'artifacts/reference.dvc']


def compare_release(root):
    """Compare every generated table/audit and the complete prepared-photo ZIP."""
    root = Path(root)
    actual = root/'artifacts/processed/pawpularity'
    expected = root/'artifacts/delivery/processed'
    generated = {p.name for p in actual.iterdir() if p.is_file()}
    baseline = {p.name for p in expected.iterdir() if p.is_file()} - DELIVERY_ONLY
    expect(generated == baseline and bool(generated), 'Processed file set differs from delivery')
    comparisons = {}
    for name in sorted(generated):
        comparisons['processed/'+name] = {
            'expected_sha256': sha(expected/name), 'actual_sha256': sha(actual/name)}
    name = 'Pawpularity_Photos_300.zip'
    comparisons[name] = {
        'expected_sha256': sha(root/'artifacts/delivery'/name),
        'actual_sha256': sha(root/'artifacts/processed'/name)}
    for item in comparisons.values():
        item['identical'] = item['expected_sha256'] == item['actual_sha256']
    validation = json.loads((root/'artifacts/validation/rebuild.json').read_text())
    baseline_validation = json.loads((expected/'output_validation.json').read_text())
    return {
        'all_output_bytes_identical': all(i['identical'] for i in comparisons.values()),
        'validation_report_identical': validation == baseline_validation,
        'files': comparisons,
    }


def write_evidence(root, report):
    """Explicit allowlist: no CSVs, images, data archives, cache or credentials."""
    directory = root/'artifacts/reproduction'
    directory.mkdir(parents=True, exist_ok=True)
    (directory/'reproduction.json').write_text(json.dumps(report, indent=2)+'\n')
    allowed = ['artifacts/reproduction/reproduction.json', 'dvc.lock', 'dvc.yaml',
               'params.yaml', 'config/pawpularity-source.json', 'requirements-dvc.lock.txt',
               *POINTERS, 'artifacts/inputs/pawpularity.zip.dvc',
               'artifacts/validation/rebuild.json', 'artifacts/validation/delivery.json']
    target = directory/'FurCast_Pawpularity_Rebuild_Evidence.zip'
    with ZipFile(target, 'w', ZIP_DEFLATED) as z:
        for name in allowed:
            if (root/name).is_file():
                z.write(root/name, name)
    return target


def run(raw_zip, delivery_zip, root=ROOT):
    root = Path(root).resolve()
    raw_zip, delivery_zip = Path(raw_zip).resolve(), Path(delivery_zip).resolve()
    expect(__debug__, 'Do not use python -O')
    expect(platform.python_version() == '3.12.14', 'Use the pinned Python 3.12.14 environment')
    env = dict(os.environ, PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],
               DVC_NO_ANALYTICS='true')

    def command(*args, capture=False):
        result = subprocess.run(args, cwd=root, env=env, check=True, text=True,
                                stdout=subprocess.PIPE if capture else None)
        return result.stdout.strip() if capture else None

    expect(not command('git', 'status', '--porcelain', capture=True),
           'Use a fresh clean checkout; keep existing work and failed-run outputs for review')
    for path in ['artifacts/inputs/pawpularity.zip', 'artifacts/delivery', 'artifacts/reference',
                 'artifacts/raw', 'artifacts/processed', 'artifacts/validation', 'artifacts/reproduction']:
        expect(not (root/path).exists(), 'Fresh checkout required; artifacts already exist')
    expect(shutil.disk_usage(root).free >= 6 * 1024**3, 'Reserve at least 6 GiB free workspace disk')
    pins = {}
    for line in (root/'requirements-dvc.lock.txt').read_text().splitlines():
        if line.strip() and not line.startswith('#'):
            package, version = line.split('==')
            expect(importlib.metadata.version(package) == version, f'Package pin differs: {package}')
            pins[package] = version
    contract = json.loads((root/'config/pawpularity-source.json').read_text())
    report = {'status': 'started', 'dataset_version': contract['version'],
              'git_commit': command('git', 'rev-parse', 'HEAD', capture=True),
              'git_tree': command('git', 'rev-parse', 'HEAD^{tree}', capture=True),
              'python': platform.python_version(), 'platform': platform.system(),
              'machine': platform.machine(), 'packages': pins,
              'raw_rebuild_validated': False, 'same_release_reproduced': False,
              'data_uploaded': False, 'shared_dvc_remote_configured_by_runner': False}
    try:
        print('1/5 Verify the two source archives', flush=True)
        check_hash(raw_zip, contract['archive_sha256'])
        expect(raw_zip.stat().st_size == contract['archive_bytes'], 'Raw ZIP size differs')
        check_hash(delivery_zip, contract['processed_package_sha256'])
        report['input_sha256'] = {'raw': contract['archive_sha256'],
                                  'delivery': contract['processed_package_sha256']}
        print('2/5 Import verified delivery and prior-source fingerprints', flush=True)
        import_delivery(delivery_zip, root/'artifacts/delivery', contract)
        shutil.copytree(root/'artifacts/delivery/reference', root/'artifacts/reference')
        pointers = {name: (root/name).read_bytes() for name in POINTERS}
        command('dvc', 'commit', '--force', *POINTERS)
        expect(all((root/name).read_bytes() == content for name, content in pointers.items()),
               'Frozen delivery/reference pointer changed; stop and review')
        command('dvc', 'repro', 'validate_delivery')
        print('3/5 Copy raw ZIP into the ignored input path and version it', flush=True)
        target = root/'artifacts/inputs/pawpularity.zip'
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raw_zip, target)
        check_hash(target, contract['archive_sha256'])
        command('dvc', 'add', 'artifacts/inputs/pawpularity.zip')
        print('4/5 Rebuild and independently validate real supplied inputs', flush=True)
        command('dvc', 'repro', 'validate_pawpularity')
        report['raw_rebuild_validated'] = True
        print('5/5 Compare every output with the frozen delivery', flush=True)
        report['comparison'] = compare_release(root)
        expect(report['comparison']['all_output_bytes_identical'], 'Rebuilt output bytes differ from delivery')
        expect(report['comparison']['validation_report_identical'], 'Validation report differs from delivery')
        targets = ['artifacts/inputs/pawpularity.zip.dvc', *POINTERS,
                   'extract_pawpularity', 'prepare_pawpularity', 'validate_pawpularity', 'validate_delivery']
        report['dvc_status'] = json.loads(command('dvc', 'status', '--json', *targets, capture=True))
        expect(not report['dvc_status'], 'DVC inputs or outputs changed during the run')
        report.update(status='passed', same_release_reproduced=True)
    except Exception as exc:
        report.update(status='failed', error_type=type(exc).__name__)
        raise
    finally:
        evidence = write_evidence(root, report)
        print(f'Evidence (status={report["status"]}): {evidence.relative_to(root)}', flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-zip', required=True, help='Original petfinder-pawpularity-score.zip')
    parser.add_argument('--delivery-zip', required=True, help='FurCast_Pawpularity_Processed_2026-10-16.zip')
    args = parser.parse_args()
    report = run(args.raw_zip, args.delivery_zip)
    print(json.dumps({key: report[key] for key in ['status', 'git_commit', 'same_release_reproduced']}, indent=2))


if __name__ == '__main__':
    main()
