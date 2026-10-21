# Breed Identification data processing

This service owns the Oxford-IIIT Pet image audit and fixed split contract for
the FurCast breed classifier. The reviewed implementation remains in the
canonical `breed_identification` package; this folder exposes its data-processing
entry point without keeping a duplicate implementation. Core files are
`breed_identification/dataset.py` (manifest/split validation and transforms) and
`breed_identification/audit_data.py` (image hashes, decoding, classes, and split checks).
See `docs/BREED_DIRECTORY_LAYOUT.md` for the complete component map.

From the repository root:

```powershell
python src/data-processor/breed_identification/__main__.py --manifest results/breed_identification/splits_v1/image_splits.csv --image-root results/breed_identification/preprocessed_v1 --output results/breed_identification/data_audit.json
```

Tracked inputs are restored with DVC. Do not commit raw or processed images to
Git.
