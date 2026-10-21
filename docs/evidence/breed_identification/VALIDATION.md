# Breed Identification validation — 2026-10-21

The frozen EfficientNet-B3 checkpoint was re-evaluated from image pixels with the
current code. Labels were used only after inference for scoring.

## Results

| Dataset | Samples scored | Classes | Top-1 | Top-3 | Macro F1 |
|---|---:|---:|---:|---:|---:|
| Oxford-IIIT Pet frozen test split | 3,669 | 37 | 93.84% (3,443/3,669) | 99.32% (3,644/3,669) | 93.80% |
| External Wikimedia Commons collection | 86 of 95 | 37 | 88.37% (76/86) | 97.67% (84/86) | 87.55% |

The Oxford run produced per-image predictions, a classification report, a confusion
matrix, 226 misclassified cases, frequent confusion pairs, and example error images.
To avoid committing a duplicate multi-megabyte copy, those detailed artifacts remain in
the canonical `reports/oxford_recheck_20261018/` directory; the values were reproduced
on 2026-10-21 and are recorded in the adjacent `verification.json`. The external run
first verified all 95 files and the frozen manifest by SHA-256; its canonical detailed
artifacts remain in `reports/external_commons_v1/`.

## Integrity and software checks

- 14 unit/API/data-guard tests passed.
- Checkpoint SHA-256: `bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`.
- Oxford manifest SHA-256: `1d742907e880ea6a4219ca08a6c41126f8a8ff4f336f17daa93cdac245389ae6`.
- External manifest SHA-256: `f353d3f0686c3bb17c6557b1d185e24aea82ae102b5007707600944799eeaa14`.
- Recomputed metrics match the previously frozen results.
- Committed outputs contain only repository-relative image members, not developer-machine paths.

## Limits

This is a closed-set classifier for 37 Oxford breeds. It cannot reliably identify
mixed-breed pets or breeds outside those classes. The external collection is a small
convenience sample, not a representative shelter sample or a future untouched holdout.
Softmax values are not calibrated pedigree probabilities. Low-confidence or close
predictions are therefore marked `Possibly mixed breed / uncertain` for staff review.

The Breed Docker services passed in Docker Desktop on 2026-10-21 as run
`breed-validation-20261021-5`, using the source snapshot pinned by
`team_sources.json` (`9d01a19bcccff8a13d2634a6f585f79c68ae34d8`). In this
PowerShell run the services were invoked directly; the bash wrapper itself was not
run. The Linux CPU image passed all 14 tests, the 7,321-image audit, both evaluations,
and error analysis. See `verification.json` for the run ID and hashes. This was
evaluation of the saved checkpoint, not model training.
