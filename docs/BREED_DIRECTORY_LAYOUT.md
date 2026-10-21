# Breed Identification directory handoff

The Breed implementation now follows the physical `src/<component>/breed_identification/`
layout used by the Austin LOS contribution. Model/data code is not duplicated across
folders; the root `breed_identification` package keeps the existing import names working
and stores shared data, model, and report assets.

```text
raw/
└── breed_identification.dvc              # Pointer to verified Oxford archive

results/
└── breed_identification/
    ├── preprocessed_v1.dvc               # Pointer to extracted active images
    ├── splits_v1.dvc                     # Pointer to fixed split manifests
    └── model_v1.dvc                      # Pointer to B3 checkpoint/provenance

src/
├── data-processor/breed_identification/
│   ├── audit_data.py                     # Hash/decode/class/split audit
│   ├── dataset.py                        # Manifest validation and transforms
│   ├── pyproject.toml                    # Component dependencies
│   ├── README.md
│   └── __main__.py                       # Data-audit CLI
├── model-training/breed_identification/
│   ├── model.py, train.py                # EfficientNet-B0/B3 and training
│   ├── evaluate.py                       # Held-out metrics and confusion matrix
│   ├── error_analysis.py                 # Misclassifications and confusion pairs
│   ├── smoke_test.py                     # Quick data/model smoke test
│   ├── pyproject.toml                    # Component dependencies
│   ├── README.md
│   └── __main__.py                       # Training CLI
├── model-deploy/breed_identification/
│   ├── predict.py                        # Top-3 and uncertainty assessment
│   ├── api.py                            # FastAPI upload/health endpoints
│   ├── static/index.html                 # English upload UI
│   ├── pyproject.toml                    # Component dependencies
│   ├── README.md
│   └── __main__.py                       # Single-photo CLI
└── ml-workflow/breed_identification/
    ├── pipeline.py                      # Audit → train → evaluate workflow
    ├── external_evaluate.py              # Labeled external-photo scoring
    ├── pyproject.toml                    # Component dependencies
    ├── README.md
    └── __main__.py                       # Workflow CLI

breed_identification/
├── __init__.py, paths.py                # Shared import namespace and asset paths
├── data/
│   ├── oxford/                            # Split manifest and dataset version metadata
│   └── external_commons_v1/               # 95 photos, manifest, and attribution
├── artifacts/
│   ├── oxford_b3_v1/                      # Delivered B3 checkpoint and evidence
│   └── baseline_b0_evidence/              # Baseline metrics/config/history, no B0 weights
├── reports/
│   ├── oxford_recheck_20261018/           # Predictions, confusion matrix, error examples
│   ├── external_commons_v1/               # External-photo metrics and predictions
│   └── milestone2_validation_20261021/    # Compact validation results and hashes
├── pyproject.toml, uv.lock                # Shared module environment
└── README.md                              # Usage, metrics, limitations, handoff

tests/breed_identification/                # Unit/API/data-guard tests
containers/team/breed-env/                 # Locked CPU container environment (uv)
```

The team snapshot used by Docker includes the root assets plus all four component folders
and `tests/breed_identification/`. Raw Oxford image bytes are not committed to Git; they
are versioned through DVC under `raw/` and `results/`.
