import json,unittest
from pathlib import Path
import numpy as np
import pandas as pd
from furcast_data import (build_austin,connected_groups,feature_guard,temporal_split,local_times,age_days,prepare_petfinder,PF_REQUIRED,
                          CURRENT_CUTOFFS,AAC_FEATURES,competing_split,verify_competing,step1_exclusions)

def intake(animal,time):
    return dict(animal_id=animal,datetime=time,animal_type='Dog',intake_type='Stray',intake_condition='Normal',
                sex_upon_intake='Intact Male',breed='Mix',color='Black',age_upon_intake='2 years')
def outcome(animal,time,kind='Adoption'):
    return dict(animal_id=animal,datetime=time,outcome_type=kind)
def build(ii,oo):
    return build_austin(pd.DataFrame(ii),pd.DataFrame(oo),'legacy','2025-05-05T00:00:00-05:00')

class Guards(unittest.TestCase):
    def test_repeat_admissions_do_not_cartesian_join(self):
        d,_,_=build([intake('A','2024-01-01'),intake('A','2024-03-01')],
                    [outcome('A','2024-01-03'),outcome('A','2024-03-04')])
        self.assertEqual(d.duration_days.tolist(),[2,3])
    def test_transfer_not_adoption(self):
        d,_,_=build([intake('A','2024-01-01')],[outcome('A','2024-02-03','Transfer')])
        self.assertEqual(d.event_cause.iloc[0],'other_exit');self.assertEqual(d.long_stay_30d.iloc[0],1)
    def test_multiple_outcomes_quarantined(self):
        d,_,_=build([intake('A','2024-01-01')],[outcome('A','2024-01-03'),outcome('A','2024-01-04')])
        self.assertTrue(d.long_stay_30d.isna().all())
    def test_unmatched_not_assumed_censored(self):
        d,_,_=build([intake('A','2024-01-01')],[outcome('B','2024-01-04')])
        self.assertEqual(d.status.iloc[0],'unmatched_unverified');self.assertTrue(d.long_stay_30d.isna().all())
    def test_future_outcome_not_used(self):
        d,_,_=build([intake('A','2025-05-01')],[outcome('A','2025-06-01')])
        self.assertFalse(d.event_observed.any())
    def test_ambiguous_clock_quarantines_timeline(self):
        d,_,_=build([intake('A','2024-01-01')],[outcome('A','2024-01-03T00:00:00-05:00')])
        self.assertEqual(d.status.iloc[0],'quarantine_timeline')
    def test_exact_duplicate_event_dedup(self):
        o=outcome('A','2024-01-03')
        d,_,_=build([intake('A','2024-01-01')],[o,o])
        self.assertTrue(d.event_observed.all())
    def test_transitive_rescuer_duplicate_groups(self):
        d=pd.DataFrame({'id':['a','b','c','d'],'rescuer':['r1','r1','r2','r3']})
        e=pd.DataFrame({'id_a':['b'],'id_b':['c']})
        g=connected_groups(d,'id','rescuer',e)
        self.assertEqual(g.nunique(),2);self.assertEqual(g.iloc[0],g.iloc[2])
    def test_leaky_feature_rejected(self):
        for col in ['outcome_time','days_in_shelter','age_upon_outcome','outcome_type','animal_id']:
            with self.assertRaises(ValueError):feature_guard([col],'austin')
    def test_age_and_dst(self):
        self.assertEqual(age_days(pd.Series(['2 weeks'])).iloc[0],14)
        self.assertTrue(local_times(pd.Series(['2024-11-03T01:30:00']))[1].iloc[0])
    def test_temporal_labels_and_repeated_animals(self):
        ii=[intake('A','2022-01-01'),intake('B','2023-01-01'),intake('C','2024-01-01'),
            intake('D','2022-01-01'),intake('D','2023-01-01'),intake('E','2022-12-30')]
        oo=[outcome('A','2022-01-03'),outcome('B','2023-01-03'),outcome('C','2024-01-03'),
            outcome('D','2022-01-03'),outcome('D','2023-01-03'),outcome('E','2023-01-04')]
        d,_,_=build(ii,oo);s=temporal_split(d,'2023-01-01T00:00:00-06:00','2024-01-01T00:00:00-06:00')
        self.assertTrue(s.loc[s.animal_id.isin(['D','E']),'split'].eq('excluded').all())
        self.assertEqual(s.loc[s.animal_id.eq('A'),'split'].iloc[0],'train')
    def test_current_negative_and_exact_join(self):
        ii=pd.DataFrame([dict(id='i1',animal_id='A',source_date='2025-06-01T10:00:00',type='Puppy',source_name='Stray',
            intake_health_condition='Normal',sex='Male',primary_breed='Mix',primary_color='Black',date_of_birth='2025-01-01')])
        oo=pd.DataFrame([dict(id='o1',animal_id='A',intake_date='2025-06-01T10:00:00',outcome_date='2025-06-01T09:00:00',outcome_status='Adopted',days_in_shelter=0)])
        d,_,_=build_austin(ii,oo,'current','2026-10-11T19:00:00-05:00')
        self.assertEqual(d.status.iloc[0],'quarantine_time_order')
        self.assertNotIn('long_stay_30d',d.columns)

