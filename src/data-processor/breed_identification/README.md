# Breed Identification data processing

This service owns the Oxford-IIIT Pet image audit and fixed split contract for
the FurCast breed classifier. Its implementation is in this directory:
`dataset.py` validates manifests/splits and defines image transforms;
`audit_data.py` checks image hashes, decoding, classes, and split integrity.
The namespace package in `src/model-training/breed_identification/` extends
its import path so the other components retain the established
`breed_identification.*` imports. See
`docs/BREED_DIRECTORY_LAYOUT.md` for the complete component map.

From the repository root:

```powershell
python src/data-processor/breed_identification/__main__.py --manifest results/breed_identification/preprocessing/splits_v1/image_splits.csv --image-root results/breed_identification/preprocessing/images_v1 --output results/breed_identification/data_audit.json
```

Tracked inputs are restored with DVC. Do not commit raw or processed images to
Git.
