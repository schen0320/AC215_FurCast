"""Translate expected ML decisions into CI results without hiding execution errors."""
import argparse
import hashlib
import json
import os
from pathlib import Path


def decision(report, exit_code):
    status = report.get('status')
    expected = {'blocked', 'rejected'}
    completed = {'eligible', 'simulated_completed', 'historical_replay_completed',
                 'skipped_no_meaningful_change'}
    if not ((exit_code == 2 and status in expected) or (exit_code == 0 and status in completed)):
        raise RuntimeError(f'Austin execution failed: exit={exit_code}, status={status}')
    eligible = (status == 'eligible' and report.get('simulated') is False
                and report.get('evaluation_purpose') == 'promotion'
                and report.get('gate', {}).get('eligible_for_deployment') is True
                and report.get('gate', {}).get('policy_passed') is True)
    if status == 'eligible' and not eligible:
        raise RuntimeError('Inconsistent eligibility report')
    return eligible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exit-code', type=int, required=True)
    args = parser.parse_args()
    root = Path('outputs/austin-ms5') / os.environ['STATE_NAMESPACE']
    report = json.loads((root / 'latest.json').read_text())
    eligible = decision(report, args.exit_code)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
        stream.write(f'eligible={str(eligible).lower()}\n')
        if eligible:
            stream.write(f"release={root / 'runs' / report['run_id'] / 'release.json'}\n")
            previous = hashlib.sha256(Path('outputs/austin-baseline/release.json').read_bytes()).hexdigest()
            stream.write(f'previous={previous}\n')
    reasons = report.get('gate', {}).get('reasons', [])
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
        stream.write('## Austin model decision\n\n```json\n' + json.dumps({
            'status': report['status'], 'run_id': report['run_id'],
            'evaluation_purpose': report['evaluation_purpose'],
            'simulated': report['simulated'], 'eligible_for_deployment': eligible,
            'reason': report.get('reason'), 'gate_reasons': reasons,
            'production_deployed': False,
        }, indent=2) + '\n```\n\nA completed check does not mean a model was deployed.\n')


if __name__ == '__main__':
    main()
