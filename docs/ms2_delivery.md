# MS2 data delivery

The raw Pawpularity archive, prepared photo delivery, duplicate-reference
fingerprints, frozen baseline, prepared Adoption matrices and reproduced Adoption
model all exist locally and have DVC pointers. They are not Git payloads.

For Adoption, the current integration has verified a fresh-worktree GCS pull of all 29 prepared/baseline files from `gs://ac215-furcast/petfinder-adoption` and compared them with the source checkout by SHA-256. See [Adoption verification](adoption_prediction_history_en.md). This does not establish delivery of the other modules.

The following describes the earlier execution environment; a complete multi-module push and fresh-cache pull was unverified there:
there is no Application Default Credentials session, and the browser cannot open
the GCS console. Bucket permission granted to `songhao0320@gmail.com` is necessary
but does not supply credentials to the executor. No access keys are requested or
stored in this repository.

On the machine holding these actual payloads, authenticate your authorized account,
then run:

```bash
gcloud auth application-default login
python scripts/publish_data.py
```

The script pushes the six module-owned pointers, pulls into an independent empty
cache, and compares every restored file by SHA-256. It writes
`outputs/gcs_roundtrip.json`; only a `passed` result proves completion. It does not
alter IAM or upload Austin/Breed artifacts owned by other team members.

After a successful push, another member can restore the whole delivered set:

```bash
dvc pull raw/pawpularity.zip.dvc \
  results/pawpularity/delivery.dvc results/pawpularity/reference.dvc \
  results/pawpularity/experiments/baseline_v1.dvc \
  results/petfinder_adoption/preprocessing.dvc results/petfinder_adoption/experiments/baseline_v1.dvc
```

The raw archive remains available in the authorized team Drive folder. Preserve
the source data's competition terms; do not publish unrestricted dataset mirrors.
The reconstruction manifest and local validation evidence are in `docs/evidence/ms2/`.

## Final runtime evidence

After `bash scripts/run_ms2.sh` succeeds on a Docker host, open localhost:8080,
upload a pet photo and capture the visible result plus `docker compose ps -a`.
Keep the run's generated log/status with the submission. CI image builds alone
do not establish this real-data end-to-end run.

## Reproduced Adoption delivery archive

A local `FurCast_Adoption_Delivery_2026-10-21.zip` contains the prepared matrices,
new fitted model, reports and corresponding DVC pointers. Its upload to the shared
Drive folder was blocked by automatic approval review because this specific
payload/destination needs explicit authorization. It is not uploaded or shared.
The archive-sharing attempt is historical. Current Adoption data and baseline restoration from GCS are verified in the integration record linked above.
