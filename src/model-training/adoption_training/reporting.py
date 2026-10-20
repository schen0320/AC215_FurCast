"""Save validation diagnostics and a concise experiment rationale."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import f1_score, precision_recall_curve

from .metrics import ranking_metrics


def save_plots(run_dir, data, probabilities, best_name, seed):
    y = data.y_validation
    best_probability = probabilities[best_name]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4))
    for name, probability in probabilities.items():
        if name == "dummy_prior":
            continue
        p, r, _ = precision_recall_curve(y, probability)
        axes[0].step(r, p, where="post", label=name)
    axes[0].axhline(y.mean(), color="gray", linestyle="--", label="Prior / random reference")
    axes[0].set(xlabel="Recall", ylabel="Precision", title="Validation precision-recall", xlim=(0, 1), ylim=(0, 1))
    axes[0].legend(fontsize=8)
    observed, predicted = calibration_curve(y, best_probability, n_bins=8, strategy="quantile")
    axes[1].plot(predicted, observed, "o-", label=best_name)
    axes[1].plot([0, 1], [0, 1], "--", color="gray")
    axes[1].set(xlabel="Mean predicted probability", ylabel="Observed slow rate", title="Validation calibration", xlim=(0, 1), ylim=(0, 1))
    fractions = np.arange(0.05, 1.01, 0.05)
    recalls = [ranking_metrics(y, best_probability, f, seed)["recall"] for f in fractions]
    axes[2].plot(fractions, recalls, "o-", label=best_name)
    axes[2].plot([0, 1], [0, 1], "--", color="gray", label="Random ranking expectation")
    axes[2].set(xlabel="Fraction reviewed", ylabel="Recall", title="Validation review budget", xlim=(0, 1), ylim=(0, 1))
    axes[2].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(run_dir / "validation_diagnostics.png", dpi=160)
    plt.close(fig)


def save_report(run_dir, data, experiments, manifest, selected):
    prior = experiments.loc[experiments.model.eq("dummy_prior")].iloc[0]
    always_slow_f1 = f1_score(data.y_validation, np.ones_like(data.y_validation))
    lines = [
        "# PetFinder Slow-Adoption Risk: Early Experiments", "",
        f"Run (UTC): {manifest['run_id_utc']}. Component: {manifest['component_version']}.",
        f"Snapshot: `{data.snapshot_sha256}`. Seed: {manifest['seed']}.", "",
        "## Task and input",
        "Predict P(AdoptionSpeed in {3,4}), not exact days until adoption.",
        f"Use {len(data.policy['used'])} allowed fields encoded into {len(data.feature_names)} columns.",
        f"Fit on {len(data.y_train):,} training rows; select on {len(data.y_validation):,} validation rows.",
        f"Preserve the source split: {data.split_method}.",
        "This component reads prepared files only. No collection, preprocessing, re-splitting, or resampling is performed.",
        "Test files are checksummed and test identity metadata is checked for overlap; test targets are not scored.", "",
        "## Design rationale",
        "A prior-only classifier is the no-feature reference. Logistic regression directly accepts the sparse matrices.",
        f"The C sweep {manifest['c_values']} compares regularization strengths; smaller C means stronger regularization.",
        f"No class weighting: the training slow rate is {data.y_train.mean():.2%}.",
        "Select maximum validation AP, using candidate order to break ties. AP means Average Precision, not trapezoidal PR-AUC.",
        "Select a separate flag threshold by maximum validation F1, breaking ties toward the highest threshold.",
        "Top-10% and top-20% ranking evaluate review capacity independently of the flag threshold.",
        "Equal scores use seeded random tie-breaking; dummy top-K scores do not establish ranking ability.", "",
        "## Validation results (F1 uses threshold 0.5)",
        "| Model | AP | ROC-AUC | Brier | P@20% | R@20% | F1@0.5 | Fit seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in experiments.to_dict("records"):
        lines.append(f"| {row['model']} | {row['ap']:.4f} | {row['roc_auc']:.4f} | {row['brier']:.4f} | {row['precision_at_20pct']:.4f} | {row['recall_at_20pct']:.4f} | {row['f1']:.4f} | {row['fit_seconds']:.3f} |")
    lines += [
        "", "## Decision and interpretation",
        f"Select **{manifest['selected_model']}**. AP gain over prior: {selected['ap'] - prior['ap']:+.4f}.",
        f"Brier change versus prior: {selected['brier'] - prior['brier']:+.4f} (negative is better).",
        f"At top 20%, review {selected['k_at_20pct']} profiles and find {selected['hits_at_20pct']} of {int(data.y_validation.sum())} slow profiles.",
        f"The tuned threshold {selected['threshold']:.6f} gives validation F1 {selected['f1']:.4f} and flags {selected['flagged_count']} profiles ({selected['flagged_fraction']:.1%}).",
        f"Always predicting slow gives F1 {always_slow_f1:.4f}. A maximum-F1 threshold does not enforce a review budget.",
        "Model and threshold selection reuse validation data; these development scores are not unbiased final test estimates.", "",
        "## Next technical decisions",
        "1. Keep the same cohort, splits, and feature policy when comparing CatBoost on original categorical fields.",
        "2. If probability accuracy is inadequate, evaluate calibration with group-isolated training folds before final test evaluation.",
        "3. Consider text or image features only after checking availability at prediction time and leakage, on comparable cohorts.",
        "4. Freeze model choices and the operational review rule, then evaluate the reserved internal test once.",
        "5. Later move the same versioned input contract to GCS and orchestrate containers in Vertex AI Pipelines.", "",
        "## Limits",
        "The curated cohort consists of single-pet listings. Group validation is not temporal validation or proof of future shelter performance.",
        "Field/photo timestamps remain unverified. Association with slow adoption does not prove intervention effectiveness.",
        "Probability scores have not undergone a separate calibration experiment.",
        "The model artifact expects the same prepared feature matrix, not raw profiles. Serving also needs the matching training-fitted preprocessor.",
        "Source audit.json records the prior preprocessing run; this separate report records model training.", "",
        "## Final test", "Not evaluated. No test-based tuning.",
    ]
    (run_dir / "experiment_report.md").write_text("\n".join(lines) + "\n")
