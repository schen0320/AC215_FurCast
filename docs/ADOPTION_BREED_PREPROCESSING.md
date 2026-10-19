# Adoption and Breed preprocessing containers

Run from the repository root:

```bash
bash scripts/run_preprocessing.sh
```

Both services execute offline in existing locked CPU images. Raw inputs are read-only; outputs are writable. This also runs before the model stages in `bash scripts/run_containers.sh` by default. `RUN_PREPROCESSING=0` skips this step explicitly. Logs and JSON evidence are under the printed preprocessing directory; the main runner prints a sibling `<run>-preprocessing` directory. Processing and model failures stop the command.

## Breed: raw Oxford images

Requires `artifacts/team-inputs/oxford_images.tar.gz` (or set `DATA_ROOT`). Verifies the full archive hash, restores exactly 7,321 active images, and uses the **model branch's** frozen manifest, not the older reference-model manifest. Checks every file hash, decoding, class mapping, and split leakage with the original audit code. Exercises original training augmentation and validation/test transforms at 300×300, then performs saved B3 model inference on one image per split.

The image dataset, frozen manifest and audit live in `artifacts/breed-prepared/` (`BREED_PREPARED_DIR` overrides it). Existing images are audited again on reuse; corruption causes failure. A cached interrupted extraction may require removing only the failed file before retrying. This step does not retrain or rerun the entire Oxford test benchmark; existing model services retain their external evaluation.

```bash
bash scripts/run_preprocessing.sh breed-preprocessing
```

## Adoption: existing prepared data

The default `prepared` mode validates the nine-file frozen snapshot, sparse matrix shapes, finite values, target definition, and group separation using the model branch's own loader. Its report explicitly records `raw_rebuilt: false`. This is **not** evidence that raw PetFinder preprocessing has been rerun.

## Adoption: full raw rebuild

The two supplied Drive files are `PetFinder_Default_Photos_224.zip.part01/02`, already processed default photos. They cannot rebuild the raw tables or audit all original images. The Kaggle competition page identifies the source, but this machine currently has no Kaggle CLI or standard credentials; the attempted unauthenticated download returned HTTP 404.

Download the official competition data using your own Kaggle account. Do not share credentials in chat. Provide an extracted directory with this layout:

```text
train/train.csv
test/test.csv
breed_labels.csv
color_labels.csv
state_labels.csv
train_images/*.jpg
test_images/*.jpg
train_metadata/*.json
test_metadata/*.json
train_sentiment/*.json
test_sentiment/*.json
```

The directory must be the actual dataset root; expand any inner archives first. Alternatively place a ZIP with this same layout named `petfinder-adoption-prediction.zip` inside the input directory. ZIP contents are extracted temporarily inside the container; allow sufficient Docker memory for the full dataset. Missing tables/images fail before processing. Metadata and sentiment files contribute to the original audit and should be included for comparison with the historical snapshot.

```bash
ADOPTION_PREPROCESS_MODE=raw \
ADOPTION_RAW_DIR=/absolute/path/to/petfinder-root \
PREPROCESS_OUTPUT_ROOT="$PWD/artifacts/adoption-raw-001" \
bash scripts/run_preprocessing.sh adoption-preprocessing
```

This executes the existing image fingerprint audit → duplicate detection against the frozen breed guard → group split and train-only feature fitting → sparse matrices/default-photo export → original model snapshot validation. Outputs and logs remain available if validation fails. The default-photo ZIP includes member timestamps, and the original audit embeds its ZIP hash; a fresh rebuild may therefore differ from the historical snapshot even with the same images. The adapter deliberately refuses to pass a changed snapshot as the old one. Review differences before adopting a new data version; do not replace the model's snapshot hashes merely to bypass this check.

Only after a rebuilt snapshot passes the original contract can it replace the existing model inputs:

```bash
ADOPTION_DATA_DIR="$PWD/artifacts/adoption-raw-001/adoption/petfinder_adoption" \
bash scripts/run_containers.sh
```

A new reviewed dataset version would need its own snapshot and retrained model; this command supports the existing frozen version. Full raw Adoption verification is pending the actual official dataset; no performance result is claimed for a raw rebuild.
