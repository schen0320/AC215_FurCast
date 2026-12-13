# Oxford B3 External Photo Evaluation

Each photo was re-scored with the saved model. Model SHA-256:
`bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`.
The model receives image pixels only; filenames and true labels are used only
after prediction for scoring.

- Photos retained: 95; eligible for scoring: 86; represented classes: 37.
- Excluded: four out-of-class photos, four possible Oxford duplicates, and one
  duplicate within the external collection.
- The old count of 87 scored photos double-counted IDs 28 and 29, which are
  byte-identical; the corrected count is 86.
- Top-1: 76/86 = 88.37%.
- Top-3: 84/86 = 97.67%.
- Macro F1: 87.55%.

## Limitations

This is a convenience sample of one to three photos per class, not a random
shelter test set. Labels come from Commons titles, descriptions, or categories
and are not pedigree-verified. Perceptual-hash checks can find likely
duplicates with Oxford but cannot prove independence from ImageNet pretraining
data.

The model weights were not changed or tuned on these photos. This run corrected
duplicate counting and mobile-photo EXIF orientation handling. If these results
are later used to change the model, this collection must no longer be described
as an unseen blind holdout.

Photos outside the 37 classes, mixed-breed animals, and non-pets can still
receive high scores; predictions are candidates for staff review only.

## Top-1 errors

| ID | Source label | Top prediction | Score | Source label in Top 3 |
|---|---|---|---:|---|
| 26 | British_Shorthair | Maine_Coon | 50.7% | Yes |
| 27 | British_Shorthair | Bombay | 84.3% | Yes |
| 30 | american_pit_bull_terrier | staffordshire_bull_terrier | 47.8% | Yes |
| 47 | Birman | Maine_Coon | 80.7% | No |
| 48 | Birman | Ragdoll | 62.1% | Yes |
| 61 | english_cocker_spaniel | english_setter | 73.9% | Yes |
| 62 | english_cocker_spaniel | english_setter | 51.8% | Yes |
| 81 | Persian | Ragdoll | 53.0% | Yes |
| 87 | Ragdoll | Birman | 69.5% | Yes |
| 93 | wheaten_terrier | english_setter | 84.5% | No |

Per-photo predictions for all 95 retained images are in `predictions.csv` and
`predictions.json`. The data manifest and `ATTRIBUTION.md` list sources,
authors, licenses, and exclusion reasons.
