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
The external run first verified all 95 files and the frozen manifest by SHA-256; nine
files were excluded by the documented class/duplicate rules.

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

Docker was not installed on the validation workstation. The Python pipeline and real
model were executed here; the container build/runtime must also be run on Docker Desktop
or the team's GCP VM using the documented one-command container entrypoint.
