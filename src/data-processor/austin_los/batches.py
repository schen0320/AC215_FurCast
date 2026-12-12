"""Frozen promotion cohorts and one real evaluation attempt per release batch."""
import json
from pathlib import Path

from los_cox_data.ms5_data import InsufficientData, effective_hash, canonical_hash


def freeze(root, x, y, audit):
    root = Path(root) / audit['batch_id']
    root.mkdir(parents=True, exist_ok=True)
    chosen = y.loc[y.split.eq('test')].copy()
    features = x.loc[x.episode_id.isin(chosen.episode_id)]
    manifest = {'batch_id': audit['batch_id'], 'observed_until': audit['as_of'],
                'window': audit['windows']['test'], 'cohort_hash': effective_hash(features, chosen),
                'episode_ids': sorted(chosen.episode_id.tolist()),
                'animal_ids': sorted(chosen.animal_id.unique().tolist())}
    state = {'batch_id': audit['batch_id'], 'manifest_hash': canonical_hash(manifest)}
    state_path = root / 'state.json'
    if state_path.exists() and json.loads(state_path.read_text()) != state:
        raise InsufficientData('frozen_batch_changed: restored batch state differs')
    target = root / 'manifest.json'
    if target.exists():
        if json.loads(target.read_text()) != manifest:
            raise InsufficientData('frozen_batch_changed: inspect source corrections; do not silently replace cohort')
    else:
        with target.open('x') as stream:
            json.dump(manifest, stream, indent=2)
    state_path.write_text(json.dumps(state, indent=2))
    return target


def reserve(manifest_path, candidate_id, simulated=False):
    """Reserve BEFORE scoring. An interrupted evaluation is conservatively consumed.

    Caller holds the workflow lock. GCS pipeline adds a create-only remote claim.
    Simulations allow repeat attempts and can never authorize production.
    """
    path = Path(manifest_path).parent / 'consumed.json'
    if simulated:
        return
    if path.exists():
        raise InsufficientData('evaluation_batch_consumed: use the next mature release batch')
    with path.open('x') as stream:
        json.dump({'candidate_id': candidate_id, 'status': 'reserved_before_scoring'}, stream)


def check_available(manifest_path, simulated=False):
    if not simulated and (Path(manifest_path).parent / 'consumed.json').exists():
        raise InsufficientData('evaluation_batch_consumed: retraining cannot reuse this promotion batch')
