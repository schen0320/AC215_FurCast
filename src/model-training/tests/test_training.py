"""Check data boundaries, ranking definitions, and exported-model behavior."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, save_npz
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import f1_score

from adoption_training.data import REQUIRED_FILES, load_prepared, sha256
from adoption_training.metrics import evaluate, ranking_metrics, select_threshold
from adoption_training.train import main


class MetricsTests(unittest.TestCase):
    def test_ranking_uses_total_positives_for_recall_and_rounds_up(self):
        result = ranking_metrics([1, 0, 1, 0, 1], [.8, .9, .7, .2, .1], .21)
        self.assertEqual(result, {"k": 2, "hits": 1, "precision": .5, "recall": 1 / 3})

    def test_average_precision_and_brier_definitions(self):
        result = evaluate([0, 1, 1], [.9, .8, .1])
        self.assertAlmostEqual(result["ap"], (.5 + 2 / 3) / 2)
        self.assertAlmostEqual(result["brier"], (.81 + .04 + .81) / 3)
        self.assertEqual(result["flagged_count"], 2)

    def test_tied_scores_are_reproducible(self):
        self.assertEqual(ranking_metrics([0, 1, 0, 1], [.5] * 4, .5),
                         ranking_metrics([0, 1, 0, 1], [.5] * 4, .5))

    def test_threshold_maximizes_actual_f1(self):
        y, p = np.array([0, 1, 1, 0]), np.array([.1, .2, .7, .8])
        threshold = select_threshold(y, p)
        self.assertEqual(threshold, .2)
        self.assertEqual(f1_score(y, p >= threshold), max(f1_score(y, p >= t) for t in p))

    def test_invalid_probability_is_rejected(self):
        for p in ([.2, np.nan], [.2, 1.1], [.2]):
            with self.subTest(p=p), self.assertRaises(ValueError):
                evaluate([0, 1], p)


class PreparedTrainingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data_dir = self.root / "prepared"
        self.data_dir.mkdir()
        self.output_dir = self.root / "outputs"
        self.manifest = self.root / "snapshot.json"
        audit = {"internal_splits": {}, "split_method": "Synthetic isolated groups"}
        for split in ("train", "validation", "test"):
            save_npz(self.data_dir / f"X_{split}.npz", csr_matrix([[-2., 0.], [-1., 1.], [1., 0.], [2., 1.]]))
            labels = pd.DataFrame({
                "PetID": [f"{split}-pet-{i}" for i in range(4)],
                "RescuerID": [f"{split}-rescuer-{i}" for i in range(4)],
                "split_group": [f"{split}-group-{i}" for i in range(4)],
                "duplicate_component": [f"{split}-duplicate-{i}" for i in range(4)],
                "split": split, "matrix_row": range(4),
                "AdoptionSpeed": [0, 2, 3, 4], "slow_listing_risk_label": [0, 0, 1, 1],
            })
            labels.to_csv(self.data_dir / f"labels_{split}.csv", index=False)
            audit["internal_splits"][split] = {"shape": [4, 2]}
        (self.data_dir / "feature_names.json").write_text(json.dumps(["num__Age", "cat__Type_1"]))
        (self.data_dir / "feature_policy.json").write_text(json.dumps({"used": ["Age", "Type"]}))
        (self.data_dir / "audit.json").write_text(json.dumps(audit))
        self.refresh_manifest()

    def refresh_manifest(self):
        self.manifest.write_text(json.dumps({"input_sha256": {
            name: sha256(self.data_dir / name) for name in REQUIRED_FILES
        }}))

    def load(self):
        return load_prepared(self.data_dir, self.manifest)

    def change_label(self, column, value):
        path = self.data_dir / "labels_validation.csv"
        labels = pd.read_csv(path)
        labels.loc[0, column] = value
        labels.to_csv(path, index=False)
        self.refresh_manifest()

    def arguments(self):
        return ["--data-dir", str(self.data_dir), "--output-dir", str(self.output_dir),
                "--snapshot-manifest", str(self.manifest)]

    def test_checksums_reject_modified_input(self):
        with (self.data_dir / "feature_names.json").open("a") as stream:
            stream.write(" ")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            self.load()

    def test_matrix_row_misalignment_is_rejected(self):
        self.change_label("matrix_row", 2)
        with self.assertRaisesRegex(ValueError, "matrix_row"):
            self.load()

    def test_derived_target_mismatch_is_rejected(self):
        self.change_label("slow_listing_risk_label", 1)
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.load()

    def test_invalid_adoption_speed_is_rejected(self):
        self.change_label("AdoptionSpeed", -1)
        with self.assertRaisesRegex(ValueError, "AdoptionSpeed"):
            self.load()

    def test_group_overlap_is_rejected(self):
        for column, value in (("PetID", "train-pet-0"), ("RescuerID", "train-rescuer-0"),
                              ("split_group", "train-group-0"), ("duplicate_component", "train-duplicate-0")):
            with self.subTest(column=column):
                path = self.data_dir / "labels_validation.csv"
                original = path.read_bytes()
                self.change_label(column, value)
                with self.assertRaisesRegex(ValueError, "Split leakage"):
                    self.load()
                path.write_bytes(original)
                self.refresh_manifest()

    def test_nonfinite_features_are_rejected(self):
        save_npz(self.data_dir / "X_train.npz", csr_matrix([[np.nan, 0.]] * 4))
        self.refresh_manifest()
        with self.assertRaisesRegex(ValueError, "non-finite"):
            self.load()

    def test_test_targets_and_test_matrix_are_not_used(self):
        path = self.data_dir / "labels_test.csv"
        pd.read_csv(path).drop(columns=["AdoptionSpeed", "slow_listing_risk_label"]).to_csv(path, index=False)
        (self.data_dir / "X_test.npz").write_bytes(b"Never deserialize test features during training")
        self.refresh_manifest()
        self.assertEqual(self.load().x_train.shape, (4, 2))

    def test_complete_run_exports_reloadable_model_and_preserves_inputs(self):
        before = {name: sha256(self.data_dir / name) for name in REQUIRED_FILES}
        self.assertEqual(main(self.arguments()), 0)
        run_dir = next(self.output_dir.iterdir())
        manifest = json.loads((run_dir / "run_manifest.json").read_text())
        self.assertEqual(manifest["status"], "succeeded")
        self.assertFalse(manifest["test_evaluated"])
        rows = pd.read_csv(run_dir / "validation_experiments.csv")
        self.assertEqual(len(rows), 4)
        selected = rows.loc[rows.model.eq(manifest["selected_model"])].iloc[0]
        self.assertEqual(selected.ap, rows.ap.max())
        bundle = joblib.load(run_dir / "baseline_model.joblib")
        scores = bundle["model"].predict_proba(self.load().x_validation)[:, 1]
        exported = pd.read_csv(run_dir / "validation_predictions.csv")
        np.testing.assert_allclose(scores, exported.p_slow, atol=1e-14)
        np.testing.assert_array_equal(exported.predicted_slow, scores >= bundle["threshold"])
        self.assertEqual(before, {name: sha256(self.data_dir / name) for name in REQUIRED_FILES})

    def test_nonconvergence_fails_with_recorded_status(self):
        def nonconverged(*args, **kwargs):
            warnings.warn("Synthetic convergence failure", ConvergenceWarning)

        with patch("adoption_training.train.LogisticRegression.fit", side_effect=nonconverged):
            self.assertEqual(main(self.arguments()), 1)
        run_dir = next(self.output_dir.iterdir())
        manifest = json.loads((run_dir / "run_manifest.json").read_text())
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(manifest["error_type"], "ConvergenceWarning")
        self.assertFalse((run_dir / "baseline_model.joblib").exists())

    def train_fixture(self):
        self.assertEqual(main(self.arguments()), 0)
        return next(self.output_dir.iterdir())

    def test_heldout_evaluation_uses_saved_model_and_threshold_without_fitting(self):
        from adoption_training.evaluate_test import evaluate_run

        run_dir = self.train_fixture()
        before = {p.name: sha256(p) for p in run_dir.iterdir() if p.is_file()}
        source_before = {name: sha256(self.data_dir / name) for name in REQUIRED_FILES}
        bundle = joblib.load(run_dir / "baseline_model.joblib")
        with patch("adoption_training.train.LogisticRegression.fit", side_effect=AssertionError("No test fitting")), \
             patch("adoption_training.train.DummyClassifier.fit", side_effect=AssertionError("No test fitting")), \
             patch("adoption_training.metrics.select_threshold", side_effect=AssertionError("No test tuning")), \
             patch("adoption_training.train.select_threshold", side_effect=AssertionError("No test tuning")):
            output = evaluate_run(run_dir, self.data_dir, self.manifest)
        metrics = json.loads((output / "test_metrics.json").read_text())
        self.assertEqual(metrics["threshold"], bundle["threshold"])
        exported = pd.read_csv(output / "test_predictions.csv")
        x = csr_matrix([[-2., 0.], [-1., 1.], [1., 0.], [2., 1.]])
        np.testing.assert_allclose(exported.p_slow, bundle["model"].predict_proba(x)[:, 1], atol=1e-14)
        manifest = json.loads((output / "evaluation_manifest.json").read_text())
        self.assertEqual(manifest["status"], "succeeded")
        self.assertTrue(manifest["test_evaluated"])
        self.assertFalse(manifest["model_refitted"])
        self.assertFalse(manifest["threshold_retuned"])
        self.assertEqual(before, {p.name: sha256(p) for p in run_dir.iterdir() if p.is_file()})
        self.assertEqual(source_before, {name: sha256(self.data_dir / name) for name in REQUIRED_FILES})
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            evaluate_run(run_dir, self.data_dir, self.manifest)

    def test_heldout_evaluation_rejects_modified_model(self):
        from adoption_training.evaluate_test import evaluate_run

        run_dir = self.train_fixture()
        with (run_dir / "baseline_model.joblib").open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "model checksum"):
            evaluate_run(run_dir, self.data_dir, self.manifest)
        self.assertFalse((run_dir / "test_evaluation").exists())

    def test_heldout_evaluation_rejects_different_snapshot(self):
        from adoption_training.evaluate_test import evaluate_run

        run_dir = self.train_fixture()
        with (self.data_dir / "feature_names.json").open("a") as stream:
            stream.write(" ")
        self.refresh_manifest()
        with self.assertRaisesRegex(ValueError, "training snapshot"):
            evaluate_run(run_dir, self.data_dir, self.manifest)
        self.assertFalse((run_dir / "test_evaluation").exists())


if __name__ == "__main__":
    unittest.main()
