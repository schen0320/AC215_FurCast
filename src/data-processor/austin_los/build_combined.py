"""Build a working combined dataset from this run's current bundle and raw legacy.

Reuses the approved EOD/retain-current processing rules, not the pinned v1
release files. Evaluation labels/order are preserved from the supplied current
bundle. No published snapshot is read, compared, or overwritten here.
"""
import json
from pathlib import Path

import pandas as pd

from los_cox_data.contract_legacy import build_contract_legacy
from los_cox_data.contract_merge import EOD, prepare_plan, source_censor_labels
from los_cox_data.export_competing_arrays import export_prepared_arrays
from los_cox_data.export_merged_competing import load_frozen
from los_cox_data.furcast_data import CURRENT_CUTOFFS
from los_cox_data.merged_episodes import legacy_candidates


def build_combined(raw_dir, current_dir, out):
    raw_dir, current_dir, out = map(Path, (raw_dir, current_dir, out))
    current_features, current_labels, current_frames = load_frozen(current_dir)
    intakes = json.loads((raw_dir/'wter-evkm.json').read_text())
    outcomes = json.loads((raw_dir/'9t4d-g238.json').read_text())
    candidates, features, provenance, _ = legacy_candidates(
        pd.DataFrame(intakes), pd.DataFrame(outcomes), CURRENT_CUTOFFS['train'])
    # The same candidate universe and numeric features used by the release
    # adapter are rebuilt from raw data. No obsolete identity gate is applied:
    # cross-system identity remains a recorded limitation of this policy.
    legacy, legacy_features, _, pairing = build_contract_legacy(
        intakes, outcomes, features, candidates, provenance, current_features,
        cutoff=EOD)
    legacy, observation = source_censor_labels(legacy, EOD)
    features, master, frames, plan = prepare_plan(
        current_features, current_labels, current_frames, legacy, legacy_features,
        migration_policy='retain_pending')
    plan.update(migration_policy='retain_all_current',
                policy_source='combined_release_v1 EOD/retain-current rules')
    return export_prepared_arrays(
        features, master, frames, out, frozen_dir=current_dir,
        audit_extra={
            'dataset': 'combined_competing', 'version': 'v2',
            'release_ready': False, 'published_v1_reproduction_claimed': False,
            'evaluation_source': 'current bundle generated in this run',
            'legacy_observation': observation, 'legacy_pairing': pairing,
            'plan': plan, 'cross_system_identity_limitation': True,
        })
