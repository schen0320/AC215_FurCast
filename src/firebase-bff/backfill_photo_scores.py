"""One-off operator job: rate photos that were published without a Pawpularity score.

Before the publish fix, only the cover photo was rated at publish time, so every other
photo of an animal was stored with status "model_error". This job re-rates those photos
through the inference gateway and writes the scores back.

Dry run by default; pass --apply to write. Run it where the BFF runs, e.g.
    docker compose -f compose.firebase.yaml run --rm firebase-bff python backfill_photo_scores.py
"""
import argparse
import logging
import os

import httpx

from domain import photo_score
from store import ApiError, FirebaseStore

MAX_RECORDS = 500
LOG = logging.getLogger("furcast.backfill")


def needs_score(item):
    return (item.get("photoScore") or {}).get("status") != "ok"


def gateway_predict(client):
    def predict(data, mime):
        try:
            response = client.post("/api/predict/pawpularity", files={"file": ("photo", data, mime)})
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            return None
    return predict


def backfill(stores, predict, apply=False):
    """Rate unscored photos in every scope. Returns counts of what was (or would be) done."""
    counts = {"animals": 0, "photos": 0, "fixed": 0, "failed": 0}
    for store in stores:
        for animal in store.list("animals", MAX_RECORDS):
            pending = [p["photoId"] for p in animal.get("photos", []) if needs_score(p)]
            if not pending:
                continue
            counts["animals"] += 1
            counts["photos"] += len(pending)
            if not apply:
                LOG.info("Would rate %d photo(s) of animal %s", len(pending), animal["id"])
                continue
            scores = {}
            for key in pending:
                try:
                    data, mime = store.photo(key)
                except ApiError:
                    result = None  # the image is gone from storage
                else:
                    result = predict(data, mime)
                if result:
                    scores[key] = photo_score(key, result)
                else:
                    counts["failed"] += 1
            if not scores:
                continue

            def commit(current, scores=scores):
                # Merge by photo ID inside the transaction; keep the revision so staff edits
                # in progress do not conflict (same approach as the daily Austin refresh).
                if current is None:
                    return current
                for item in current.get("photos", []):
                    if item["photoId"] in scores and needs_score(item):
                        item["photoScore"] = scores[item["photoId"]]
                cover = current.get("coverPhotoId")
                predictions = current.get("predictions") or {}
                if cover in scores and needs_score(predictions):
                    predictions["photoScore"] = scores[cover]
                return current

            store.mutate("animals", animal["id"], commit)
            counts["fixed"] += len(scores)
            LOG.info("Rated %d photo(s) of animal %s", len(scores), animal["id"])
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="write the scores (default: dry run)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    with httpx.Client(base_url=os.environ["FURCAST_GATEWAY_URL"], trust_env=False,
                      timeout=httpx.Timeout(85, connect=3)) as client:
        counts = backfill(FirebaseStore().scopes(), gateway_predict(client), apply=args.apply)
    mode = "Applied" if args.apply else "Dry run"
    print(f"{mode}: {counts['animals']} animal(s), {counts['photos']} unscored photo(s), "
          f"{counts['fixed']} rated, {counts['failed']} failed")


if __name__ == "__main__":
    main()
