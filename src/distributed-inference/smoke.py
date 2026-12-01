"""Run the four production contracts against a ready deployment."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx

REPO = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Gateway URL")
    parser.add_argument("image", type=Path, help="A representative JPEG or PNG photo")
    args = parser.parse_args()
    mime = "image/png" if args.image.suffix.lower() == ".png" else "image/jpeg"
    photo = args.image.read_bytes()
    austin = json.loads((REPO / "src/deploy/cloud-run/austin/sample_request.json").read_text())

    def upload():
        return {"files": {"file": (args.image.name, photo, mime)}}

    with httpx.Client(base_url=args.url, timeout=140, trust_env=False) as client:
        readiness = client.get("/api/ready")
        readiness.raise_for_status()
        print(json.dumps({"readiness": readiness.json()}))
        for model, request, fields in [
            ("breed", upload(), {"model_sha256", "assessment", "predictions"}),
            ("pawpularity", upload(), {"pawpularity_prediction_raw", "display_score_1_100", "meaning"}),
            ("adoption-speed", {"json": {"split": "validation", "row": 0}},
             {"split", "matrix_row", "p_slow", "threshold", "predicted_slow"}),
            ("austin", {"json": austin}, {"episode_id", "horizon_days", "p_adopt_next30", "remaining_stay"}),
        ]:
            started = perf_counter()
            response = client.post(f"/api/predict/{model}", **request)
            duration = round((perf_counter() - started) * 1000, 2)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not fields <= payload.keys():
                raise ValueError(f"Unexpected {model} response contract")
            if model == "breed" and len(payload["predictions"]) != 3:
                raise ValueError("Expected three Breed candidates")
            print(json.dumps({"model": model, "latency_ms": duration,
                              "request_id": response.headers["x-request-id"], "prediction": payload}))


if __name__ == "__main__":
    main()
