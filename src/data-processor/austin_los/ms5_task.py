"""Standalone Austin preprocessing task; never trains or publishes models."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from los_cox_data.ms5_data import read_current, cohorts, export_bundle, effective_hash, InsufficientData, source_asof
from los_cox_data.batches import freeze


def prepare(raw, out, *, as_of, policy, historical_ids, simulated=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    frames, quality = read_current(raw)
    (out / 'quality.json').write_text(json.dumps(quality, indent=2))
    x, y, audit = cohorts(frames, as_of, policy, historical_ids)
    export_bundle(x, y, out / 'current', audit)
    if not simulated:
        from los_cox_data.build_combined import build_combined
        build_combined(raw, out / 'current', out / 'combined')
    batch = freeze(out / 'batches', x, y, audit)
    result = {'evaluation_purpose': policy.get('evaluation_purpose', 'promotion'), 'simulated': simulated, 'batch_id': audit['batch_id'], 'dataset_hash': effective_hash(x, y),
              'batch_manifest': str(batch.relative_to(out)), 'status': 'prepared'}
    (out / 'preparation.json').write_text(json.dumps(result, indent=2))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--historical-ids', type=Path, required=True)
    parser.add_argument('--mode', choices=['real', 'simulated'], required=True)
    parser.add_argument('--evaluation-purpose', choices=['promotion', 'historical-replay'], default='promotion')
    parser.add_argument('--as-of', default='')
    parser.add_argument('--batch-month', default='')
    args = parser.parse_args(argv)
    policy = json.loads(args.config.read_text())['cohorts']
    policy['evaluation_purpose'] = args.evaluation_purpose
    if args.batch_month:
        policy['batch_month'] = args.batch_month
    as_of = args.as_of or ('2028-01-01T00:00:00-06:00' if args.mode == 'simulated' else datetime.now(timezone.utc).isoformat())
    if args.mode == 'real':
        as_of = source_asof(args.raw, args.as_of or None)
    stamp = datetime.fromisoformat(as_of)
    if stamp.tzinfo is None or (args.mode == 'real' and stamp > datetime.now(timezone.utc)):
        raise ValueError('Real as-of must be timezone-aware and not future')
    try:
        print(json.dumps(prepare(args.raw, args.out, as_of=as_of, policy=policy,
            historical_ids=args.historical_ids, simulated=args.mode == 'simulated')))
    except InsufficientData as error:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'preparation.json').write_text(json.dumps({'status': 'blocked', 'reason': str(error)}))
        raise SystemExit(2) from error


if __name__ == '__main__':
    main()
