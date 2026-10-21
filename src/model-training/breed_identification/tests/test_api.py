"""HTTP contract checks without loading the large model."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from breed_identification import REPOSITORY_ROOT
from breed_identification.api import app


class FakePredictor:
    model_version = "test-model"
    model_sha256 = "test-hash"

    def __init__(self, checkpoint_path):
        self.checkpoint_path = checkpoint_path

    def predict_image(self, image, top_k=3):
        return {
            "model_name": "efficientnet_b3",
            "model_version": self.model_version,
            "dataset_version": "test",
            "assessment": {
                "status": "candidate",
                "is_uncertain": False,
                "requires_human_review": False,
                "display_label": None,
            },
            "predictions": [{"breed": "pug", "probability": 0.9}],
        }


class ApiTests(unittest.TestCase):
    def test_upload_and_errors(self) -> None:
        png = io.BytesIO()
        Image.new("RGB", (10, 10)).save(png, format="PNG")
        with patch("breed_identification.api.BreedPredictor", FakePredictor):
            with TestClient(app) as client:
                page = client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertEqual(
                    page.content,
                    (REPOSITORY_ROOT / "src" / "frontend-app" / "breed-identification.html").read_bytes(),
                )
                self.assertIn("fetch('/predict-breed'", page.text)
                self.assertEqual(client.get("/health").json()["model_version"], "test-model")
                good = client.post(
                    "/predict-breed",
                    files={"file": ("pet.png", png.getvalue(), "image/png")},
                )
                self.assertEqual(good.status_code, 200)
                self.assertEqual(good.json()["predictions"][0]["breed"], "pug")
                self.assertFalse(good.json()["assessment"]["is_uncertain"])
                bad = client.post(
                    "/predict-breed",
                    files={"file": ("pet.jpg", b"invalid", "image/jpeg")},
                )
                self.assertEqual(bad.status_code, 400)
                wrong_type = client.post(
                    "/predict-breed",
                    files={"file": ("pet.txt", b"text", "text/plain")},
                )
                self.assertEqual(wrong_type.status_code, 415)
                oversized = client.post(
                    "/predict-breed",
                    files={"file": ("large.jpg", b"x" * (8 * 1024 * 1024 + 1), "image/jpeg")},
                )
                self.assertEqual(oversized.status_code, 413)
                disguised = io.BytesIO()
                Image.new("RGB", (10, 10)).save(disguised, format="GIF")
                self.assertEqual(client.post("/predict-breed", files={
                    "file": ("pretend.jpg", disguised.getvalue(), "image/jpeg")
                }).status_code, 415)


if __name__ == "__main__":
    unittest.main()
