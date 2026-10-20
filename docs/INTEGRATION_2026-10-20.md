# Team integration — 2026-10-20

All ready model, data/DVC and container branches are integrated together. No
teammate branch is deleted. This handoff records the code integration and its
checks; it is not a new training run or a new dataset release.

## Integrated source revisions

| Source | Commit | Location in the integrated tree |
|---|---|---|
| main | `d87e6c00aa13b394316cb929de09184be6ad6291` | Original files retained |
| data/pawpularity-preprocessing | `27d8e87a148993b35dd4ae9d4ed0b8af92918192` | Root data tools and reports |
| data/pawpularity-dvc | `131d32d205bd06841fff24483354a0915fbf0eb8` | Root DVC configuration, pointers and rebuild tools |
| breed-identification | `7d3c40c9f50016e2033ec4ade9ff900189881cc4` | `breed_identification/` |
| model/pawpularity-photo-baseline | `5a3ad081d358715ddd3995c98b42d9aaeaf1f453` | `photo_assessment/` |
| adoption_prediction | `b9963610dcb34ed41d45a62e66f0200b2df73233` | `src/model-training/` |
| aurfu-LOS-predict | `564d28abef314688b8de6f3b9030688dd0f2d0c4` | `austin_survival/` |
| containerization | `9e2b9d421a2d147289e6aa63a0ab2c46c2e3fbf8` | Root Compose files, runners and `containers/` |
| update-datapreprocessor-austin | `871fda660c23692c3046bec703f55f4fd9609d17` | Already part of main |

## Conflict resolution and entry points

- The LOS branch removed shared data files and used a different root environment.
  Its complete source tree is preserved, byte for byte, under `austin_survival/`.
  Run its commands from that directory with its own `uv.lock` (sklearn 1.9.1).
  The root reference/container environment remains separate (sklearn 1.8.0).
- The Adoption and photo modules also retain their independent lock files. Do not
  install all modules' dependencies into one environment.
- `.gitignore` keeps runtime artifacts out of Git while allowing `artifacts/*.dvc`
  and `artifacts/inputs/*.dvc` pointers to be tracked.
- Team containers use `compose.yaml`. The standalone Adoption launcher and Make
  target now explicitly select `docker-compose.yml`, avoiding Compose's filename
  precedence when both files exist.
- Containers materialize source snapshots using `team_sources.json`. The Austin
  pin is advanced to the latest revision above. The snapshot retains the upstream
  root layout even though the local integrated module is under `austin_survival/`.
  Future model edits require updating the corresponding pin before container use.
- Existing breed checkpoint and attributed external evaluation photos already
  committed by the breed branch are retained. Other data/model packages are not
  supplied by cloning this repository.

## Checks executed on the integrated code

Python 3.12.14; each module installed successfully from its own locked environment.

| Scope | Command (from the indicated module directory) | Result |
|---|---|---|
| Root reference/pipeline | `uv run --frozen --with pytest python -m pytest test_baselines.py test_pipeline_paths.py -q` | 8 passed |
| Adoption: `src/model-training/` | `uv run --frozen python -m unittest discover -s tests -v` | 17 passed |
| Austin: `austin_survival/` | `uv run --frozen python -m pytest tests test_guards.py test_pipeline_paths.py -q` | 72 passed, 4 skipped |
| Photo: `photo_assessment/` | `uv run --frozen python -m unittest discover -s tests -p test_data_guards.py -v` | 4 passed |
| Breed: environment from `containers/team/breed-env/`, repository on PYTHONPATH | `python -m unittest discover -s breed_identification/tests -v` | 12 passed |
| Data: pinned data/DVC requirements in a separate environment | `python -m pytest test_guards.py test_pawpularity_guards.py test_petfinder_guards.py test_pawpularity_inputs.py test_pipeline_paths.py -q` | 33 passed, 2 skipped, 7 subtests passed |

Total: **146 passed, 6 skipped**, plus 7 subtests. Data-dependent tests requiring
rebuilt matrices or exported audit files were skipped because those real inputs
are absent from this checkout. Synthetic tests do not establish model accuracy.

The source-snapshot export and shell syntax checks passed. All original main paths
are retained and the Austin subtree exactly matches its upstream tree. Additional
DVC and static integration results are recorded in
[`validation.json`](../reports/integration_2026-10-20/validation.json).

**Docker is unavailable in this integration environment**, so no image build or
container execution was repeated here. Existing dated container reports remain
historical evidence; in particular, the earlier Austin container run used commit
`d9b918e2b2dc6d1c037c46dffc776095587f1865`, not the newer Austin pin. Rebuild and
run that updated image on a Docker-enabled machine before relying on its runtime
verification. No new model metrics or real-data reproduction are claimed here.

## Team usage

After the integration is merged, start from a clean working tree:

```bash
git switch main
git pull --ff-only origin main
git fetch origin
python scripts/sync_team_sources.py
```

For local Austin development:

```bash
cd austin_survival
uv sync --locked
uv run --frozen python -m pytest tests test_guards.py test_pipeline_paths.py -q
```

For team containers, install Docker, provide the authorized data and model
packages, and follow [TEAM_CONTAINERS.md](TEAM_CONTAINERS.md) and
[PAWPULARITY_CONTAINERS.md](PAWPULARITY_CONTAINERS.md):

```bash
bash scripts/run_containers.sh
```

DVC configuration and version pointers are now included in the integration.
**A persistent shared remote/GCS bucket is not configured.** Follow
[DVC.md](DVC.md) for the local package workflow; a fresh clone alone cannot fetch
all data with `dvc pull`. Temporary local-remote roundtrip tests do not configure
team storage. Real raw Docker reconstruction, real raw DVC reconstruction and
synthetic DVC tests are separate pieces of evidence.

Austin LOS/competing-risk targets, PetFinder AdoptionSpeed and Pawpularity remain
separate tasks. This merge does not combine Austin legacy/current training cohorts
or evaluate the previously untouched Pawpularity test split.
