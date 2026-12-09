import copy
import io
import os
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app import build_app
from domain import seconds_until, today
from store import ApiError, FirebaseStore


class MemoryStore:
    def __init__(self):
        self.documents = {}
        self.images = {}
        self.workspaces = {}
        self.invited_members = {}
        self.invitations = {}

    def staff(self, token, selected=None):
        if token == "invalid":
            raise ApiError(401, "UNAUTHORIZED", "Invalid token.")
        if token == "ordinary":
            raise ApiError(403, "UNAUTHORIZED", "Staff access required.")
        if token.startswith("owner-"):
            if token not in self.workspaces:
                raise ApiError(403, "WORKSPACE_REQUIRED", "Workspace required.")
            workspace, name = self.workspaces[token]
            return {"uid": token, "name": token, "role": "Owner", "workspaceId": token, "organizationName": name}
        if token.startswith("member-"):
            workspace = self.invited_members.get(token)
            if not workspace or selected and selected != workspace:
                raise ApiError(403, "WORKSPACE_REQUIRED", "Workspace required.")
            return {"uid": token, "name": token, "role": "Staff", "workspaceId": workspace}
        return {"uid": token, "name": token, "role": "Staff"}

    def register(self, token, name):
        if token.startswith("owner-"):
            self.workspaces.setdefault(token, (MemoryStore(), name))

    def scoped(self, key):
        return self.workspaces[key][0]

    def scopes(self):
        return [self, *(store for store, _ in self.workspaces.values())]

    def invite(self, workspace, email):
        code = "a" * 32
        self.invitations[workspace, code] = email
        return {"code": code, "expiresAt": 1}

    def accept_invite(self, token, workspace, code):
        if self.invitations.get((workspace, code)) != f"{token}@example.org":
            raise ApiError(404, "INVITE_UNAVAILABLE", "Email differs.")
        self.invited_members[token] = workspace

    def members(self, workspace):
        return [{"uid": uid, "email": f"{uid}@example.org", "role": "Staff"}
                for uid, key in self.invited_members.items() if key == workspace]

    def remove_member(self, workspace, uid):
        if self.invited_members.get(uid) == workspace:
            self.invited_members.pop(uid)

    def create(self, collection, key, record):
        self.documents[collection, key] = copy.deepcopy(record)

    def get(self, collection, key):
        return copy.deepcopy(self.documents.get((collection, key)))

    def list(self, collection, limit):
        return [copy.deepcopy(value) for (group, _), value in self.documents.items() if group == collection][:limit]

    def list_drafts(self, limit):
        return [record for (group, _), record in self.documents.items()
                if group == "intakes" and record["status"] == "draft"][:limit]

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
            # Same shape as breed_identification/predict.py assess_uncertainty
            "assessment": {"status": "candidate", "is_uncertain": False, "requires_human_review": False,
                           "display_label": None, "reason_codes": [], "top1_probability": .91,
                           "top1_margin": .91, "policy": {"version": "breed-uncertainty-v1",
                                                          "min_top1_probability": .65,
                                                          "min_top1_margin": .2}},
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
                                      "FURCAST_GATEWAY_URL": "http://gateway",
                                      "FURCAST_PREDICTION_REFRESH": "off"})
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
        gcs.assert_called_once_with(
            project="photo-project", client_options={"quota_project_id": "photo-project"}
        )
        gcs.return_value.bucket.assert_called_once_with("furcast-private-photos")
        self.assertIs(store.bucket, gcs.return_value.bucket.return_value)

    def test_real_id_token_verification_boundary(self):
        store = FirebaseStore.__new__(FirebaseStore)
        store.app = None
        with patch("store.auth.verify_id_token", return_value={"uid": "user", "email_verified": True, "staff": True,
                                                                "email": "user@example.org"}) as verify:
            self.assertEqual(store.staff("token")["uid"], "user")
            verify.assert_called_once_with("token", app=None, check_revoked=True, clock_skew_seconds=10)
        for claims in ({"staff": True}, {"email_verified": True}):
            with patch("store.auth.verify_id_token", return_value=claims):
                with self.assertRaises(ApiError) as e:
                    store.staff("token")
                self.assertEqual(e.exception.status, 403)

    def test_rejected_id_token_is_redacted_from_logs(self):
        store = FirebaseStore.__new__(FirebaseStore)
        store.app = None
        token = "malformed-test-token"
        with (
            patch("store.auth.verify_id_token", side_effect=ValueError(f"Invalid token: {token}")),
            self.assertLogs("uvicorn.error", level="WARNING") as logs,
            self.assertRaises(ApiError) as error,
        ):
            store.verified_account(token)
        self.assertEqual(error.exception.status, 401)
        self.assertEqual(logs.output, ["WARNING:uvicorn.error:ID token rejected: ValueError"])

    def test_photo_store_models_and_publish(self):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        intake = f"/api/v1/intakes/{key}"
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        files = [("files", ("test.png", buf.getvalue(), "image/png")),
                 ("files", ("second.png", buf.getvalue(), "image/png"))]
        upload = self.client.post(intake + "/photos", headers=self.staff, files=files)
        self.assertEqual(upload.status_code, 201, upload.text)
        photo = upload.json()["photos"][0]
        url, photo_id = photo["url"], photo["photoId"]
        self.assertEqual(self.client.get(url).content, buf.getvalue())
        self.assertEqual(self.client.get(url.split("?")[0] + "?expires=1&sig=bad").status_code, 404)
        score = self.client.post(intake + "/photos/rate", headers=self.staff, json={}).json()
        self.assertEqual(score["ratings"][photo_id]["displayScore"], 74)
        # Ratings are kept on the draft, so a reopened draft shows them
        listed = self.client.get(intake + "/photos", headers=self.staff).json()["photos"]
        self.assertEqual([p["photoScore"]["displayScore"] for p in listed], [74, 74])
        breed = self.client.post(intake + "/estimate", headers=self.staff, json={"coverPhotoId": photo_id}).json()
        self.assertEqual(breed["breedModel"]["predictions"][0]["breed"], "pug")
        # The estimate is kept on the draft and reused at publish (same computedAt = no new model call)
        stored = self.store.get("intakes", key)["estimate"]["breedModel"]
        self.assertEqual(stored["photoId"], photo_id)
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
        self.assertEqual(animal["predictions"]["breed"]["sourceInfo"]["computedAt"], stored["sourceInfo"]["computedAt"])
        # Every photo keeps a rating, not only the cover
        self.assertEqual([p["photoScore"]["status"] for p in animal["photos"]], ["ok", "ok"])
        self.assertEqual(self.client.post(intake + "/publish", headers=self.staff, json=payload).status_code, 409)
        row = self.client.get("/api/v1/animals", headers=self.staff).json()["items"][0]
        self.assertEqual(row["name"], "Toby")
        self.assertNotIn("revision", animal)

    def test_daily_refresh_recomputes_predictions_from_earlier_days(self):
        def publish(name, days_ago):
            key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
            payload = {"intakeId": key, "submittedAt": "2026-11-30T00:00:00Z", "ai": {}, "edits": [],
                       "final": {"coverPhotoId": None, "intakeDate": (today() - timedelta(days=days_ago)).isoformat(),
                                 "predictionInput": {"species": "Dog", "ageDaysApprox": 370},
                                 "isMixed": False, "profile": {"name": name}, "description": "",
                                 "descriptionSource": "staff"}}
            response = self.client.post(f"/api/v1/intakes/{key}/publish", headers=self.staff, json=payload)
            self.assertEqual(response.status_code, 201, response.text)
            return key

        recent, old = publish("Toby", 3), publish("Rex", 61)
        exited = publish("Gone", 2)
        self.client.patch(f"/api/v1/animals/{exited}", headers=self.staff,
                          json={"status": "exited", "exitReason": "adopted"})

        def age_record(key):
            # Pretend the stored predictions were computed yesterday
            record = self.store.get("animals", key)
            record["predictions"]["computedForDate"] = (today() - timedelta(days=1)).isoformat()
            record["predictions"]["daysInShelter"] -= 1
            self.store.create("animals", key, record)
            return record["revision"]

        revision = age_record(recent)
        age_record(exited)
        stale = self.client.get(f"/api/v1/animals/{recent}", headers=self.staff).json()["predictions"]
        self.assertEqual(stale["adoption30d"]["status"], "not_available")

        self.assertEqual(self.client.app.state.refresh_predictions(), 1)
        saved = self.store.get("animals", recent)
        self.assertEqual(saved["revision"], revision)  # no conflict with edits in progress
        shown = self.client.get(f"/api/v1/animals/{recent}", headers=self.staff).json()["predictions"]
        self.assertEqual((shown["computedForDate"], shown["daysInShelter"]), (today().isoformat(), 3))
        self.assertEqual(shown["adoption30d"]["pAdoptNext30"], .42)
        outside = self.client.get(f"/api/v1/animals/{old}", headers=self.staff).json()["predictions"]
        self.assertEqual(outside["adoption30d"]["status"], "outside_model_window")
        self.assertEqual(self.client.app.state.refresh_predictions(), 0)

    def publish_simple(self, name, days_ago=0, description=""):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        payload = {"intakeId": key, "submittedAt": "2026-11-30T00:00:00Z", "ai": {}, "edits": [],
                   "final": {"coverPhotoId": None, "intakeDate": (today() - timedelta(days=days_ago)).isoformat(),
                             "predictionInput": {"species": "Dog", "ageDaysApprox": 370},
                             "isMixed": False, "profile": {"name": name}, "description": description,
                             "descriptionSource": "staff"}}
        response = self.client.post(f"/api/v1/intakes/{key}/publish", headers=self.staff, json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return key

    def test_hold_keeps_animal_in_care_but_not_available(self):
        args = {"headers": self.staff}
        key = self.publish_simple("Milo", days_ago=2)
        self.publish_simple("Nala")
        url = f"/api/v1/animals/{key}"
        held = self.client.patch(url, json={"hold": {"reason": "medical", "note": " Recovering "}}, **args).json()
        self.assertEqual(held["status"], "in_care")
        self.assertEqual({k: held["hold"][k] for k in ("reason", "note", "since")},
                         {"reason": "medical", "note": "Recovering", "since": today().isoformat()})
        self.assertEqual(held["predictions"]["adoption30d"]["status"], "ok")  # still predicted
        summary = self.client.get("/api/v1/dashboard/summary", **args).json()
        self.assertEqual((summary["availableForAdoption"], summary["onHold"]), (1, 1))
        row = next(r for r in self.client.get("/api/v1/animals", **args).json()["items"] if r["id"] == key)
        self.assertEqual(row["hold"]["reason"], "medical")
        bad = self.client.patch(url, json={"hold": {"reason": "vacation"}}, **args)
        self.assertEqual(bad.json()["error"]["fields"], ["hold.reason"])
        self.assertFalse(any(s["status"] == "open" for s in held["suggestions"]))  # no promotion work on hold
        note = self.client.post(f"{url}/suggestions", json={"message": "Recheck with the vet"}, **args).json()
        renamed = self.client.patch(url, json={"name": "Milo B"}, **args).json()  # later edits keep staff notes
        self.assertEqual([s["status"] for s in renamed["suggestions"] if s["id"] == note["suggestion"]["id"]], ["open"])
        released = self.client.patch(url, json={"hold": None}, **args).json()
        self.assertIsNone(released["hold"])
        self.assertTrue(any(s["status"] == "open" for s in released["suggestions"]))

    def test_exit_records_reason_and_closes_the_record(self):
        args = {"headers": self.staff}
        key = self.publish_simple("Bella", days_ago=5)  # no photo or description: open suggestions
        url = f"/api/v1/animals/{key}"
        self.client.patch(url, json={"hold": {"reason": "foster"}}, **args)
        for body in ({"status": "exited"}, {"exitReason": "adopted"},
                     {"exitDate": today().isoformat()}, {"status": "exited", "exitReason": "sold"}):
            self.assertEqual(self.client.patch(url, json=body, **args).status_code, 422, body)
        exit_day = (today() - timedelta(days=1)).isoformat()
        left = self.client.patch(url, json={"status": "exited", "exitReason": "adopted", "exitDate": exit_day},
                                 **args).json()
        self.assertEqual((left["status"], left["exitReason"], left["exitDate"], left["daysInShelter"]),
                         ("exited", "adopted", exit_day, 4))
        self.assertIsNone(left["hold"])
        self.assertEqual(left["predictions"]["adoption30d"]["status"], "not_available")
        self.assertFalse(any(s["status"] == "open" for s in left["suggestions"]))
        self.assertEqual(self.client.patch(url, json={"name": "B"}, **args).status_code, 409)
        listed = self.client.get("/api/v1/animals", params={"status": "exited"}, **args).json()
        self.assertEqual([(r["id"], r["exitReason"]) for r in listed["items"]], [(key, "adopted")])
        self.assertEqual(listed["openSuggestionCount"], 0)
        self.assertEqual(self.client.get("/api/v1/animals", **args).json()["total"], 0)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary", **args).json()["availableForAdoption"], 0)

    def test_exit_can_be_changed_or_reverted(self):
        args = {"headers": self.staff}
        key = self.publish_simple("Bella", days_ago=5)
        url = f"/api/v1/animals/{key}"
        note = self.client.post(f"{url}/suggestions", json={"message": "Call the foster"}, **args).json()["suggestion"]
        self.client.patch(url, json={"status": "exited", "exitReason": "adopted"}, **args)
        # Correct the outcome: only status/exitReason/exitDate are accepted on an exited animal
        day = (today() - timedelta(days=2)).isoformat()
        fixed = self.client.patch(url, json={"status": "exited", "exitReason": "transferred", "exitDate": day},
                                  **args).json()
        self.assertEqual((fixed["status"], fixed["exitReason"], fixed["exitDate"], fixed["daysInShelter"]),
                         ("exited", "transferred", day, 3))
        for body in ({"status": "exited"}, {"status": "in_care", "exitReason": "adopted"},
                     {"status": "in_care", "exitDate": day}):
            self.assertEqual(self.client.patch(url, json=body, **args).status_code, 422, body)
        self.assertEqual(self.client.patch(url, json={"status": "exited", "exitReason": "adopted", "name": "B"},
                                           **args).status_code, 409)
        # Revert: back in care, predicted again, staff notes closed by the exit reopen
        back = self.client.patch(url, json={"status": "in_care"}, **args).json()
        self.assertEqual((back["status"], back["exitReason"], back["exitDate"], back["daysInShelter"]),
                         ("in_care", None, None, 5))
        self.assertEqual(back["predictions"]["adoption30d"]["status"], "ok")
        self.assertEqual([s["status"] for s in back["suggestions"] if s["id"] == note["id"]], ["open"])
        self.assertTrue(any(s["status"] == "open" and s["sourceInfo"].get("ruleId") for s in back["suggestions"]))
        self.assertEqual(self.client.get("/api/v1/animals", **args).json()["total"], 1)

    def test_records_saved_before_exit_reasons_still_render(self):
        key = self.publish_simple("Old")
        record = self.store.get("animals", key)
        record.pop("exitReason")
        record.pop("hold")
        self.store.create("animals", key, record)
        shown = self.client.get(f"/api/v1/animals/{key}", headers=self.staff).json()
        self.assertEqual((shown["exitReason"], shown["hold"]), (None, None))

    def test_refresh_schedule_uses_shelter_local_time(self):
        chicago = ZoneInfo("America/Chicago")
        self.assertEqual(seconds_until(0, 5, datetime(2026, 12, 2, 23, 0, tzinfo=chicago)), 65 * 60)
        self.assertEqual(seconds_until(0, 5, datetime(2026, 12, 2, 0, 10, tzinfo=chicago)), 86100)
        # The night clocks go forward (2026-03-08) still runs at 00:05 local time
        self.assertEqual(seconds_until(0, 5, datetime(2026, 3, 7, 12, 0, tzinfo=chicago)), (12 * 60 + 5) * 60)

    def test_removing_the_estimated_photo_drops_the_stored_estimate(self):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        intake = f"/api/v1/intakes/{key}"
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        files = [("files", (name, buf.getvalue(), "image/png")) for name in ("a.png", "b.png")]
        first, second = (p["photoId"] for p in
                         self.client.post(intake + "/photos", headers=self.staff, files=files).json()["photos"])
        self.client.post(intake + "/estimate", headers=self.staff, json={"coverPhotoId": first})
        self.client.delete(f"{intake}/photos/{second}", headers=self.staff)
        self.assertIn("estimate", self.store.get("intakes", key))  # another photo: kept
        self.client.delete(f"{intake}/photos/{first}", headers=self.staff)
        self.assertNotIn("estimate", self.store.get("intakes", key))

    def test_delete_animal_photo_moves_cover(self):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        intake = f"/api/v1/intakes/{key}"
        files = []
        for name in ("a.png", "b.png"):
            buf = io.BytesIO()
            Image.new("RGB", (20, 20)).save(buf, "PNG")
            files.append(("files", (name, buf.getvalue(), "image/png")))
        first, second = [p["photoId"] for p in
                         self.client.post(intake + "/photos", headers=self.staff, files=files).json()["photos"]]
        payload = {"intakeId": key, "submittedAt": "2026-11-30T00:00:00Z", "ai": {}, "edits": [],
                   "final": {"coverPhotoId": first, "intakeDate": today().isoformat(),
                             "predictionInput": {"species": "Dog"}, "isMixed": False,
                             "profile": {"name": "Toby"}, "description": "", "descriptionSource": "staff"}}
        self.assertEqual(self.client.post(intake + "/publish", headers=self.staff, json=payload).status_code, 201)
        animal = f"/api/v1/animals/{key}"
        self.assertEqual(self.client.delete(f"{animal}/photos/missing", headers=self.staff).status_code, 404)
        removed = self.client.delete(f"{animal}/photos/{first}", headers=self.staff)
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(removed.json()["coverPhotoId"], second)
        saved = self.client.get(animal, headers=self.staff).json()
        self.assertEqual([p["photoId"] for p in saved["photos"]], [second])
        self.assertEqual(saved["coverPhotoId"], second)
        self.assertNotIn(first, self.store.images)
        self.assertIsNone(self.client.delete(f"{animal}/photos/{second}", headers=self.staff).json()["coverPhotoId"])
        self.assertIsNone(self.client.get(animal, headers=self.staff).json()["photoUrl"])
        # Uploading to an animal keeps its cover; only an animal without a cover gets the new photo
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        def upload():
            return self.client.post(f"{animal}/photo", headers=self.staff,
                                    files={"file": ("c.png", buf.getvalue(), "image/png")})

        new_cover = upload().json()["photoId"]
        self.assertEqual(self.client.get(animal, headers=self.staff).json()["coverPhotoId"], new_cover)
        extra = upload()
        self.assertEqual(extra.status_code, 200, extra.text)
        saved = self.client.get(animal, headers=self.staff).json()
        self.assertEqual(saved["coverPhotoId"], new_cover)
        self.assertEqual(len(saved["photos"]), 2)

    def test_shelter_persists(self):
        args = {"headers": self.staff}
        saved = self.client.put("/api/v1/shelter", json={"name": "FurCast"}, **args)
        self.assertEqual(saved.status_code, 200)
        fetched = self.client.get("/api/v1/shelter", **args)
        self.assertEqual(fetched.json()["name"], "FurCast")

    def test_validation_errors_list_invalid_fields(self):
        args = {"headers": self.staff}
        response = self.client.put("/api/v1/shelter", json={"name": "", "phone": "1" * 81}, **args)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"],
                         {"code": "VALIDATION_ERROR", "message": "Invalid request.", "fields": ["name", "phone"]})
        response = self.client.get("/api/v1/animals", params={"pageSize": "many"}, **args)
        self.assertEqual(response.json()["error"]["fields"], ["pageSize"])

    def test_registration_scopes_workspace_data_and_preserves_legacy_workspace(self):
        register = "/api/v1/auth/register"
        profile = "/api/v1/shelter"
        first = {"Authorization": "Bearer owner-first"}
        second = {"Authorization": "Bearer owner-second"}
        pending = self.client.get("/api/v1/auth/session", headers=first)
        self.assertEqual(pending.status_code, 403)
        self.assertEqual(pending.json()["error"]["code"], "WORKSPACE_REQUIRED")
        self.assertEqual(self.client.post(register, headers=first, json={"organizationName": "  "}).status_code, 422)
        for owner in (first, second):
            response = self.client.post(register, headers=owner, json={"organizationName": "Same Shelter"})
            self.assertEqual(response.status_code, 204)
            self.assertEqual(self.client.get(profile, headers=owner).json()["name"], "Same Shelter")
        self.assertEqual(self.client.post(register, headers=first, json={"organizationName": "Retry"}).status_code, 204)
        self.assertEqual(self.client.get(profile, headers=first).json()["name"], "Same Shelter")
        self.assertEqual(self.client.put(profile, headers=first, json={"name": "First Shelter"}).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/session", headers=first).json()["organizationName"], "First Shelter")
        self.assertEqual(self.client.get(profile, headers=second).json()["name"], "Same Shelter")
        self.assertIsNone(self.client.get(profile, headers=self.staff).json()["name"])
        self.client.post("/api/v1/intakes", headers=first)
        self.assertEqual(len(self.store.scoped("owner-first").list("intakes", 10)), 1)
        self.assertFalse(self.store.scoped("owner-second").list("intakes", 10))
        self.assertFalse(self.store.list("intakes", 10))

    def test_shared_draft_can_be_deleted(self):
        owner = {"Authorization": "Bearer owner-first"}
        self.client.post("/api/v1/auth/register", headers=owner, json={"organizationName": "Shelter"})
        path = "/api/v1/intakes"
        key = self.client.post(path, headers=owner).json()["intakeId"]
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        upload = self.client.post(f"{path}/{key}/photos", headers=owner,
                                  files=[("files", ("a.png", buf.getvalue(), "image/png"))])
        photo = upload.json()["photos"][0]["photoId"]
        scoped = self.store.scoped("owner-first")
        self.assertIn(photo, scoped.images)
        # Legacy staff accounts have no shared drafts
        self.assertEqual(self.client.delete(f"{path}/{key}", headers=self.staff).status_code, 404)
        self.assertEqual(self.client.delete(f"{path}/{key}", headers=owner).status_code, 204)
        self.assertEqual(self.client.get(path, headers=owner).json(), [])
        self.assertNotIn(photo, scoped.images)
        gone = self.client.get(f"{path}/{key}", headers=owner)
        self.assertEqual((gone.status_code, gone.json()["error"]["code"]), (404, "INTAKE_NOT_FOUND"))
        self.assertEqual(self.client.delete(f"{path}/{key}", headers=owner).status_code, 404)

    def test_invited_staff_shares_drafts_and_cannot_overwrite_newer_edits(self):
        owner = {"Authorization": "Bearer owner-first"}
        member = {"Authorization": "Bearer member-one", "X-FurCast-Workspace": "owner-first"}
        stranger = {"Authorization": "Bearer member-other"}
        self.client.post("/api/v1/auth/register", headers=owner, json={"organizationName": "Shared shelter"})
        invite = self.client.post("/api/v1/workspace/invitations", headers=owner, json={"email": "Member-One@example.org"})
        self.assertEqual(invite.status_code, 201, invite.text)
        link = {"workspaceId": invite.json()["workspaceId"], "code": invite.json()["code"]}
        accept = "/api/v1/auth/accept-invitation"
        self.assertEqual(self.client.post(accept, headers=stranger, json=link).status_code, 404)
        self.assertEqual(self.client.post(accept, headers=member, json=link).status_code, 204)
        self.assertEqual(self.client.get("/api/v1/workspace/members", headers=member).status_code, 403)
        path = "/api/v1/intakes"
        key = self.client.post(path, headers=owner).json()["intakeId"]
        draft = f"{path}/{key}"
        first_save = {"version": 0, "fields": {"profile": {"name": "River"}}}
        self.assertEqual(self.client.put(draft, headers=member, json=first_save).json(), {"version": 1})
        self.assertEqual(self.client.get(draft, headers=owner).json()["fields"]["profile"]["name"], "River")
        conflict = self.client.put(draft, headers=owner, json=first_save)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["error"]["code"], "VERSION_CONFLICT")
        self.assertEqual(self.client.get(path, headers=owner).json()[0]["updatedBy"], "member-one")
        profile = {"intakeId": key, "draftVersion": 1, "submittedAt": "2026-11-30T00:00:00Z", "ai": {}, "edits": [],
                   "final": {"coverPhotoId": None, "intakeDate": today().isoformat(), "predictionInput": {"species": "Dog"},
                             "isMixed": False, "profile": {"name": "River"}, "description": "", "descriptionSource": "staff"}}
        result = self.client.post(draft + "/publish", headers=owner, json=profile)
        self.assertEqual(result.status_code, 201, result.text)
        animal = f"/api/v1/animals/{key}"
        revision = self.client.get(animal, headers=member).json()["revision"]
        self.assertEqual(self.client.patch(animal, headers=member, json={"revision": revision, "name": "River II"}).status_code, 200)
        self.assertEqual(self.client.patch(animal, headers=owner, json={"revision": revision, "name": "Stale"}).status_code, 409)
        self.assertEqual(self.client.delete("/api/v1/workspace/members/member-one", headers=owner).status_code, 204)
        self.assertEqual(self.client.get(animal, headers=member).status_code, 403)
