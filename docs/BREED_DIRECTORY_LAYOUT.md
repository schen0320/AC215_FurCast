# Breed Identification directory handoff

The Breed component follows the team's `src/<component>/<model>` entry-point pattern.
To avoid copying the same implementation into four places, the importable Python package
is currently kept in one canonical location, `breed_identification/`; the `src/` folders
expose task-specific commands and handoff notes.

```text
raw/
└── breed_identification.dvc             # Pointer to the verified raw Oxford archive

results/
└── breed_identification/
    ├── preprocessed_v1.dvc              # Pointer to the 7,321 extracted active images
    ├── splits_v1.dvc                    # Pointer to frozen train/validation/test manifests
    └── model_v1.dvc                     # Pointer to B3 model, config, provenance, metrics

src/
├── data-processor/
│   └── breed_identification/
│       ├── README.md                    # Audit and preprocessing usage
│       └── __main__.py                  # Entry point → breed_identification.audit_data
├── model-training/
│   └── breed_identification/
│       ├── README.md                    # Model, inputs, outputs, metrics, limitations
│       └── __main__.py                  # Entry point → breed_identification.train
├── model-deploy/
│   └── breed_identification/
│       ├── README.md                    # Prediction API and UI contract
│       └── __main__.py                  # Entry point → breed_identification.predict
└── ml-workflow/
    └── breed_identification/
        ├── README.md                    # End-to-end workflow instructions
        └── __main__.py                  # Entry point → breed_identification.pipeline

breed_identification/                    # Canonical shared Python package
├── audit_data.py                         # Decode/hash/class/split audit
├── dataset.py                            # Manifest, split checks, image transforms
├── model.py, train.py                    # EfficientNet-B0 baseline/B3 transfer learning
├── evaluate.py, error_analysis.py        # Held-out metrics, confusion and error cases
├── predict.py, api.py                    # Top-3 inference, uncertainty rule, FastAPI
├── pipeline.py, external_evaluate.py     # Workflow and labeled external-photo scoring
├── data/
│   ├── oxford/                            # Version metadata and fixed split manifest only
│   └── external_commons_v1/               # 95 external photos, manifest, attribution
├── artifacts/
│   ├── oxford_b3_v1/                      # Delivered B3 weights, class map, config, evidence
│   └── baseline_b0_evidence/              # Baseline metrics/config/history; no B0 weights
├── reports/
│   ├── oxford_recheck_20261018/           # Test predictions, confusion matrix, error examples
│   ├── external_commons_v1/               # External predictions and metrics
│   └── milestone2_validation_20261021/    # Compact validation report and hashes
├── static/index.html                      # English image-upload UI
├── tests/                                 # Unit/API/data-guard tests
├── pyproject.toml, uv.lock                # Reproducible module dependencies
└── README.md                              # Usage, results, limitations and handoff
```

The `src/` entry points call the canonical package; they are not duplicate copies of its
implementation. The DVC payloads are restored under `raw/` and `results/`, not committed
as image/model blobs in the source folders. If the team later requires all implementation
files to be physically split among the `src/` component folders, treat that as a separate
refactor and preserve the existing package/API contracts with tests.