def row(animal,start,end=None,cause='adoption',status='paired',eligible=True):
    exited=end is not None
    dur=(pd.Timestamp(end)-pd.Timestamp(start)).total_seconds()/86400 if exited else np.nan
    return dict(episode_id=f'e:{animal}:{start}',animal_id=animal,prediction_time=start,outcome_time=end if exited else np.nan,
                duration_days=dur,event_cause=cause if exited else 'unresolved',status=status if exited else 'unmatched_unverified',
                cohort_eligible=eligible,long_stay_30d=np.nan,label_available_at=np.nan)

# p99 of adoption LOS is ~100 days here, so the missing-record threshold is about 2026-07-03.
def synthetic():
    base=[row(f'a{k}','2025-06-01T10:00:00-05:00','2025-06-%02dT10:00:00-05:00'%(2+k%25)) for k in range(100)]
    base[0]=row('a0','2025-06-01T10:00:00-05:00','2025-09-09T10:00:00-05:00')
    return pd.DataFrame(base+[
        row('T1','2025-12-20T10:00:00-06:00','2026-01-10T10:00:00-06:00'),         # exit after train C -> censored
        row('T2','2025-12-20T10:00:00-06:00','2025-12-20T11:00:00-06:00','other_exit'),  # floored to 0.5
        row('V1','2026-03-01T10:00:00-06:00'),                                       # unresolved, old -> missing record
        row('V2','2026-09-20T10:00:00-05:00'),                                       # unresolved, recent -> censored
        row('V3','2026-06-20T10:00:00-05:00','2026-07-05T10:00:00-05:00'),         # exit after validation C -> censored
        row('X1','2025-12-30T10:00:00-06:00','2026-02-01T10:00:00-06:00'),         # animal crosses boundary
        row('X1','2026-02-01T12:00:00-06:00','2026-02-03T12:00:00-06:00'),
        row('Q1','2026-02-01T10:00:00-06:00',status='quarantine_time_order'),
        row('S1','2026-08-01T10:00:00-05:00','2026-08-05T10:00:00-05:00','other_exit'),
        row('S2','2026-10-01T10:00:00-05:00')])

class CompetingRisks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=synthetic();d.loc[d.animal_id.eq('Q1'),'status']='quarantine_time_order'
        cls.d,cls.info=competing_split(d);cls.by=cls.d.set_index('animal_id')
    def test_encoding_and_censoring(self):
        b=self.by
        self.assertEqual((b.loc['T1','event_type'],round(b.loc['T1','time'],3)),(0,11.583))  # C - intake
        self.assertEqual((b.loc['T2','event_type'],b.loc['T2','time']),(2,0.5))
        self.assertEqual(b.loc['V2','event_type'],0);self.assertAlmostEqual(b.loc['V2','time'],21.375,places=2)
        self.assertEqual(b.loc['V3','event_type'],0);self.assertEqual(b.loc['V3','split'],'validation')
        self.assertEqual(b.loc['S1','event_type'],2);self.assertEqual(b.loc['S2','event_type'],0)
    def test_label_not_available_rows_are_kept(self):
        self.assertEqual(self.by.loc['T1','split'],'train')
    def test_exclusions(self):
        d=self.d.drop_duplicates('animal_id').set_index('animal_id')
        self.assertEqual(d.loc['V1','split_exclusion_reason'],'unresolved_outcome_record_missing')
        self.assertEqual(d.loc['Q1','split_exclusion_reason'],'unresolved_status_quarantine')
        self.assertEqual(d.loc['X1','split_exclusion_reason'],'animal_crosses_time_boundary')
        self.assertEqual(self.info['excluded_missing_record_all'],1)
    def test_snapshot_columns_renamed(self):
        self.assertIn('event_cause_snapshot',self.d);self.assertNotIn('event_cause',self.d)
        self.assertIn('duration_days_snapshot',self.d);self.assertNotIn('duration_days',self.d)
    def test_contract_passes_and_detects_violations(self):
        verify_competing(self.d)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('S1'),'split']='train'
        bad=pd.concat([bad,bad.loc[bad.animal_id.eq('S1')].assign(episode_id='dup',split='test')])
        with self.assertRaises(ValueError):verify_competing(bad)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('T1'),'time']=0.0
        with self.assertRaises(ValueError):verify_competing(bad)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('T1'),'event_type']=1
        with self.assertRaises(ValueError):verify_competing(bad)

