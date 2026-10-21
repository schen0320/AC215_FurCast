# Breed Identification directory layout

Breed files follow the repository's component-per-model layout. Data and
trained artifacts are versioned with DVC; source, configuration, the small
external evaluation sample, and reports are tracked in Git.

```text
AC215-furcast/
├── .dvc/config                         # shared remotes plus breed-gcs
├── docs/
│   ├── breed_identification_model_report.md
│   ├── breed_identification_input_output.md
│   ├── BREED_CONTAINERS.md
│   ├── BREED_DVC_GCS.md
│   ├── BREED_MILESTONE2_CHECKLIST.md
│   ├── figures/breed_ui_running.png
│   ├── evidence/breed_identification/
│   └── reports/breed_identification/      # B0, Oxford test, external reports
├── raw/
│   ├── austin_los.dvc                   # existing team contribution
│   ├── breed_identification.dvc         # Oxford source archive
│   └── breed_identification_external/    # outside photos + manifest
├── results/
│   ├── austin_los/                      # existing team contribution
│   └── breed_identification/
│       ├── preprocessing.dvc            # prepared images + fixed split files
│       └── experiments/
│           └── product_v1.dvc            # EfficientNet-B3 and evaluation artifacts
└── src/
    ├── data-processor/breed_identification/
    │   ├── audit_data.py
    │   ├── dataset.py
    │   └── README.md
    ├── model-training/breed_identification/
    │   ├── Dockerfile                    # build from repository root
    │   ├── pyproject.toml
    │   ├── uv.lock
    │   ├── train.py, model.py, evaluate.py, error_analysis.py
    │   ├── paths.py                      # portable repository-relative paths
    │   ├── tests/
    │   └── README.md
    ├── model-deploy/breed_identification/
    │   ├── api.py, predict.py
    │   └── static/index.html
    └── ml-workflow/breed_identification/
        ├── pipeline.py
        └── external_evaluate.py
```

`breed-gcs` points to `gs://ac215-furcast/breed-identification`; Austin's
remote and the team's default DVC remote remain unchanged. The container
builds from the repository root after the product-model DVC output is pulled.
Shared Compose files and other teams' files are outside this Breed-only
contribution.
