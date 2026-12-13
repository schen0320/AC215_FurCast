"""Serve the Austin Cox remaining-stay and LightGBM adoption predictions."""

import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from los_cox_deploy.prediction_schema import PredictionInput, PredictionOutput
from pydantic import ValidationError

from artifacts import load_adoption_model, load_model_pair


LOG = logging.getLogger("furcast.austin")
MAX_BODY = 64 * 1024
PREDICTION_FIELDS = {
    "/predict": None,
    "/predict/adoption": ("episode_id", "days_in_shelter", "horizon_days", "p_adopt_next30"),
    "/predict/remaining-stay": ("episode_id", "days_in_shelter", "remaining_stay"),
}


def make_handler(predict):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(15)
            super().setup()

        def send_json(self, status, payload):
            body = json.dumps(payload, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code="-", size="-"):
            route = self.path if self.path == "/health" or self.path in PREDICTION_FIELDS else "unknown"
            LOG.info("request route=%s status=%s", route, code)

        def do_GET(self):
            if self.path == "/health":
                return self.send_json(200, {"status": "ready"})
            return self.send_json(404, {"error": "not found"})

        def do_POST(self):
            if self.path not in PREDICTION_FIELDS:
                return self.send_json(404, {"error": "not found"})
            if self.headers.get_content_type() != "application/json":
                return self.send_json(415, {"error": "Content-Type must be application/json"})
            if self.headers.get("Content-Length") is None:
                return self.send_json(411, {"error": "Content-Length required"})
            try:
                size = int(self.headers["Content-Length"])
                if size > MAX_BODY:
                    return self.send_json(413, {"error": "request too large"})
                if size <= 0:
                    return self.send_json(400, {"error": "expected a JSON object"})
                body = self.rfile.read(size)
                if len(body) != size:
                    return self.send_json(400, {"error": "incomplete request body"})
                payload = json.loads(body)
            except (ValueError, RecursionError):
                return self.send_json(400, {"error": "invalid JSON or Content-Length"})
            except TimeoutError:
                return self.send_json(408, {"error": "request body timed out"})
            if not isinstance(payload, dict):
                return self.send_json(400, {"error": "expected a JSON object"})

            try:
                record = PredictionInput.model_validate(payload)
            except ValidationError as exc:
                fields = [".".join(map(str, error["loc"])) for error in exc.errors(include_input=False)]
                return self.send_json(422, {"error": "invalid prediction input", "fields": fields})

            try:
                result = predict(record).model_dump(mode="json")
                fields = PREDICTION_FIELDS[self.path]
                if fields is not None:
                    result = {field: result[field] for field in fields}
            except Exception as exc:
                LOG.error("prediction failed error_type=%s", type(exc).__name__)
                return self.send_json(500, {"error": "prediction failed"})
            return self.send_json(200, result)

    return Handler


def make_predictor(cox_pair, adoption_pair):
    import numpy as np
    import pandas as pd
    from scipy import sparse

    from los_cox.data import Split
    from los_cox_data.furcast_data import AAC_FEATURES
    from los_cox_deploy.scripts.predict_sample import predict_animals

    adoption_preprocessor, adoption_model = adoption_pair

    def predict(record):
        (cox_result,) = predict_animals([record], *cox_pair)
        raw = pd.DataFrame([record.model_dump()]).loc[:, AAC_FEATURES]
        raw = raw.where(raw.notna(), np.nan)
        features = adoption_preprocessor.transform(raw)
        if sparse.issparse(features):
            features = features.toarray()
        split = Split(np.asarray(features, dtype=float), pd.DataFrame(index=raw.index), raw)
        (probability,) = adoption_model.predict_adopt_prob(split, record.days_in_shelter, 30)
        return PredictionOutput(
            episode_id=record.episode_id,
            days_in_shelter=record.days_in_shelter,
            p_adopt_next30=probability,
            remaining_stay=cox_result.remaining_stay,
        )

    return predict


def main():
    logging.basicConfig(level=logging.INFO)
    directory = Path(__file__).resolve().parent
    predict = make_predictor(load_model_pair(directory.parents[3]), load_adoption_model())

    sample = PredictionInput.model_validate_json((directory / "sample_request.json").read_text(encoding="utf-8"))
    predict(sample)
    port = int(os.environ.get("PORT", "8080"))
    with ThreadingHTTPServer(("0.0.0.0", port), make_handler(predict)) as server:
        LOG.info("startup adoption_model=lgbm remaining_stay_model=cox_cs sample_prediction=passed port=%d", port)
        server.serve_forever()


if __name__ == "__main__":
    main()
