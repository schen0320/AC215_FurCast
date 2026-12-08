import unittest

from backfill_photo_scores import backfill
from domain import photo_score
from store import ApiError
from test_api import MemoryStore


class Store(MemoryStore):
    def photo(self, key):
        # Like FirebaseStore: a missing image is a 404 ApiError
        if key not in self.images:
            raise ApiError(404, "PHOTO_NOT_FOUND", "Photo not found.")
        return self.images[key]

RESULT = {"pawpularity_prediction_raw": 60.0, "display_score_1_100": 60, "meaning": "fixture"}


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.store.images = {"a": (b"a", "image/png"), "b": (b"b", "image/png")}
        self.store.create("animals", "x", {
            "id": "x", "revision": 3, "coverPhotoId": "a",
            "photos": [{"photoId": "a", "photoScore": photo_score("a", RESULT)},
                       {"photoId": "b", "photoScore": photo_score("b")},
                       {"photoId": "gone", "photoScore": photo_score("gone")}],
            "predictions": {"photoScore": photo_score("a", RESULT)},
        })

    def test_dry_run_writes_nothing(self):
        counts = backfill([self.store], lambda data, mime: RESULT)
        self.assertEqual((counts["animals"], counts["photos"], counts["fixed"]), (1, 2, 0))
        self.assertEqual(self.store.get("animals", "x")["photos"][1]["photoScore"]["status"], "model_error")

    def test_apply_rates_unscored_photos_and_keeps_revision(self):
        calls = []
        counts = backfill([self.store], lambda data, mime: calls.append(data) or RESULT, apply=True)
        saved = self.store.get("animals", "x")
        self.assertEqual(calls, [b"b"])  # the cover is already rated; "gone" has no image
        self.assertEqual([p["photoScore"]["status"] for p in saved["photos"]], ["ok", "ok", "model_error"])
        self.assertEqual((counts["fixed"], counts["failed"]), (1, 1))
        self.assertEqual(saved["revision"], 3)


if __name__ == "__main__":
    unittest.main()
