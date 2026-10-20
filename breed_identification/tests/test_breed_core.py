"""Focused checks for split leakage and the backend import contract."""

from __future__ import annotations

import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path

import pandas as pd
import torch
from PIL import Image, ImageOps

from breed_identification.dataset import build_transform, load_manifest
from breed_identification.predict import BreedPredictor, assess_uncertainty, predict_top_k
from breed_identification.evaluate import verify_manifest_identity


class BreedCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "manifest.csv"
        rows = []
        for index, split in enumerate(("train", "validation", "test"), start=1):
            for class_id, name in ((1, "Abyssinian"), (2, "pug")):
                image_id = f"{name}_{index}"
                rows.append({
                    "image_id": image_id,
                    "class_id": class_id,
                    "archive_member": f"images/{image_id}.jpg",
                    "clean_split": split,
                    "file_sha256": f"{image_id}-file",
                    "pixel_sha256": f"{image_id}-pixel",
                    "duplicate_component": f"{image_id}-component",
                })
        self.frame = pd.DataFrame(rows)

    def test_manifest_and_class_mapping(self) -> None:
        self.frame.to_csv(self.path, index=False)
        frame, names = load_manifest(self.path)
        self.assertEqual(len(frame), 6)
        self.assertEqual(names, ["Abyssinian", "pug"])

    def test_cross_split_duplicate_is_rejected(self) -> None:
        self.frame.loc[2, "pixel_sha256"] = self.frame.loc[0, "pixel_sha256"]
        self.frame.to_csv(self.path, index=False)
        with self.assertRaisesRegex(ValueError, "pixel_sha256"):
            load_manifest(self.path)

    def test_missing_class_is_rejected(self) -> None:
        self.frame = self.frame.drop(index=5)
        self.frame.to_csv(self.path, index=False)
        with self.assertRaisesRegex(ValueError, "test does not contain every class"):
            load_manifest(self.path)

    def test_b3_transform_and_import_contract(self) -> None:
        image = Image.new("RGB", (500, 400), color=(100, 150, 200))
        tensor = build_transform("test", 300)(image)
        self.assertEqual(tuple(tensor.shape), (3, 300, 300))
        self.assertTrue(callable(predict_top_k))
        self.assertTrue(callable(BreedPredictor.predict_image))

    def test_fractional_labels_and_escaping_paths_are_rejected(self) -> None:
        self.frame["class_id"] = self.frame["class_id"].astype(float)
        self.frame.loc[0, "class_id"] = 1.9
        self.frame.to_csv(self.path, index=False)
        with self.assertRaisesRegex(ValueError, "integers"):
            load_manifest(self.path)
        self.frame.loc[0, "class_id"] = 1
        self.frame.loc[0, "archive_member"] = "../outside.jpg"
        self.frame.to_csv(self.path, index=False)
        with self.assertRaisesRegex(ValueError, "inside image-root"):
            load_manifest(self.path)

    def test_different_manifest_is_rejected_before_inference(self) -> None:
        self.frame.to_csv(self.path, index=False)
        with self.assertRaisesRegex(ValueError, "different split manifest"):
            verify_manifest_identity("unused.pth", {"manifest_sha256": "wrong"}, self.path)

    def test_phone_exif_orientation_is_applied_before_prediction(self) -> None:
        image = Image.new("RGB", (50, 30), "red")
        image.paste("blue", (0, 0, 25, 30))
        image.getexif()[274] = 6
        predictor = BreedPredictor.__new__(BreedPredictor)
        predictor.device = torch.device("cpu")
        predictor.class_names = ["a", "b", "c"]
        predictor.model_name = predictor.model_version = predictor.dataset_version = "test"
        predictor.model_sha256 = "test-hash"
        predictor.transform = build_transform("test", 224)
        predictor.model = Mock(return_value=torch.tensor([[1.0, 2.0, 3.0]]))
        predictor.predict_image(image)
        actual = predictor.model.call_args.args[0]
        expected = predictor.transform(ImageOps.exif_transpose(image).convert("RGB")).unsqueeze(0)
        self.assertTrue(torch.equal(actual, expected))

    def test_uncertainty_policy_flags_low_or_ambiguous_predictions(self) -> None:
        low = assess_uncertainty(0.60, 0.10)
        self.assertTrue(low["is_uncertain"])
        self.assertEqual(low["reason_codes"], ["low_top1_confidence"])
        close = assess_uncertainty(0.80, 0.65)
        self.assertTrue(close["is_uncertain"])
        self.assertEqual(close["reason_codes"], ["small_top2_margin"])
        confident = assess_uncertainty(0.80, 0.20)
        self.assertFalse(confident["is_uncertain"])
        self.assertFalse(confident["requires_human_review"])

    def test_real_prediction_contract_includes_uncertainty_assessment(self) -> None:
        predictor = BreedPredictor.__new__(BreedPredictor)
        predictor.device = torch.device("cpu")
        predictor.class_names = ["a", "b", "c"]
        predictor.model_name = predictor.model_version = predictor.dataset_version = "test"
        predictor.model_sha256 = "test-hash"
        predictor.transform = build_transform("test", 224)
        predictor.model = Mock(return_value=torch.tensor([[0.0, 0.0, 0.0]]))
        result = predictor.predict_image(Image.new("RGB", (20, 20)), top_k=3)
        self.assertEqual(result["assessment"]["status"], "uncertain")
        self.assertEqual(result["assessment"]["display_label"], "Possibly mixed breed / uncertain")


if __name__ == "__main__":
    unittest.main()
