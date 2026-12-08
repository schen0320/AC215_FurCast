# Austin MS5 evidence

Current task layout and verification: [task-workflow-verification.json](task-workflow-verification.json).
The earlier [summary.json](summary.json) records the previous rolling-window prototype; it is historical,
not the current frozen-month protocol. Full instructions: [workflow README](../../../../src/ml-workflow/austin_los/README.md).

| Requirement / task | Actual evidence | Status |
|---|---|---|
| Task ownership | Collector/processor/training/deploy own their functions and CLI modules | Implemented |
| Intake/outcome quality + whole-animal quarantine | Real four-table snapshot audit; 153 animals quarantined | Verified |
| Frozen independent evaluation | Calendar-month IDs/hash, fixed cutoff, consumed-before-scoring and overlap tests | Locally verified |
| Data/code/manual triggers | Actions configuration, fingerprints and unchanged-input replay | Local/config verified; GitHub not triggered |
| From-scratch Cox + LGBM | Actual fictional-fixture fits, serving day 0/30/60 | Verified simulation |
| Matched gate + uncertainty | Actual paired bootstrap rejection; injected passing/failing gate integration tests | Verified; no real promotion claim |
| Failure recovery | Training/upload failure preserve prior completed/approved; real batch remains consumed | Tests passed |
| Artifact versions | New run directories, exact inputs/source/dependencies, SHA256 commit manifest | Verified |
| GCS durable archive | Two actual uploads and fresh-directory restores; all hashes and restored predictions match | Verified real GCS |
| Docker task runtime | linux/amd64 build; five task CLIs run with `--network none` | Verified local container |
| Existing pipeline updated | Five-stage KFP compiled; legacy v2 requires explicit flag | Compiled; Vertex not submitted |
| Existing production baseline | Fresh read-only Cloud Run config + generation-pinned GCS files | Located; not marked fully verified |
| Real new-model promotion | No mature independent batch as of 2026-12-08 | Intentionally blocked |
| GKE rollout / runtime attestation / rollback | Deployment plan only | Deferred, not implemented |

Local complete artifacts (ignored by Git):

- `outputs/austin-ms5-final/`: local workflow runs, candidate models, reports, frozen batch state.
- `outputs/austin-ms5-restored/`: fresh GCS restores used for hash and prediction checks.
- `outputs/austin-ms5-container/stages/archive/`: independent task CLI chain in the offline container.
- `outputs/austin-ms5-baseline-audit-verified/`: read-only baseline evidence; no historical test labels downloaded.

Actual cloud archives:

- `gs://ac215-furcast/austin/ms5/simulated/runs/20261208T141550Z-d792c1b1/`: 198 payload files,
  2,949,077 bytes plus commit manifest; both fictional-data models, processing data and source.
- `gs://ac215-furcast/austin/ms5/real/runs/20261208T141600Z-eda9e0b9/`: 173 payload files,
  128,628,646 bytes plus commit manifest; real raw tables, source and blocked-run audit, no trained candidate.

The commit manifest itself is an additional verified remote object. No source rows, individual predictions,
model binaries or credentials are included in this Git evidence directory. No Git commit/push, production
alias update, Cloud Run update, bucket creation, IAM change, image push or GKE deployment was performed.

Oral Check sequence: inspect task directories → run simulation → repeat and observe skip → inspect
revision-triggered gate rejection/uncertainty → show fixed batch and failure tests → show real blocked report
→ show GCS publication receipt and restored model smoke → compile/show five-stage DAG. Clearly label
fixtures as simulated. Do not present the rejected fixture or current real block as a production deployment.


## Real historical replay (2026-12-08, later verification)

[Detailed aggregate evidence](historical-replay-verification.json) records a real-data
end-to-end run, using the historical deployment's DVC M1 and LightGBM dgc7360k artifacts
as comparison references. All downloaded artifacts match historical release hashes;
historical commit DVC pointers and published membership hashes were also checked.
This is not in-memory runtime attestation and does not establish complete provenance.

The new models were fitted from scratch. Both versions were evaluated on the same
1,025 August admissions, observed until November 30. Current training has 9,742 rows;
validation has 3,562. LightGBM additionally retains 55,667 legacy training rows.
Known old train/validation membership has zero overlap with the evaluation animals.
Historical test animals are allowed only in replay evaluation, never added to fitting.

The candidate is rejected: intake median calibration and LightGBM intake calibration
regress, as does day30 Brier. Even a passing replay cannot authorize production.
The repeated unchanged command skips training. The default real-promotion command
still blocks before training. Full Austin regression: 564 passed, 7 skipped, 37 subtests;
429 warnings (mostly existing deprecations and synthetic-model warnings).

No GitHub push, remote workflow dispatch, image push, Vertex submission or GKE deploy
was performed. Previous task-workflow-verification.json describes the earlier code;
this new report is the evidence for historical replay. Both reports retain their scope.

GCS publication completed with per-object generation-pinned readback and checksum verification:
`gs://ac215-furcast/austin/ms5/real-historical-replay/runs/20261208T215703Z-53304dba/`.
223 payload files, 391,107,076 bytes, plus the archive manifest. The local
`publication.json` contains the receipt; no deployment occurred.

## GitHub Actions execution

[Austin workflow run 48174391897](https://github.com/schen0320/AC215_FurCast/actions/runs/48174391897)
completed successfully after push of `610625d` to `adoption_prediction`.
[Execution evidence](github-actions-verification.json) records actual GitHub-hosted
preprocessing, model training, evaluation and artifact upload using simulated inputs.
The downloaded run report confirms `simulated_completed` and deployment ineligible.
This supersedes earlier statements that no remote workflow had yet run; real-data
GitHub execution and actual deployment remain separate, unverified capabilities.
