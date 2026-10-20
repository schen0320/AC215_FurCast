# AC215-furcast
Harvard AC215 Group 17 project: pet breed identification, adoption risk prediction, and shelter data preprocessing



## Integrated modules — 2026-10-20

| Module | Code and environment | Entry / evidence |
|---|---|---|
| Shared data and Pawpularity DVC | repository root; pinned `requirements-*.lock.txt` for DVC rebuilding | [DVC guide](docs/DVC.md) |
| Breed identification | `breed_identification/`; container CPU environment in `containers/team/breed-env/` | [Breed README](breed_identification/README.md) |
| Slow-adoption prediction | `src/model-training/` with its own `pyproject.toml` / `uv.lock` | [Adoption guide](src/model-training/adoption_training/ADOPTION_TRAINING_LOCAL_ZH.md) |
| Austin survival / LOS | `austin_survival/` with its own `pyproject.toml` / `uv.lock` | [Austin handoff](austin_survival/docs/容器化交接.md) |
| Photo assessment | `photo_assessment/` with its own `pyproject.toml` / `uv.lock` | [Photo baseline, validation RMSE 19.1481](photo_assessment/results/2026-10-19/REPORT.md) |
| Team containers | root Compose files and `containers/` | [Container guide](docs/TEAM_CONTAINERS.md) |

Austin lives under `austin_survival/` so its branch-specific cleanup does not delete
shared data tools, and its sklearn 1.9.1 environment stays separate from the other
models. Run its local commands from that directory. Container snapshots retain
upstream layouts and are pinned in `team_sources.json`.

See [merge handoff and verification](docs/INTEGRATION_2026-10-20.md). DVC metadata is
now included; a persistent shared remote / GCS bucket is still not configured.

## Team branch baseline containers

已完成的容器化工作、验证证据与剩余事项见 [容器化工作说明（中文）](docs/CONTAINERIZATION_WORK_SUMMARY_ZH.md)。

The default runner now uses the actual `breed-identification`, `adoption_prediction`, `aurfu-LOS-predict`, and `model/pawpularity-photo-baseline` implementations, pinned in `team_sources.json`. It runs the released EfficientNet-B3 checkpoint, slow-adoption classification, and Austin competing-risk/Ridge baselines. Pawpularity is also integrated through its pinned photo-model and preprocessing branches; see [Pawpularity containers](docs/PAWPULARITY_CONTAINERS.md).

```bash
bash scripts/run_containers.sh
```

Provide the authorized data packages on your machine before running; cloning the repository does not provide these inputs. The first successful team run trains adoption/Austin; subsequent matching runs reuse their saved models. `TEAM_MODE=train` forces training; `TEAM_MODE=reuse` requires a matching successful saved run. Existing `MODEL_MODE` applies only to the historical reference workflow.

See [团队模型容器说明](docs/TEAM_CONTAINERS.md) and [actual branch integration evidence](reports/team_container_validation.md). The older reference-model metrics below are not the team's model results.

## 数据工作区 / Data workstream

Sam's data acquisition, preprocessing and leakage checks, updated with real Pawpularity preprocessing on **2026-10-16**.
This repository contains code, field contracts and aggregate audit reports. The separately delivered data packages contain the actual datasets, frozen splits and prepared images. Cloning this repository does **not** download them.

| Source | Task | Verified prior work | In this repository |
|---|---|---|---|
| Oxford-IIIT Pet | Breed classification | 7,349 annotated image IDs, 37 classes; image audit and split manifests | Code and aggregate audit |
| Stanford Dogs | Dog breed classification | 20,580 original images; 20,415 prepared images, 120 classes | Code and aggregate audit |
| PetFinder Adoption Prediction | AdoptionSpeed ordinal classification | 14,993 labeled profiles; conservative cohort 11,553; 72,776 images audited | Code and aggregate audit |
| Austin Animal Center | Observed all-exit length of stay (LOS) | Separate legacy/current snapshots, episode pairing, temporal/animal splits and sparse features | Code and aggregate audits |
| PetFinder Pawpularity | Photo/profile engagement regression | 9,912 labeled originals checked; 7,811 prepared photos after cross-source quarantine; fixed 4,689/1,562/1,560 split | Code, real-run aggregate audit and model recommendations |

Oxford, Stanford, PetFinder Adoption and Austin entries describe earlier snapshot results. Pawpularity was processed on actual files on October 16; see [the completed run and training plan](docs/PAWPULARITY_TRAINING.md). That historical data handoff did not train a model. The integrated model modules and container entry points are listed above; their dated reports are separate execution evidence.

## DVC continuation — 2026-10-17

The real October 16 delivery has been independently revalidated (7,811 photos) and versioned with DVC. Raw-data reconstruction is wired and tested with synthetic inputs; this environment could not retrieve the 1 GB raw ZIP. See [DVC reproduction and exact access findings](docs/DVC.md). No shared or paid cloud remote has been selected.

**Have the original ZIP?** Use the [local / Colab workflow](docs/PAWPULARITY_LOCAL_COLAB_ZH.md)
added October 19, or [open the Colab notebook](https://colab.research.google.com/github/schen0320/AC215-furcast/blob/data/pawpularity-dvc/notebooks/Pawpularity_DVC_Rebuild.ipynb).
Supply the raw ZIP and the existing October 16 processed delivery. The entry point rebuilds with
DVC, compares every generated file and exports a small evidence package. Its synthetic integration
test passed. A real raw **Docker** reconstruction is documented separately in the container branch reports; the original DVC raw-rebuild and user Colab execution flags remain distinct and have not been reclassified.


## Start here

Python 3.11+:

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest test_guards test_pawpularity_guards test_petfinder_guards test_pawpularity_inputs -v
python run_data_pipeline.py --help
```

The tests use synthetic fixtures; they do not download data or establish model accuracy.

- [Pawpularity processing results and model recommendations](docs/PAWPULARITY_TRAINING.md)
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

Raw competition data, newly generated individual-level outputs, fitted transformers, archives and credentials are excluded from Git. The breed-identification branch already includes its released B3 checkpoint and attributed Wikimedia evaluation images; those existing assets are preserved. Obtain sources through their official access process or the authorized team handoff. Review each dataset's terms; repository code does not grant rights to its data. No project-wide software license has been selected yet.

## Historical reference baseline containers (Pawpularity excluded)

See [容器完整运行说明](docs/CONTAINERS.md) for prepared-data and raw-data modes, five CPU reference baseline services, model reuse and inference. These newly added reference models are separate from teammates' trained models. Start Docker Desktop, provide authorized inputs, then run:

```bash
export DATA_ROOT=/absolute/path/to/furcast-inputs
export DATA_MODE=prepared
bash scripts/run_reference_containers.sh
```

The shared Dockerfile uses the root `pyproject.toml` and committed `uv.lock`. Real-data runs remain dependent on the external data package; synthetic tests do not certify model accuracy.

The local real-data training and saved-model reuse runs have both completed for all five tasks. See [validation and results](reports/container_validation.md). Those reports describe the author’s execution environment. Inputs and saved models under `artifacts/` are excluded from Git; `MODEL_MODE=reuse` requires those files on the current machine.

Pawpularity has now passed real raw-data reconstruction, training, saved-model verification and single-photo inference in Docker. See [Pawpularity validation](reports/pawpularity_container_validation.md). Run it alone with `bash scripts/run_pawpularity.sh`; the default team runner includes it.
