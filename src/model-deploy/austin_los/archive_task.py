"""Assemble pipeline stage outputs into one portable, immutable archive."""
import argparse
import json
from pathlib import Path
import shutil
from los_cox_deploy.storage import seal, publish
from los_cox_deploy.provenance import capture


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('raw', 'prepared', 'evaluated', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--uri', default='')
    args = parser.parse_args(argv)
    if args.out.exists():
        if any(args.out.iterdir()):
            raise ValueError('Archive output must be new or empty')
        args.out.rmdir()
    shutil.copytree(args.evaluated, args.out)
    shutil.copytree(args.raw, args.out / 'raw')
    # Keep standard local-run directory names for replay and diagnosis.
    for path in args.prepared.iterdir():
        target = args.out / path.name
        if path.is_dir():
            shutil.copytree(path, target)
        else:
            shutil.copyfile(path, target)
    provenance = capture(args.out / 'code')
    release = json.loads((args.out / 'release.json').read_text())
    purpose = release.get('evaluation_purpose', 'promotion')
    status = ('simulated_completed' if release['simulated'] else
              'historical_replay_completed' if purpose == 'historical-replay' else
              'eligible' if release['gate']['eligible_for_deployment'] else 'rejected')
    (args.out / 'run.json').write_text(json.dumps({**provenance, 'run_id': release['run_id'],
        'status': status, 'evaluation_purpose': purpose, 'gate': release['gate'],
        'simulated': release['simulated'], 'production_deployed': False}, indent=2))
    seal(args.out)
    if args.uri:
        publish(args.out, args.uri)


if __name__ == '__main__':
    main()
