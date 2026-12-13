"""Austin task orchestration; optional immutable GCS archives, never deployment."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import shutil
import sys
import uuid

from los_cox_deploy.release import REPO, sha256, verify_release, evaluate
from los_cox_data.ms5_data import (INTAKES, OUTCOMES, InsufficientData, canonical_hash, cohorts,
                      effective_hash, export_bundle, read_current, source_asof, promotion_window)
from los_cox.retrain import train_pair
from los_cox_data.batches import freeze, check_available, reserve
from los_cox_deploy.storage import seal, publish, claim_batch
from los_cox_deploy.provenance import CODE_PATHS, code_identity, capture

sys.path.insert(0, str(REPO / "src/data-collector"))
from austin_los.ms5_task import acquire
from austin_los.simulate import simulate

HERE = Path(__file__).resolve().parent
TRAINING = REPO / 'src/model-training/austin_los'


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False, default=str) + '\n')
    temporary.replace(path)


@contextmanager
def lock(root):
    with (root / '.lock').open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('Another Austin workflow owns this state directory') from error
        yield


def load_policy(path):
    references = json.loads(Path(path).read_text())
    return {**json.loads((REPO / references['preprocessing_config']).read_text()),
            **json.loads((REPO / references['validation_config']).read_text())}


def execute(args):
    policy = load_policy(args.config)
    if args.batch_month:
        policy['cohorts']['batch_month'] = args.batch_month
    purpose = getattr(args, 'evaluation_purpose', 'promotion')
    replay = purpose == 'historical-replay'
    policy['cohorts']['evaluation_purpose'] = purpose
    namespace = args.mode + ('-historical-replay' if replay else '')
    root = args.workdir.resolve() / namespace
    root.mkdir(parents=True, exist_ok=True)
    with lock(root):
        write_json(root / 'state-schema.json', {'version': 2, 'mode': args.mode})
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
        run = root / 'runs' / run_id
        run.mkdir(parents=True)
        provenance = capture(run / 'code')
        simulated = args.mode == 'simulated'
        record = {'run_id': run_id, 'simulated': simulated, 'status': 'running',
                  'evaluation_purpose': purpose, 'production_deployed': False, 'git_sha': provenance['git_sha'],
                  'code_hash': code_identity(), 'config': policy,
                  'dependency_lock_sha256': sha256(TRAINING / 'uv.lock')}
        pending_state = pending_approved = None
        try:
            raw = run / 'raw'
            acquire(raw, simulated=simulated, revision=args.simulation_revision,
                    raw_dir=args.raw_dir, legacy_cache=root / 'legacy')
            record['source_hashes'] = {p.name: sha256(p) for p in raw.glob('*.json')}
            frames, quality = read_current(raw)
            record['data_quality'] = quality
            write_json(root / 'ingestion.json', {'run_id': run_id, 'source_hashes': record['source_hashes']})
            baseline_hash = sha256(args.incumbent) if args.incumbent else None
            if args.incumbent:
                # Check bytes even when the manifest and source fingerprint did not change.
                verify_release(args.incumbent)
            legacy_hashes = {name: record['source_hashes'][name] for name in record['source_hashes']
                             if name in ('wter-evkm.json', '9t4d-g238.json')}
            as_of = args.as_of or ('2028-01-01T00:00:00-06:00' if simulated else datetime.now(timezone.utc).isoformat())
            if not simulated:
                as_of = source_asof(raw, args.as_of)
            # A fresh snapshot can make a new cohort mature even if its rows did
            # not change. Include the cohort, not the daily wall clock.
            record['evaluation_cycle'] = promotion_window(as_of, policy['cohorts'])[1].strftime('%Y-%m')
            source_fingerprint = canonical_hash([
                {name: json.loads(frame.to_json(orient='records')) for name, frame in frames.items()},
                legacy_hashes, record['code_hash'], policy, baseline_hash, args.as_of, record['evaluation_cycle']])
            record['source_fingerprint'] = source_fingerprint
            state = root / 'completed.json'
            previous = json.loads(state.read_text()) if state.exists() else {}
            # A later scheduled check alone is not evidence of new observations.
            if previous.get('source_fingerprint') == source_fingerprint and not args.force:
                record['status'] = 'skipped_no_meaningful_change'
                return record
            x, y, audit = cohorts(frames, as_of, policy['cohorts'], TRAINING / 'splits/test_ids_v1.csv')
            record['cohorts'] = audit
            data_hash = effective_hash(x, y)
            # Legacy bytes are immutable after initial acquisition, and influence LGBM.
            record['dataset_hash'] = canonical_hash([data_hash, legacy_hashes])
            fingerprint = canonical_hash([record['dataset_hash'], record['code_hash'], policy, baseline_hash])
            record['fingerprint'] = fingerprint
            if previous.get('fingerprint') == fingerprint and not args.force:
                record['status'] = 'skipped_no_meaningful_change'
                pending_state = {**previous, 'source_fingerprint': source_fingerprint}
                return record
            if args.require_durable_state and not simulated and not replay and not args.gcs_prefix:
                raise InsufficientData('durable GCS state required for real CI evaluation')
            batch_manifest = freeze(root / 'batches', x, y, audit)
            check_available(batch_manifest, simulated or replay)
            shutil.copyfile(batch_manifest, run / 'batch-manifest.json')
            current = run / 'current'
            export_bundle(x, y, current, audit)
            if simulated:
                # Fixtures exercise the two Austin models on current-schema data only.
                combined = current
                record['legacy_mode'] = 'simulated_current_only; real mode uses legacy combined data'
            else:
                from los_cox_data.build_combined import build_combined
                combined = run / 'combined'
                build_combined(raw, current, combined)
                record['legacy_mode'] = 'approved EOD/retain-current combined adapter'
            models = train_pair(current, combined, run / 'candidate', policy['seed'])
            def before_score():
                if args.gcs_prefix and not simulated and not replay:
                    claim_batch(args.gcs_prefix.rstrip('/') + '/real', audit['batch_id'], run_id)
                reserve(batch_manifest, run_id, simulated or replay)
            decision, deployment, compatibility = evaluate(current, models, run,
                metadata=record, incumbent_path=args.incumbent, before_score=before_score,
                tolerance=policy['policy']['comparison_tolerance'],
                bootstrap_repeats=policy['policy'].get('bootstrap_repeats', 200))
            record.update(deployment=deployment, compatibility=compatibility)
            record['status'] = 'eligible' if decision['eligible_for_deployment'] else 'rejected'
            if simulated:
                record['status'] = 'simulated_completed'
            if replay:
                record['status'] = 'historical_replay_completed'
            record['gate'] = decision
            # Completed rejection is not an infrastructure failure; unchanged inputs need not train again.
            pending_state = {'fingerprint': fingerprint, 'source_fingerprint': source_fingerprint,
                             'run_id': run_id, 'status': record['status']}
            if decision['eligible_for_deployment']:
                pending_approved = {'run_id': run_id, 'release': str((run / 'release.json').relative_to(root)),
                                    'release_sha256': sha256(run / 'release.json')}
            return record
        except InsufficientData as error:
            record.update(status='blocked', reason=str(error), data_support=error.details)
            return record
        except Exception as error:
            record.update(status='failed', reason=str(error))
            raise
        finally:
            write_json(run / 'run.json', record)
            write_json(root / 'latest.json', record)
            # Archive even blocked runs: their raw snapshot explains the decision.
            seal(run)
            if args.gcs_prefix:
                try:
                    publish(run, args.gcs_prefix.rstrip('/') + '/' + namespace + '/runs/' + run_id)
                except Exception as error:
                    write_json(root / 'latest.json', {**record, 'status': 'archive_failed', 'reason': str(error)})
                    raise
            if pending_state is not None:
                write_json(root / 'completed.json', pending_state)
            if pending_approved is not None:
                write_json(root / 'approved.json', pending_approved)
            print(json.dumps({'run_id': run_id, 'status': record['status'], 'report': str(run / 'run.json')}))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['real', 'simulated'], required=True)
    parser.add_argument('--evaluation-purpose', choices=['promotion', 'historical-replay'], default='promotion')
    parser.add_argument('--deploy', choices=['dry-run'], default='dry-run')
    parser.add_argument('--config', type=Path, default=HERE / 'configs/ms5.json')
    parser.add_argument('--workdir', type=Path, default=REPO / 'outputs/austin-ms5')
    parser.add_argument('--raw-dir', type=Path, help='Existing four-table raw snapshot; no download')
    parser.add_argument('--as-of', help='Timezone-aware snapshot boundary; default today, fixed future date in simulation')
    parser.add_argument('--incumbent', type=Path, help='Trusted, hash-pinned Austin release manifest')
    parser.add_argument('--simulation-revision', type=int, default=0)
    parser.add_argument('--batch-month', help='Frozen intake month YYYY-MM; default latest fully mature month')
    parser.add_argument('--gcs-prefix', help='Opt-in immutable archive prefix, e.g. gs://existing-bucket/austin/ms5')
    parser.add_argument('--require-durable-state', action='store_true', help='Fail closed in ephemeral real CI without GCS')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args(argv)
    if args.mode == 'real' and args.simulation_revision:
        parser.error('--simulation-revision is only valid in simulated mode')
    result = execute(args)
    return 2 if result['status'] in ('blocked', 'rejected') else 0


if __name__ == '__main__':
    raise SystemExit(main())
