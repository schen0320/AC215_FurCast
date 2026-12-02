"""Unit coverage for service startup, artifact integrity, and gateway error mapping."""

import hashlib
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from furcast_serving.artifacts import materialize
from furcast_serving.gateway import SERVICES, create_app as gateway
from furcast_serving.service import create_app as backend
from prediction_schema import PredictionInput

REPO = Path(__file__).resolve().parents[3]
AUSTIN_SAMPLE = json.loads((REPO / "src/deploy/cloud-run/austin/sample_request.json").read_text())


def austin_output(episode_id, **extra):
    return {"episode_id": episode_id, "days_in_shelter": 14, "horizon_days": 30, "p_adopt_next30": 0.6,
            "remaining_stay": {"statistic": "median", "endpoint": "any_exit", "estimated_days": 14,
                               "exceeds_prediction_window": False, "lower_bound_days": None}, **extra}


class ModelTests(unittest.TestCase):
    def test_startup_failure_reserves_health_but_not_readiness(self):
        def fail():
            raise OSError("sensitive internal path")

        with TestClient(backend("breed", fail)) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            result = client.get("/ready")
            self.assertEqual((result.status_code, result.json()), (503, {"status": "unavailable"}))

    def test_model_loaded_once_and_internal_errors_sanitized(self):
        loads = []

        def load():
            loads.append(True)
            def predict(body):
                if body.episode_id == "fails":
                    raise RuntimeError("internal path")
                return austin_output(body.episode_id)
            return predict

        with TestClient(backend("austin", load)) as client:
            for _ in range(20):
                if client.get("/ready").status_code == 200:
                    break
                time.sleep(0.01)
            for _ in range(2):
                response = client.post("/predict", json=AUSTIN_SAMPLE)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["episode_id"], AUSTIN_SAMPLE["episode_id"])
            failing = client.post("/predict", json={**AUSTIN_SAMPLE, "episode_id": "fails"})
            self.assertEqual(failing.json(), {"detail": "Prediction failed"})
        self.assertEqual(loads, [True])


class GatewayTests(unittest.TestCase):
    def test_routes_to_prepared_backend_and_maps_bad_responses(self):
        app = gateway(dict.fromkeys(SERVICES, "http://internal.test"))
        with TestClient(app) as client:
            expected = austin_output(AUSTIN_SAMPLE["episode_id"])
            upstream = httpx.Response(200, json=expected)
            with patch.object(app.state.client, "post", return_value=upstream) as forward:
                response = client.post("/api/predict/austin", json=AUSTIN_SAMPLE)
                self.assertEqual(response.json(), expected)
                self.assertEqual(forward.await_args.args, ("http://internal.test/predict",))
                self.assertEqual(forward.await_args.kwargs["json"],
                                 PredictionInput.model_validate(AUSTIN_SAMPLE).model_dump())

            for upstream, expected in [
                (httpx.Response(422, json={"detail": "private backend settings"}), 422),
                (httpx.Response(500, content=b"private backend settings"), 502),
                (httpx.Response(200, json=[1]), 502),
                (httpx.Response(200, content=b'{"score":NaN}'), 502),
            ]:
                with patch.object(app.state.client, "post", return_value=upstream):
                    response = client.post("/api/predict/austin", json=AUSTIN_SAMPLE)
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("private", response.text)


class ArtifactTests(unittest.TestCase):
    def test_verified_download_and_no_corrupt_file_replacement(self):
        good = b"model fixture"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "FURCAST_ARTIFACT_BUCKET": "test-bucket",
            "FURCAST_ARTIFACT_PREFIX": "distributed/release",
            "FURCAST_ARTIFACT_DIR": tmp,
            "FURCAST_ARTIFACT_SHA256": json.dumps({"best_model.pth": hashlib.sha256(good).hexdigest()}),
        }):
            token = b'{"access_token":"example"}'
            with patch("furcast_serving.artifacts.urlopen", side_effect=[io.BytesIO(token), io.BytesIO(good)]) as get:
                root = materialize("breed")
            self.assertEqual((root / "best_model.pth").read_bytes(), good)
            self.assertIn("distributed%2Frelease%2Fbreed%2Fbest_model.pth", get.call_args.args[0].full_url)
            with patch("furcast_serving.artifacts.urlopen", side_effect=[io.BytesIO(token)]) as get:
                materialize("breed")
            self.assertEqual(get.call_count, 1)
            (root / "best_model.pth").write_bytes(b"old")
            with patch("furcast_serving.artifacts.urlopen", side_effect=[io.BytesIO(token), io.BytesIO(b"bad")]):
                with self.assertRaises(ValueError):
                    materialize("breed")
            self.assertEqual(list(root.iterdir()), [Path(tmp) / "best_model.pth"])
            self.assertEqual((root / "best_model.pth").read_bytes(), b"old")


class AdapterTests(unittest.TestCase):
    def test_breed_adapter_reuses_checkpoint_and_requests_three_candidates(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import Mock

        from PIL import Image

        from furcast_serving.predictors import load_breed

        factory = Mock()
        module = SimpleNamespace(BreedPredictor=factory)
        with patch.dict(sys.modules, {"breed_identification.predict": module}):
            predict = load_breed(Path("/models"))
        factory.assert_called_once_with(Path("/models/best_model.pth"))
        photo = io.BytesIO()
        Image.new("RGB", (4, 4)).save(photo, format="PNG")
        predict(photo.getvalue())
        _, kwargs = factory.return_value.predict_image.call_args
        self.assertEqual(kwargs, {"top_k": 3})
