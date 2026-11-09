# Training interface handoff — 2026-11-10

Start with [the input/switch instructions](../../austin_training_data_switch.md).
Muxin can keep developing training against the original current C bundle. The
new legacy B schema delivery is complete and readable; it is not a path-only
replacement for the existing C training reader.

| Actual read-only check | Result |
|---|---|
| Original current: unchanged `load_train_validation` | Passed, 7,398 × 86 train / 5,755 × 86 validation |
| Same-directory original preprocessor, all train/validation rows | Names/order match; maximum matrix difference 1.11e-15 |
| Existing review C: same loader, temporary process-only binding | Passed, same active current counts; legacy train remains 0 |
| Review companion preprocessor, all train/validation rows | Names/order match; maximum matrix difference 6.67e-16 |
| New legacy B passed to C loader | Expected rejection: feature_names.json absent; eight C files absent |
| New legacy B positive table read | Reuse passed 157,008-row empty-cache B-reader evidence; all data/reader SHA still match |
| Inputs after checking | All 11 original current, 8 legacy B and 20 review files unchanged |
| Final probe | Exit 0; 23.433 seconds |

The C probe calls the real `los_cox.data_io.load_train_validation` and the real
`los_cox.artifacts.load_artifact` for the companion preprocessor. Its temporary
SRC/FEATURES override is confined to the probe process and restored in finally.
It does not add a training argument or make an unassigned B table trainable.
Preprocessors only transform: no fit is called and no model artifact is loaded.
Test files are read only to calculate hashes; test rows/matrices are not loaded
for modeling or scoring. File names/types/label definitions and the minimum
unimplemented training changes are documented, not patched into Muxin's code.

`interface-review.json` and `artifact-contract-review.json` are independent
read-only source/artifact reviews. Same 86-column width does not mean compatible
coordinates: only 19 column positions have the same names. Train-label float
serialization differences are within the recorded tolerance; reported difference
counts depend on CSV float parser. Validation/test label bytes are unchanged.

The exact runtime was a separate read-only-task environment: existing pinned
B requirements plus shared-training-lock versions matplotlib 3.11.2, lifelines
0.30.3 and scikit-survival 0.28.0, with editable data/training packages installed
--no-deps. Package versions are in the run receipt. The original B environment
and teammate training lock are unchanged. The documented consumer command uses
the normal shared training environment. No full workflow is executed here.

Draft failure records are retained and labeled: the initial probe had a syntax
error before reading data; a second draft tried direct joblib.load and encountered
the historical train_only_preprocessing module name. This was a probe mistake,
corrected by using the repository's actual artifact loader, not a production
training failure. The first real-loader success took 450.271 seconds including
cold dynamic-library/font-cache setup. The final success repeats the contract
probe after correcting a metadata field to distinguish hashing test files from
loading/scoring test rows. These times are not model-training performance data.

All data and DVC pointers remain unchanged, so prior successful DVC push and
independent empty-cache recovery are reused. Nothing is uploaded again and no
raw audit, cleaning, splitting, processor fitting, 94-test suite or model training
is repeated. Full unsanitized logs, OS sampling diagnostics and the isolated
reading environment remain local. Published files contain sanitized aggregate
metadata/logs and a runnable read-only probe, no raw animal rows or credentials.
