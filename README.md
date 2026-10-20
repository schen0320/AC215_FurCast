# AC215-furcast
Harvard AC215 Group 17 project: pet breed identification, adoption risk prediction, and shelter data preprocessing


## Team branch baseline containers

GCP Debian/x86_64 training and saved-model reuse both passed. See [云端运行说明](docs/GCP_CONTAINER_RUNBOOK_ZH.md) and [GCP execution evidence](reports/gcp_container_validation.md).

已完成的容器化工作、验证证据与剩余事项见 [容器化工作说明（中文）](docs/CONTAINERIZATION_WORK_SUMMARY_ZH.md)。

The default runner now uses the actual `breed-identification`, `adoption_prediction`, `aurfu-LOS-predict`, and `model/pawpularity-photo-baseline` implementations, pinned in `team_sources.json`. It runs the released EfficientNet-B3 checkpoint, slow-adoption classification, and Austin competing-risk/Ridge baselines. Pawpularity is also integrated through its pinned photo-model and preprocessing branches; see [Pawpularity containers](docs/PAWPULARITY_CONTAINERS.md).

```bash
bash scripts/run_containers.sh
```

On this machine inputs are already available. The first successful team run trains adoption/Austin; subsequent matching runs reuse their saved models. `TEAM_MODE=train` forces training; `TEAM_MODE=reuse` requires a matching successful saved run. Existing `MODEL_MODE` applies only to the historical reference workflow.

See [团队模型容器说明](docs/TEAM_CONTAINERS.md) and [actual branch integration evidence](reports/team_container_validation.md). The older reference-model metrics below are not the team's model results.

## 数据工作区 / Data workstream

Sam's data acquisition, preprocessing and leakage checks, prepared for team handoff on **2026-10-15**.
This repository contains code, field contracts and aggregate audit reports. The separately delivered data packages contain the actual datasets, frozen splits and prepared images. Cloning this repository does **not** download them.

| Source | Task | Verified prior work | In this repository |
|---|---|---|---|
| Oxford-IIIT Pet | Breed classification | 7,349 annotated image IDs, 37 classes; image audit and split manifests | Code and aggregate audit |
| Stanford Dogs | Dog breed classification | 20,580 original images; 20,415 prepared images, 120 classes | Code and aggregate audit |
| PetFinder Adoption Prediction | AdoptionSpeed ordinal classification | 14,993 labeled profiles; conservative cohort 11,553; 72,776 images audited | Code and aggregate audit |
| Austin Animal Center | Observed all-exit length of stay (LOS) | Separate legacy/current snapshots, episode pairing, temporal/animal splits and sparse features | Code and aggregate audits |
| PetFinder Pawpularity | Photo/profile engagement regression | Official schema checked; pipeline tested with synthetic fixtures | **No real CSV/images acquired or processed** |

These are earlier snapshot results from the October 15 data handoff. That handoff did not train predictive models. The container workstream below adds CPU reference baselines and execution evidence; frontend integration remains separate.

## Start here

Python 3.11+:

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -v
python run_data_pipeline.py --help
```

The tests use synthetic fixtures; they do not download data or establish model accuracy.

- [中文交接与分工](docs/HANDOFF_ZH.md)
- [Data access and dataset limits](docs/DATA_SOURCES.md)
- [Run commands and required local files](docs/RUNBOOK.md)
- [Targets, splitting and leakage policy](docs/TARGETS_AND_SPLITS.md)
- [Machine-readable field mapping](field_mapping.json)
- [Current acquisition status](data_status.json)
- [Prior aggregate audit reports](reports/prior_run/README.md)

## Run with the existing starter package

Extract the authorized `FurCast_Data_Starter_2026-10-12.zip` outside this repository. The filename retains its original date; the previously delivered package was updated on October 15. Supply its `raw/` and `results/` directories explicitly:

```bash
python run_data_pipeline.py --data-root /path/to/FurCast_Data_Starter/raw --reference-results /path/to/FurCast_Data_Starter/results --out results_rebuild
```

This rebuilds available Austin/annotation stages; full image stages require additional inputs described in the runbook. Each output directory must be new. Missing optional inputs are recorded in `run_status.json`; missing dependencies of an explicitly requested stage stop execution. The wrapper's fixed Austin dates reproduce the earlier snapshot experiment; use explicit dates with `furcast_data.py austin` for a newly designed experiment.

## Keep targets separate

**AdoptionSpeed ≠ Austin LOS ≠ Pawpularity.** PetFinder measures time categories from listing, Austin measures time from intake to an observed exit (including non-adoption exits), and Pawpularity measures engagement. Never concatenate these as one supervised target or manufacture exact LOS from class midpoints.

Raw data, individual-level outputs, images, fitted transformers, archives and credentials are excluded from Git. Obtain sources through their official access process or the authorized team handoff. Review each dataset's terms; repository code does not grant rights to its data. No project-wide software license has been selected yet.

## Historical reference baseline containers (Pawpularity excluded)

See [容器完整运行说明](docs/CONTAINERS.md) for prepared-data and raw-data modes, five CPU reference baseline services, model reuse and inference. These newly added reference models are separate from teammates' trained models. Start Docker Desktop, provide authorized inputs, then run:

```bash
export DATA_ROOT=/absolute/path/to/furcast-inputs
export DATA_MODE=prepared
bash scripts/run_reference_containers.sh
```

The shared Dockerfile uses the root `pyproject.toml` and committed `uv.lock`. Real-data runs remain dependent on the external data package; synthetic tests do not certify model accuracy.

The local real-data training and saved-model reuse runs have both completed for all five tasks. See [validation and results](reports/container_validation.md). On this machine, the authorized inputs and saved reference models are ready under `artifacts/team-inputs/` (excluded from Git); use `MODEL_MODE=reuse` to evaluate them without retraining.

Pawpularity has now passed real raw-data reconstruction, training, saved-model verification and single-photo inference in Docker. See [Pawpularity validation](reports/pawpularity_container_validation.md). Run it alone with `bash scripts/run_pawpularity.sh`; the default team runner includes it.
