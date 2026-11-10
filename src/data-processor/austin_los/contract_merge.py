"""Muxin's merge-contract preflight; no identity crosswalk gate or cloud writes.

Prepare explicit candidate train plans and compare feature coordinates. Current
evaluation is frozen. Preflight candidates never become approved releases here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import joblib
import numpy as np
import pandas as pd

from los_cox_data.contract_legacy import build_contract_legacy
from los_cox_data.export_competing_arrays import export_prepared_arrays
from los_cox_data.export_merged_competing import (
    LABEL_COLUMNS, SPLITS, load_frozen, sha256, verify_active_labels, write_json,
)
from los_cox_data.furcast_data import (
    AAC_FEATURES, CURRENT_CUTOFFS, EVENT_CODE, MIN_TIME_DAYS, TZ, competing_split,
)

EOD = '2025-05-05T23:59:59.999999-05:00'
MIDNIGHT = '2025-05-05T00:00:00-05:00'
SPEC_COMMIT = 'f445d9e3e8ab9356ff45be1c193dc0b57a28bef3'


def derive_cutoff_variant(raw_labels, cutoff):
    """Shorten an EOD pairing snapshot without rereading or repairing raw rows."""
    result = raw_labels.copy(deep=True)
    C = pd.Timestamp(cutoff).tz_convert(TZ)
    if C > pd.Timestamp(raw_labels.legacy_observation_cutoff.iloc[0]):
        raise ValueError('Cannot extend a cached observation window')
    pt = pd.to_datetime(result.prediction_time, utc=True)
    ot = pd.to_datetime(result.observed_outcome_time, utc=True)
    timeline_bad = result.status.eq('quarantine_timeline')
    future_exit = ~timeline_bad & pt.le(C.tz_convert('UTC')) & ot.gt(C.tz_convert('UTC'))
    result.loc[future_exit, ['outcome_time','duration_days','actual_duration_days']] = [pd.NaT,np.nan,np.nan]
    result.loc[future_exit, 'event_cause'] = 'censored_at_legacy_cutoff'
    result.loc[future_exit, 'status'] = 'contract_post_cutoff_censor_assumption'
    result.loc[future_exit, 'contract_censor_assumption'] = True
    after = pt.gt(C.tz_convert('UTC'))
    result.loc[after, ['outcome_time','duration_days','actual_duration_days']] = [pd.NaT,np.nan,np.nan]
    result.loc[after, 'event_cause'] = 'unresolved'
    result.loc[after, 'status'] = 'quarantine_intake_after_legacy_cutoff'
    result.loc[after, 'contract_censor_assumption'] = False
    result['legacy_observation_cutoff'] = C.isoformat()
    result['contract_followup_days'] = (C.tz_convert('UTC')-pt).dt.total_seconds()/86400
    next_time = pd.to_datetime(result.next_intake, utc=True)
    result['censor_crosses_next_intake'] = result.contract_censor_assumption & next_time.notna() & next_time.le(C.tz_convert('UTC'))
    return result


def source_censor_labels(raw_labels, cutoff):
    """Reuse temporal/within-system splitting, then apply the legacy source C.

    Current rows are not passed here: repeating global p99/split logic would
    change frozen evaluation. Explicit contract censors are not unresolved-row
    heuristics; their status/cause were set by the contract adapter beforehand.
    """
    frame = raw_labels.copy()
    frame['animal_id'] = frame.source_animal_key
    result, split_info = competing_split(frame, CURRENT_CUTOFFS)
    if result.split.isin(['validation','test']).any():
        raise ValueError('Legacy may not enter frozen evaluation')
    C = pd.Timestamp(cutoff).tz_convert(TZ)
    active = result.split.eq('train')
    pt = pd.to_datetime(raw_labels.prediction_time, utc=True)
    ot = pd.to_datetime(raw_labels.outcome_time, utc=True)
    observed = active & raw_labels.event_cause.isin(EVENT_CODE) & ot.le(C.tz_convert('UTC'))
    end = ot.where(observed, C.tz_convert('UTC'))
    duration = (end-pt).dt.total_seconds()/86400
    if duration.loc[active].lt(0).any():
        raise ValueError('Legacy source cutoff creates a negative LOS')
    result.loc[active, 'event_type'] = np.where(observed.loc[active],raw_labels.loc[active,'event_cause'].map(EVENT_CODE),0)
    result.loc[active, 'time'] = np.maximum(duration.loc[active],MIN_TIME_DAYS)
    result['censor_cutoff'] = C.isoformat()
    result.loc[active & result.event_type.eq(0), 'event_cause_snapshot'] = 'unresolved'
    verify_active_labels(result)
    info = {'cutoff_local':C.isoformat(),'cutoff_utc':C.tz_convert('UTC').isoformat(),
            'split_function':'existing competing_split(CURRENT_CUTOFFS), legacy only',
            'source_specific_censor_override':True,'CURRENT_CUTOFFS_modified':False,
            'current_rows_resplit':False,'existing_helper_diagnostics':split_info,
            'p99_unresolved_heuristic_not_used_for_contract_censors':True,
            'active_rows':int(active.sum()),
            'active_events':{str(k):int(v) for k,v in result.loc[active,'event_type'].value_counts().items()},
            'excluded_reasons':{str(k):int(v) for k,v in result.loc[~active,'split_exclusion_reason'].value_counts().items()},
            'censor_assumption_crosses_later_intake_active_rows':int((active & result.censor_crosses_next_intake).sum())}
    return result, info


def prepare_plan(current_features, current_master, frozen_frames, legacy_labels,
                 legacy_features, *, migration_policy):
    if migration_policy not in {'retain_pending','exclude_current_train_may5'}:
        raise ValueError('Unsupported migration preflight policy')
    current = current_master.copy(deep=True)
    current['raw_animal_id'] = current.animal_id.astype(str)
    current['source_dataset'] = 'austin_current'
    current['source_animal_key'] = 'sb_' + current.raw_animal_id
    # Animal IDs in frozen C labels remain unchanged. Prefixed source keys are
    # internal grouping/provenance, never proof of cross-system independence.
    day = pd.to_datetime(current.prediction_time,utc=True).dt.tz_convert(TZ).dt.strftime('%Y-%m-%d')
    diagnostic_day = day.eq('2025-05-05')
    remove = diagnostic_day & current.split.eq('train') if migration_policy!='retain_pending' else pd.Series(False,index=current.index)
    current.loc[remove,'split'] = 'excluded'
    current.loc[remove,'split_exclusion_reason'] = 'preflight_only_may5_current_train_exclusion'
    retained_ids = set(current.loc[current.split.eq('train'),'episode_id'])
    current_train = frozen_frames['train'].loc[frozen_frames['train'].episode_id.isin(retained_ids)].copy()
    extra = legacy_labels.loc[legacy_labels.split.eq('train')].sort_values('episode_id',kind='stable')
    train = pd.concat([current_train,extra.reindex(columns=LABEL_COLUMNS)],ignore_index=True)
    train['matrix_row'] = np.arange(len(train))
    frames = {'train':train,'validation':frozen_frames['validation'].copy(deep=True),'test':frozen_frames['test'].copy(deep=True)}
    active = pd.concat([f.assign(split=k) for k,f in frames.items()],ignore_index=True)
    verify_active_labels(active)
    features = pd.concat([current_features,legacy_features],ignore_index=True)
    master = pd.concat([current,legacy_labels],ignore_index=True,sort=False)
    if features.episode_id.duplicated().any() or master.episode_id.duplicated().any():
        raise ValueError('Combined episode IDs collide')
    if set(features.episode_id)!=set(master.episode_id):
        raise ValueError('Combined feature/label sets differ')
    if frames['validation'].episode_id.str.startswith(('legacy_','austin_legacy:')).any() or frames['test'].episode_id.str.startswith(('legacy_','austin_legacy:')).any():
        raise ValueError('Legacy entered frozen evaluation')
    counts = {}
    for name,frame in [('current',current_train),('legacy',extra)]:
        counts[name] = {'rows':len(frame),'events':{str(k):int(v) for k,v in frame.event_type.value_counts().items()}}
    report = {'migration_policy':migration_policy,'migration_records_confirmed':False,
              'diagnostic_current_may5_rows':int(diagnostic_day.sum()),
              'removed_current_train_rows':int(remove.sum()),
              'train_origin_event_counts':counts,'split_counts':{k:len(v) for k,v in frames.items()},
              'raw_current_eval_label_ids_preserved':True,
              'source_prefix_scope':'source_animal_key uses legacy_/sb_; frozen current C animal_id bytes are retained',
              'cross_system_same_animal_identifiable':False,
              'cross_system_identity_limitation_accepted_by_spec':True,
              'identity_crosswalk_required':False}
    return features,master,frames,report


def compare_feature_schema(old_names,new_names):
    return {'baseline_columns':len(old_names),'combined_columns':len(new_names),
            'dimension_matches_86':len(new_names)==86,
            'exact_names_and_order_equal':old_names==new_names,
            'same_name_at_same_position':sum(a==b for a,b in zip(old_names,new_names)),
            'added_columns':sorted(set(new_names)-set(old_names)),
            'removed_columns':sorted(set(old_names)-set(new_names)),
            'first_coordinate_differences':[{'position_0based':i,'baseline':a,'combined':b}
                for i,(a,b) in enumerate(zip(old_names,new_names)) if a!=b][:20],
            'feature_names_sha256':hashlib.sha256((json.dumps(new_names,indent=2)+'\n').encode()).hexdigest()}


def verify_sources(raw_dir,frozen_dir,review_dir,config):
    result = {}
    for role,root in [('raw',Path(raw_dir)),('frozen',Path(frozen_dir)),('review',Path(review_dir))]:
        result[role] = {}
        for name,expected in config['inputs'][role].items():
            path = root/name
            if path.is_symlink() or not path.is_file():
                raise ValueError('Expected regular pinned input: '+role+'/'+name)
            observed = {'size':path.stat().st_size,'sha256':sha256(path)}
            if any(observed[k]!=expected[k] for k in observed):
                raise ValueError('Pinned input changed: '+role+'/'+name)
            result[role][name] = observed
    return result


def _read(path):
    return pd.read_csv(path,dtype={'episode_id':str,'animal_id':str,'raw_animal_id':str},float_precision='round_trip')


def run_preflight(raw_dir,frozen_dir,review_dir,out,*,config,legacy_cache=None,legacy_cache_sha256=None):
    raw_dir,frozen_dir,review_dir,out = map(Path,(raw_dir,frozen_dir,review_dir,out))
    if out.exists() or out.is_symlink():
        raise ValueError('Use a new preflight directory')
    if any(out.resolve().is_relative_to(p.resolve()) or p.resolve().is_relative_to(out.resolve()) for p in (raw_dir,frozen_dir,review_dir)):
        raise ValueError('Preflight directory overlaps source')
    before = verify_sources(raw_dir,frozen_dir,review_dir,config)
    cf,current,frozen = load_frozen(frozen_dir)
    spec_root = Path(__file__).resolve().parents[2]/'model-training/austin_los'
    split_id_md5 = {}
    for split,short in [('validation','val'),('test','test')]:
        path = spec_root/'splits'/f'{short}_ids_v1.csv'
        ids = pd.read_csv(path,dtype=str).episode_id.tolist()
        if ids!=frozen[split].episode_id.tolist():
            raise ValueError('Frozen IDs differ from Muxin versioned list/order')
        split_id_md5[short] = hashlib.md5(path.read_bytes()).hexdigest()
    if legacy_cache:
        if not legacy_cache_sha256 or sha256(legacy_cache)!=legacy_cache_sha256:
            raise ValueError('Local dataframe cache SHA is required and must match')
        cached = joblib.load(legacy_cache)
        if cached['meta']['builder_sha256']!=sha256(Path(__file__).parent/'contract_legacy.py') or cached['meta']['cutoff']!=EOD:
            raise ValueError('Local dataframe cache builder/window changed')
        for role,name in [('raw_intakes','wter-evkm.json'),('raw_outcomes','9t4d-g238.json')]:
            if cached['meta']['inputs'][role]!=before['raw'][name]:raise ValueError('Cached raw input changed')
        for role,name in [('features','intake_features.csv'),('labels','legacy_candidates.csv'),('provenance','legacy_episode_provenance.csv')]:
            if cached['meta']['inputs'][role]!=before['review'][name]:raise ValueError('Cached review input changed')
        if cached['meta']['inputs']['current_features']!=before['frozen']['intake_features.csv']:
            raise ValueError('Cached current features changed')
        raw_legacy,lf,trace,legacy_report = cached['tables']
    else:
        raw_legacy,lf,trace,legacy_report = build_contract_legacy(
            json.loads((raw_dir/'wter-evkm.json').read_bytes()),json.loads((raw_dir/'9t4d-g238.json').read_bytes()),
            _read(review_dir/'intake_features.csv'),_read(review_dir/'legacy_candidates.csv'),
            _read(review_dir/'legacy_episode_provenance.csv'),cf,cutoff=EOD)
    out.mkdir(parents=True)
    trace.to_csv(out/'legacy_pairing_trace_local_only.csv',index=False)
    write_json(out/'legacy_pairing_summary.json',legacy_report)
    baseline_names = json.loads((frozen_dir/'feature_names.json').read_text())
    cases = [('retain_eod',EOD,'retain_pending'),('exclude_may5_train_eod',EOD,'exclude_current_train_may5'),
             ('retain_midnight',MIDNIGHT,'retain_pending')]
    summaries = {}
    for name,cutoff,migration_policy in cases:
        start = time.monotonic()
        raw_variant = raw_legacy if cutoff==EOD else derive_cutoff_variant(raw_legacy,cutoff)
        legacy,source_audit = source_censor_labels(raw_variant,cutoff)
        features,master,frames,plan = prepare_plan(cf,current,frozen,legacy,lf,migration_policy=migration_policy)
        audit = {'dataset':'combined_competing','version':'v1','preflight_only':True,'release_ready':False,
            'decision_confirmation':{'confirmed':False,'reference':''},'spec_commit':SPEC_COMMIT,
            'legacy_observation':source_audit,'plan':plan,'split_ids_md5':split_id_md5,
            'identity_crosswalk_required':False,'cross_system_identity_limitation':True,
            'unmatched_outcome_censoring_is_contract_assumption':True,
            'cutoff_clock_not_finally_confirmed':True,'model_training_executed':False}
        result = export_prepared_arrays(features,master,frames,out/name,frozen_dir=frozen_dir,audit_extra=audit)
        new_names = json.loads((out/name/'feature_names.json').read_text())
        comparison = compare_feature_schema(baseline_names,new_names)
        result['feature_schema_comparison'] = comparison
        write_json(out/name/'audit.json',result)
        active_legacy = legacy.loc[legacy.split.eq('train'),'episode_id']
        active_features = lf.set_index('episode_id').loc[active_legacy]
        summaries[name] = {'plan':plan,'source_censor':source_audit,'matrix_shapes':result['matrix_shapes'],
            'feature_schema':comparison,'frozen_eval':result['frozen_eval'],'release_ready':False,
            'active_legacy_fallback_counts':{c:int(active_features[c].isin(['Unknown','Other']).sum())
                for c in AAC_FEATURES if c not in ('age_days_approx','intake_month')},
            'wall_seconds':round(time.monotonic()-start,3)}
    if before!=verify_sources(raw_dir,frozen_dir,review_dir,config):
        raise ValueError('Source data changed during preflight')
    summary = {'status':'preflight_complete_confirmation_pending','spec_commit':SPEC_COMMIT,
        'scenarios':summaries,'input_fingerprints_unchanged':True,'inputs':before,
        'identity_mapping_is_not_a_prerequisite':True,'published_to_GCS':False,'DVC_pointer_created':False,
        'raw_cleaning_rerun':False,'new_pairing_and_source_censor_rules_applied':True,
        'decisions_required':['migration_record_policy_and_May5_cutoff_clock',
                              'feature_dimension_names_order_change'],
        'current_eval_members_labels_order_preserved':True,'model_training_or_deployment':False}
    write_json(out/'preflight_summary.json',summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('raw-dir','frozen-dir','review-dir','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--config',type=Path,default=Path(__file__).parent/'configs/contract_merge_v1.json')
    parser.add_argument('--legacy-cache',type=Path)
    parser.add_argument('--legacy-cache-sha256')
    args = parser.parse_args()
    result = run_preflight(args.raw_dir,args.frozen_dir,args.review_dir,args.out,
        config=json.loads(args.config.read_text()),legacy_cache=args.legacy_cache,
        legacy_cache_sha256=args.legacy_cache_sha256)
    print(json.dumps({'status':result['status'],'scenarios':{k:{'splits':v['plan']['split_counts'],
        'features':v['feature_schema']['combined_columns']} for k,v in result['scenarios'].items()},'published':False},indent=2))


if __name__=='__main__':
    main()
