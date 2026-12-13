import hashlib
import json
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import Mock, patch

from los_cox_deploy.prediction_schema import PredictionInput, PredictionOutput

from artifacts import fetch_dvc_file, read_adoption_model
from server import make_handler, make_predictor


class APITest(unittest.TestCase):
    def setUp(self):
        self.predict = Mock(side_effect=lambda record: PredictionOutput(
            episode_id=record.episode_id,
            days_in_shelter=record.days_in_shelter,
            p_adopt_next30=0.5,
            remaining_stay={
                "estimated_days": 20,
                "exceeds_prediction_window": False,
                "lower_bound_days": None,
            },
        ))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.predict))
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.sample = Path(__file__).with_name("sample_request.json").read_text(encoding="utf-8")

    def request(self, method, path, body=None, content_type="application/json"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body, {"Content-Type": content_type})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_health_and_prediction_use_the_repository_schema(self):
        self.assertEqual(self.request("GET", "/health"), (200, {"status": "ready"}))
        status, data = self.request("POST", "/predict", self.sample)
        self.assertEqual(status, 200)
        result = PredictionOutput.model_validate(data)
        self.assertEqual(result.episode_id, "furcast-cloud-run-smoke")
        self.assertEqual(self.predict.call_args.args[0].days_in_shelter, 14)

    def test_bad_inputs_are_rejected_before_inference(self):
        self.assertEqual(self.request("POST", "/predict", "{")[0], 400)
        self.assertEqual(self.request("POST", "/predict", "[]")[0], 400)
        self.assertEqual(self.request("POST", "/predict", "{}", "text/plain")[0], 415)
        self.assertEqual(self.request("POST", "/predict", " " * 65537)[0], 413)
        payload = json.loads(self.sample)
        payload["days_in_shelter"] = 61
        status, response = self.request("POST", "/predict", json.dumps(payload))
        self.assertEqual((status, response["fields"]), (422, ["days_in_shelter"]))
        self.predict.assert_not_called()

    def test_separate_endpoints_return_only_the_requested_output(self):
        _, combined = self.request("POST", "/predict", self.sample)
        for path, fields in (
            ("/predict/adoption", {"episode_id", "days_in_shelter", "horizon_days", "p_adopt_next30"}),
            ("/predict/remaining-stay", {"episode_id", "days_in_shelter", "remaining_stay"}),
        ):
            with self.subTest(path=path):
                status, data = self.request("POST", path, self.sample)
                self.assertEqual(status, 200)
                self.assertEqual(data, {key: combined[key] for key in fields})
                self.assertEqual(self.request("POST", path, "{}")[0], 422)

    def test_remaining_stay_preserves_beyond_window_lower_bound(self):
        self.predict.side_effect = lambda record: PredictionOutput(
            episode_id=record.episode_id, days_in_shelter=record.days_in_shelter,
            p_adopt_next30=0.1,
            remaining_stay={"estimated_days": None, "exceeds_prediction_window": True,
                            "lower_bound_days": 76},
        )
        status, data = self.request("POST", "/predict/remaining-stay", self.sample)
        self.assertEqual(status, 200)
        self.assertIsNone(data["remaining_stay"]["estimated_days"])
        self.assertEqual(data["remaining_stay"]["lower_bound_days"], 76)

    def test_internal_prediction_failure_returns_generic_error(self):
        self.predict.side_effect = RuntimeError("private error detail")
        self.assertEqual(self.request("POST", "/predict", self.sample), (500, {"error": "prediction failed"}))


class DVCTest(unittest.TestCase):
    def test_fetches_only_the_named_object_and_checks_its_hash(self):
        data = b"synthetic model artifact"
        oid = hashlib.md5(data).hexdigest()
        manifest_id = "0127ecb3def369c472a67fbe4652d610.dir"
        manifest = Mock()
        manifest.download_as_bytes.return_value = json.dumps([
            {"relpath": "models/M1.joblib", "md5": oid},
            {"relpath": "unrelated.txt", "md5": "0" * 32},
        ]).encode()
        model = Mock()
        model.download_to_filename.side_effect = lambda filename, **_: Path(filename).write_bytes(data)
        bucket = Mock()
        objects = {
            f"austin-los/files/md5/{manifest_id[:2]}/{manifest_id[2:]}": manifest,
            f"austin-los/files/md5/{oid[:2]}/{oid[2:]}": model,
        }
        bucket.blob.side_effect = objects.__getitem__
        with TemporaryDirectory() as directory:
            pointer = Path(directory) / "product_v1.dvc"
            pointer.write_text(f"outs:\n- md5: {manifest_id}\n", encoding="utf-8")
            destination = Path(directory) / "model.joblib"
            fetch_dvc_file(bucket, "austin-los", pointer, "models/M1.joblib", destination)
            self.assertEqual(destination.read_bytes(), data)
            self.assertEqual(bucket.blob.call_count, 2)

            model.download_to_filename.side_effect = lambda filename, **_: Path(filename).write_bytes(b"bad data")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                fetch_dvc_file(bucket, "austin-los", pointer, "models/M1.joblib", destination)


class DualModelTest(unittest.TestCase):
    def test_lightgbm_probability_and_cox_stay_use_their_own_inputs(self):
        import numpy as np
        from scipy.sparse import csr_matrix

        from los_cox.landmark import landmark_features

        sample = Path(__file__).with_name("sample_request.json").read_text(encoding="utf-8")
        request = PredictionInput.model_validate_json(sample)
        cox_result = PredictionOutput(
            episode_id=request.episode_id,
            days_in_shelter=request.days_in_shelter,
            p_adopt_next30=0.2,
            remaining_stay={"estimated_days": 47, "exceeds_prediction_window": False, "lower_bound_days": None},
        )
        cox_pair = (Mock(), Mock())
        adoption_preprocessor = Mock()
        adoption_preprocessor.transform.return_value = csr_matrix(np.ones((1, 90)))

        def adoption_probability(split, day, horizon):
            self.assertEqual((day, horizon), (14, 30))
            features = landmark_features(split, day)
            self.assertEqual(features.shape, (1, 92))
            np.testing.assert_array_equal(features[0, -2:], [14, 744])
            return np.array([0.65])

        model = Mock(predict_adopt_prob=Mock(side_effect=adoption_probability))
        with patch("los_cox_deploy.scripts.predict_sample.predict_animals", return_value=[cox_result]) as predict_cox:
            predict = make_predictor(cox_pair, (adoption_preprocessor, model))
            result = predict(request)
            predict_cox.assert_called_once_with([request], *cox_pair)
        self.assertEqual(result.p_adopt_next30, 0.65)
        self.assertEqual(result.remaining_stay, cox_result.remaining_stay)

    def test_lightgbm_loader_rejects_a_mismatched_preprocessor(self):
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            (directory / "schema.json").write_text(json.dumps({"preprocessor": {"sha256": "0" * 64}}))
            (directory / "preprocessor.joblib").write_bytes(b"wrong preprocessor")
            with self.assertRaisesRegex(ValueError, "preprocessor checksum mismatch"):
                read_adoption_model(directory)


if __name__ == "__main__":
    unittest.main()
