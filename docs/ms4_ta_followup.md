# MS4 follow-up: Austin availability and PetFinder rescuer sensitivity

These two checks concern different services and datasets. No Austin model, feature set, traffic split or held-out score was changed.

## Austin service failure alerts

The [installer and runbook](../ops/monitoring/README.md) target the Cloud Run service `furcast-austin-los` in project `ac215-508611`, region `us-central1`. Either a server error in five minutes or a sustained failure of `/health` from at least two locations can open an incident. The readiness check is useful when no users are sending requests.

The policy and uptime check were rendered and exercised against a simulated Monitoring API. **This handoff contains no live policy ID or proof an email was delivered.** After installation, save a timestamp and the two resource names returned by `--check`. Do not interrupt the production service to generate evidence.

## MS2 PetFinder: does the largest rescuer drive the reported ranking?

[Full sensitivity report and reproduction commands](evidence/ms4/petfinder/README.md)

The 976-profile group in the original [MS2 test report](reports/adoption_prediction/adoption_test_2026-10-18.md) is a split group formed from rescuer and duplicate links. It includes 13 rescuers. The largest individual rescuer contributes 441 of 2,311 test profiles (19.08%); all 441 belong to that group.

| Frozen MS2 model, same internal test | Profiles | Slow listings | Average precision ↑ | ROC-AUC ↑ | Brier ↓ |
|---|---:|---:|---:|---:|---:|
| All | 2,311 | 1,125 | 0.6000 | 0.6142 | 0.2404 |
| Excluding the largest rescuer | 1,870 | 901 | 0.6198 | 0.6462 | 0.2345 |
| Largest rescuer only | 441 | 224 | 0.4840 | 0.4438 | 0.2653 |
| Excluding the largest split group | 1,335 | 677 | 0.6605 | 0.6738 | 0.2299 |

The largest rescuer did **not** inflate the overall ranking metrics on this test. The classifier ranked listings less well for that rescuer than for the remaining profiles. Prevalence changed only from 48.68% to 48.18% after removing that rescuer. This is a descriptive check on the original test population, not a new independent test or a reason to exclude that rescuer from training.

Version matters: these subgroup scores are for the published **October 21** `logistic_C0.1` checkpoint. Its full-test metrics agree with the earlier October 18 report at the displayed precision; the two historical checkpoint files have distinct hashes. For row membership see [cohort evidence](evidence/ms4/petfinder/cohort_notes.md). The [aggregate scores and hashes](evidence/ms4/petfinder/frozen_scores.json) were produced by [running inference on the frozen checkpoint](evidence/ms4/petfinder/score_frozen_delivery.py).
