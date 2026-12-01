import copy
import io
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app import build_app
from domain import today
from store import ApiError, FirebaseStore


class MemoryStore:
    def __init__(self):
        self.documents = {}
        self.images = {}

    def staff(self, token):
        if token == "invalid":
            raise ApiError(401, "UNAUTHORIZED", "Invalid token.")
        if token == "ordinary":
            raise ApiError(403, "UNAUTHORIZED", "Staff access required.")
        return {"uid": token, "name": token, "role": "Staff"}

    def create(self, collection, key, record):
        self.documents[collection, key] = copy.deepcopy(record)

    def get(self, collection, key):
        return copy.deepcopy(self.documents.get((collection, key)))

    def list(self, collection, limit):
        return [copy.deepcopy(value) for (group, _), value in self.documents.items() if group == collection][:limit]

    def mutate(self, collection, key, change):
        result = change(self.get(collection, key))
        self.create(collection, key, result)
        return result

    def publish(self, key, revision, animal, edits, stamp):
        assert revision == self.get("intakes", key)["revision"]
        self.create("animals", key, animal)
        self.mutate("intakes", key, lambda old: {**old, "status": "published", "edits": edits, "publishedAt": stamp})

    def add_photo(self, key, data, mime):
        self.images[key] = (data, mime)

    def remove_photo(self, key):
        self.images.pop(key, None)

    def photo(self, key):
        return self.images[key]


def fixture_prediction(request):
    route = request.url.path
    if route.endswith("/breed"):
        return httpx.Response(200, json={
            "predictions": [{"breed": "pug", "probability": .91}],
            "assessment": {"status": "candidate", "is_uncertain": False},
            "dataset_version": "fixture", "model_version": "fixture",
        })
    if route.endswith("/pawpularity"):
        return httpx.Response(200, json={"pawpularity_prediction_raw": 73.5, "display_score_1_100": 74,
                                         "meaning": "fixture"})
    return httpx.Response(200, json={"p_adopt_next30": .42, "horizon_days": 30,
                                     "remaining_stay": {"estimated_days": 11,
                                                        "exceeds_prediction_window": False,
                                                        "lower_bound_days": None}})


class BffTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        env = patch.dict(os.environ, {"FURCAST_MEDIA_SIGNING_KEY": "a" * 64,
                                      "FURCAST_GATEWAY_URL": "http://gateway"})
        env.start()
        self.addCleanup(env.stop)
        client = TestClient(build_app(lambda: self.store, httpx.MockTransport(fixture_prediction)))
        self.client = self.enterContext(client)
        self.staff = {"Authorization": "Bearer operator"}

    def test_authorization_and_intake_visibility(self):
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/animals").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/animals", headers={"Authorization": "Bearer ordinary"}).status_code, 403)
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        path = f"/api/v1/intakes/{key}/photos"
        self.assertEqual(self.client.get(path, headers={"Authorization": "Bearer colleague"}).status_code, 404)
        self.assertEqual(self.client.get(path, headers=self.staff).json(), {"photos": []})

    def test_gcs_bucket_can_use_separate_project(self):
        with (
            patch.dict(os.environ, {"FURCAST_FIREBASE_PROJECT_ID": "identity-project",
                                    "FURCAST_GCS_PROJECT_ID": "photo-project",
                                    "FURCAST_GCS_BUCKET": "furcast-private-photos"}),
            patch("store.firebase_admin.initialize_app") as init,
            patch("store.firestore.client") as firestore,
            patch("store.storage.Client") as gcs,
        ):
            store = FirebaseStore()
        init.assert_called_once_with(options={"projectId": "identity-project"})
        firestore.assert_called_once_with(init.return_value)
        gcs.assert_called_once_with(project="photo-project")
        gcs.return_value.bucket.assert_called_once_with("furcast-private-photos")
        self.assertIs(store.bucket, gcs.return_value.bucket.return_value)

    def test_real_id_token_verification_boundary(self):
        store = FirebaseStore.__new__(FirebaseStore)
        store.app = None
        with patch("store.auth.verify_id_token", return_value={"uid": "user", "email_verified": True, "staff": True,
                                                                "email": "user@example.org"}) as verify:
            self.assertEqual(store.staff("token")["uid"], "user")
            verify.assert_called_once_with("token", app=None, check_revoked=True)
        for claims in ({"staff": True}, {"email_verified": True}):
            with patch("store.auth.verify_id_token", return_value=claims):
                with self.assertRaises(ApiError) as e:
                    store.staff("token")
                self.assertEqual(e.exception.status, 403)

    def test_photo_store_models_and_publish(self):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        intake = f"/api/v1/intakes/{key}"
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        files = [("files", ("test.png", buf.getvalue(), "image/png"))]
        upload = self.client.post(intake + "/photos", headers=self.staff, files=files)
        self.assertEqual(upload.status_code, 201, upload.text)
        photo = upload.json()["photos"][0]
        url, photo_id = photo["url"], photo["photoId"]
        self.assertEqual(self.client.get(url).content, buf.getvalue())
        self.assertEqual(self.client.get(url.split("?")[0] + "?expires=1&sig=bad").status_code, 404)
        score = self.client.post(intake + "/photos/rate", headers=self.staff, json={}).json()
        self.assertEqual(score["ratings"][photo_id]["displayScore"], 74)
        breed = self.client.post(intake + "/estimate", headers=self.staff, json={"coverPhotoId": photo_id}).json()
        self.assertEqual(breed["breedModel"]["predictions"][0]["breed"], "pug")
        payload = {"intakeId": key, "submittedAt": "2026-11-30T00:00:00Z", "ai": {}, "edits": [],
                   "final": {"coverPhotoId": photo_id, "intakeDate": today().isoformat(),
                             "predictionInput": {"species": "Dog", "ageDaysApprox": 370},
                             "isMixed": False, "profile": {"name": "Toby"}, "description": "Adopt Toby.",
                             "descriptionSource": "staff"}}
        result = self.client.post(intake + "/publish", headers=self.staff, json=payload)
        self.assertEqual(result.status_code, 201, result.text)
        animal = result.json()
        self.assertEqual(animal["predictions"]["adoption30d"]["pAdoptNext30"], .42)
        self.assertEqual(animal["ageGroup"], "Adult")
        self.assertEqual(self.client.post(intake + "/publish", headers=self.staff, json=payload).status_code, 409)
        row = self.client.get("/api/v1/animals", headers=self.staff).json()["items"][0]
        self.assertEqual(row["name"], "Toby")
        self.assertNotIn("revision", animal)

    def test_shelter_persists(self):
        args = {"headers": self.staff}
        saved = self.client.put("/api/v1/shelter", json={"name": "FurCast"}, **args)
        self.assertEqual(saved.status_code, 200)
        fetched = self.client.get("/api/v1/shelter", **args)
        self.assertEqual(fetched.json()["name"], "FurCast")