OUT=Path(__file__).resolve().parent/'results/austin_current_competing'

@unittest.skipUnless((OUT/'audit.json').exists(),'run export_competing_arrays.py first')
class CompetingOutputs(unittest.TestCase):
    def test_real_outputs(self):
        d=pd.read_csv(OUT/'labels_and_splits.csv');verify_competing(d)
        audit=json.loads((OUT/'audit.json').read_text())
        for s in ['train','validation','test']:
            a=audit['splits'][s];self.assertEqual(a['n'],a['event_0_censored']+a['event_1_adoption']+a['event_2_other_exit'])
        self.assertGreater(audit['splits']['test']['censoring_rate'],audit['splits']['train']['censoring_rate'])
        self.assertIn('excluded_missing_record_all',audit['step1_exclusions'])
    def test_matrix_has_no_outcome_columns(self):
        names=json.loads((OUT/'feature_names.json').read_text())
        prefixes=tuple(f'cat__{c}_' for c in AAC_FEATURES)+('age__age_days_approx','age__missingindicator_age_days_approx',
                                                             'month__intake_month_sin','month__intake_month_cos')
        self.assertTrue(all(n.startswith(prefixes) for n in names),[n for n in names if not n.startswith(prefixes)])
        for s in ['train','validation','test']:
            y=pd.read_csv(OUT/f'labels_{s}.csv')
            from scipy import sparse
            self.assertEqual(sparse.load_npz(OUT/f'X_{s}.npz').shape[0],len(y))

def row(animal,start,end=None,cause='adoption',status='paired',eligible=True):
    exited=end is not None
    dur=(pd.Timestamp(end)-pd.Timestamp(start)).total_seconds()/86400 if exited else np.nan
    return dict(episode_id=f'e:{animal}:{start}',animal_id=animal,prediction_time=start,outcome_time=end if exited else np.nan,
                duration_days=dur,event_cause=cause if exited else 'unresolved',status=status if exited else 'unmatched_unverified',
                cohort_eligible=eligible,long_stay_30d=np.nan,label_available_at=np.nan)

# p99 of adoption LOS is ~100 days here, so the missing-record threshold is about 2026-07-03.
def synthetic():
    base=[row(f'a{k}','2025-06-01T10:00:00-05:00','2025-06-%02dT10:00:00-05:00'%(2+k%25)) for k in range(100)]
    base[0]=row('a0','2025-06-01T10:00:00-05:00','2025-09-09T10:00:00-05:00')
    return pd.DataFrame(base+[
        row('T1','2025-12-20T10:00:00-06:00','2026-01-10T10:00:00-06:00'),         # exit after train C -> censored
        row('T2','2025-12-20T10:00:00-06:00','2025-12-20T11:00:00-06:00','other_exit'),  # floored to 0.5
        row('V1','2026-03-01T10:00:00-06:00'),                                       # unresolved, old -> missing record
        row('V2','2026-09-20T10:00:00-05:00'),                                       # unresolved, recent -> censored
        row('V3','2026-06-20T10:00:00-05:00','2026-07-05T10:00:00-05:00'),         # exit after validation C -> censored
        row('X1','2025-12-30T10:00:00-06:00','2026-02-01T10:00:00-06:00'),         # animal crosses boundary
        row('X1','2026-02-01T12:00:00-06:00','2026-02-03T12:00:00-06:00'),
        row('Q1','2026-02-01T10:00:00-06:00',status='quarantine_time_order'),
        row('S1','2026-08-01T10:00:00-05:00','2026-08-05T10:00:00-05:00','other_exit'),
        row('S2','2026-10-01T10:00:00-05:00')])

