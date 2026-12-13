# LightGBM IPCW comparison

This evidence summarizes the successful seed-42 run02 at source commit `ed9264b36219f02640ce608e928dc737e506f064`. It compares complete-case training with IPCW training on the same 63,065 training rows (legacy intake year >=2020) and frozen 5,755-row validation split. The shared preprocessor emits 90 columns; LightGBM adds two landmark features.

- [Summary and provenance hashes](summary.json): design, execution, metrics, weights, artifact checks and limitations.
- [Comparison table](comparison.csv): primary mean Brier and d0/d30 Brier, BSS, AUC and CITL.
- Aggregate calibration bins: [baseline d0](calibration_baseline_d0.csv), [IPCW d0](calibration_ipcw_d0.csv), [baseline d30](calibration_baseline_d30.csv), [IPCW d30](calibration_ipcw_d30.csv).

Mean Brier increased from **0.18402987** to **0.18436735** (+0.00033748; lower is better). Absolute CITL improved at both landmarks, while the descriptive count-weighted absolute bin gap worsened. This single validation comparison does not support an IPCW primary-metric improvement. Validation also controlled early stopping; these are not held-out test or significance results.

The formal run02 exited with code 0 in 83.33 s and supersedes an initial local native-library import failure. Failed logs remain local. Model/preprocessor hashes were checked without deserializing artifacts during packaging. No test labels, test matrices or mixed master-label table were opened in the recorded Python audits. The shared predictor table includes multiple cohorts; only train/validation rows were used. No automatic promotion or deployment occurred.

Only sanitized aggregates and hashes are included. Original source filenames in the summary are relative to the external experiment task, not repository links. Calibration-bin estimates are descriptive, and Kish effective size counts weighted rows rather than independent animals.
