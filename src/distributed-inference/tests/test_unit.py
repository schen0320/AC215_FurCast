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
                if body.row > 0:
                    raise RuntimeError("internal path")
                return {"split": body.split, "matrix_row": body.row, "p_slow": 0.5,
                        "threshold": 0.5, "predicted_slow": 1}
            return predict

        with TestClient(backend("adoption-speed", load)) as client:
            for _ in range(20):
                if client.get("/ready").status_code == 200:
                    break
                time.sleep(0.01)
            for _ in range(2):
                response = client.post("/predict", json={"row": 0})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["matrix_row"], 0)
            self.assertEqual(client.post("/predict", json={"row": 1}).json(), {"detail": "Prediction failed"})
        self.assertEqual(loads, [True])


class GatewayTests(unittest.TestCase):
    def test_routes_to_prepared_backend_and_maps_bad_responses(self):
        app = gateway(dict.fromkeys(SERVICES, "http://internal.test"))
        with TestClient(app) as client:
            upstream = httpx.Response(200, json={
                "split": "validation", "matrix_row": 3, "p_slow": 0.75, "threshold": 0.5, "predicted_slow": 1,
                "private_debug": "discarded",
            })
            with patch.object(app.state.client, "post", return_value=upstream) as forward:
                response = client.post("/api/predict/adoption-speed", json={"row": 3})
                self.assertEqual(response.json(), {k: v for k, v in upstream.json().items() if k != "private_debug"})
                self.assertEqual(forward.await_args.args, ("http://internal.test/predict",))
                self.assertEqual(forward.await_args.kwargs["json"], {"split": "validation", "row": 3})

            for upstream, expected in [
                (httpx.Response(422, json={"detail": "private backend settings"}), 422),
                (httpx.Response(500, content=b"private backend settings"), 502),
                (httpx.Response(200, json=[1]), 502),
                (httpx.Response(200, content=b'{"score":NaN}'), 502),
            ]:
                with patch.object(app.state.client, "post", return_value=upstream):
                    response = client.post("/api/predict/adoption-speed", json={"row": 3})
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
    def test_adoption_preloads_served_splits_and_reuses_model(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import Mock

        from app import AdoptionRequest
        from furcast_serving.predictors import load_adoption
        from furcast_serving.service import InvalidRow

        class BadRow(ValueError):
            pass

        factory = Mock()
        module = SimpleNamespace(PreparedPredictor=factory, InvalidPreparedRow=BadRow)
        with patch.dict(sys.modules, {"adoption_prediction.predict": module}):
            root = Path("/prepared")
            predict = load_adoption(root)
        factory.assert_called_once_with(root / "baseline_model.joblib", root)
        self.assertEqual([call.args for call in factory.return_value.load_split.call_args_list],
                         [("train",), ("validation",)])
        predict(AdoptionRequest(row=2))
        factory.return_value.predict.assert_called_once_with("validation", 2)
        factory.return_value.predict.side_effect = BadRow()
        with self.assertRaises(InvalidRow):
            predict(AdoptionRequest(row=1000))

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