class CompetingRisks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=synthetic();d.loc[d.animal_id.eq('Q1'),'status']='quarantine_time_order'
        cls.d,cls.info=competing_split(d);cls.by=cls.d.set_index('animal_id')
    def test_encoding_and_censoring(self):
        b=self.by
        self.assertEqual((b.loc['T1','event_type'],round(b.loc['T1','time'],3)),(0,11.583))  # C - intake
        self.assertEqual((b.loc['T2','event_type'],b.loc['T2','time']),(2,0.5))
        self.assertEqual(b.loc['V2','event_type'],0);self.assertAlmostEqual(b.loc['V2','time'],21.375,places=2)
        self.assertEqual(b.loc['V3','event_type'],0);self.assertEqual(b.loc['V3','split'],'validation')
        self.assertEqual(b.loc['S1','event_type'],2);self.assertEqual(b.loc['S2','event_type'],0)
    def test_label_not_available_rows_are_kept(self):
        self.assertEqual(self.by.loc['T1','split'],'train')
    def test_exclusions(self):
        d=self.d.drop_duplicates('animal_id').set_index('animal_id')
        self.assertEqual(d.loc['V1','split_exclusion_reason'],'unresolved_outcome_record_missing')
        self.assertEqual(d.loc['Q1','split_exclusion_reason'],'unresolved_status_quarantine')
        self.assertEqual(d.loc['X1','split_exclusion_reason'],'animal_crosses_time_boundary')
        self.assertEqual(self.info['excluded_missing_record_all'],1)
    def test_snapshot_columns_renamed(self):
        self.assertIn('event_cause_snapshot',self.d);self.assertNotIn('event_cause',self.d)
        self.assertIn('duration_days_snapshot',self.d);self.assertNotIn('duration_days',self.d)
    def test_contract_passes_and_detects_violations(self):
        verify_competing(self.d)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('S1'),'split']='train'
        bad=pd.concat([bad,bad.loc[bad.animal_id.eq('S1')].assign(episode_id='dup',split='test')])
        with self.assertRaises(ValueError):verify_competing(bad)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('T1'),'time']=0.0
        with self.assertRaises(ValueError):verify_competing(bad)
        bad=self.d.copy();bad.loc[bad.animal_id.eq('T1'),'event_type']=1
        with self.assertRaises(ValueError):verify_competing(bad)

OUT=Path(__file__).resolve().parent/'results/austin_current_competing'

@unittest.skipUnless((OUT/'audit.json').exists(),'run export_competing_arrays.py first')
class CompetingOutputs(unittest.TestCase):
    def test_real_outputs(self):
        d=pd.read_csv(OUT/'labels_and_splits.csv');verify_competing(d)
        audit=json.loads((OUT/'audit.json').read_text())
        for s in ['train','validation','test']:
            a=audit['splits'][s];self.assertEqual(a['n'],a['event_0_censored']+a['event_1_adoption']+a['event_2_other_exit'])
        self.assertGreater(audit['splits']['test']['censoring_rate'],audit['splits']['train']['censoring_rate'])
        self.assertIn('excluded_missing_record_all',audit['step1_exclusions'])
    def test_matrix_has_no_outcome_columns(self):
        names=json.loads((OUT/'feature_names.json').read_text())
        prefixes=tuple(f'cat__{c}_' for c in AAC_FEATURES)+('age__age_days_approx','age__missingindicator_age_days_approx',
                                                             'month__intake_month_sin','month__intake_month_cos')
        self.assertTrue(all(n.startswith(prefixes) for n in names),[n for n in names if not n.startswith(prefixes)])
        for s in ['train','validation','test']:
            y=pd.read_csv(OUT/f'labels_{s}.csv')
            from scipy import sparse
            self.assertEqual(sparse.load_npz(OUT/f'X_{s}.npz').shape[0],len(y))

if __name__=='__main__':unittest.main(verbosity=2)
