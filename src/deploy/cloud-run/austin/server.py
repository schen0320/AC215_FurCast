"""Temporary HTTP adapter around FurCast's Austin model interface."""

import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from los_cox_deploy.prediction_schema import PredictionInput
from pydantic import ValidationError

from artifacts import load_model_pair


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


def main():
    from los_cox_deploy.scripts.predict_sample import predict_animals

    logging.basicConfig(level=logging.INFO)
    directory = Path(__file__).resolve().parent
    preprocessor, model = load_model_pair(directory.parents[3])

    def predict(record):
        (result,) = predict_animals([record], preprocessor, model)
        return result

    sample = PredictionInput.model_validate_json((directory / "sample_request.json").read_text(encoding="utf-8"))
    predict(sample)
    port = int(os.environ.get("PORT", "8080"))
    with ThreadingHTTPServer(("0.0.0.0", port), make_handler(predict)) as server:
        LOG.info("startup model=austin-m1 sample_prediction=passed port=%d", port)
        server.serve_forever()


if __name__ == "__main__":
    main()
