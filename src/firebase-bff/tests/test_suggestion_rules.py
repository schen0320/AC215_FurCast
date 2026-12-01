"""Rule-generated suggestions: conditions, system close, snooze and staff transitions."""
import io
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

import suggestion_rules as rules
from app import build_app
from domain import today
from test_api import MemoryStore, fixture_prediction

STAMP = "2026-12-01T00:00:00Z"
FULL_INPUT = {"species": "Dog", "ageDaysApprox": 400, "intakeType": "Stray", "intakeCondition": "Normal",
              "sexAtIntake": "Unknown", "breedAtIntake": "Pug", "colorAtIntake": "Black"}


def scored(photo_id, score):
    return {"photoId": photo_id, "photoScore": {"status": "ok", "displayScore": score}}


def record(**change):
    animal = {"name": "Toby", "photos": [scored("a", 50)], "coverPhotoId": "a",
              "description": {"text": "Adopt Toby."}, "predictionInput": dict(FULL_INPUT),
              "predictions": {"breed": {"assessment": {"requiresHumanReview": False}}}, "suggestions": []}
    animal.update(change)
    return animal


def open_rules(animal):
    return sorted(s["sourceInfo"]["ruleId"] for s in animal["suggestions"] if s["status"] == "open")


class RuleTests(unittest.TestCase):
    def test_complete_record_has_no_rule_suggestions(self):
        animal = record()
        rules.evaluate(animal, STAMP)
        self.assertEqual(animal["suggestions"], [])

    def test_each_condition(self):
        cases = {
            "no_photo_v1": {"photos": [], "coverPhotoId": None},
            "cover_not_highest_v1": {"photos": [scored("a", 40), scored("b", 80)]},
            "no_description_v1": {"description": {"text": "  "}},
            "confirm_breed_v1": {"predictions": {"breed": {"assessment": {"requiresHumanReview": True}}}},
            "missing_model_inputs_v1": {"predictionInput": {**FULL_INPUT, "intakeType": None,
                                                            "colorAtIntake": "__MISSING__"}},
        }
        for rule_id, change in cases.items():
            with self.subTest(rule_id):
                animal = record(**change)
                rules.evaluate(animal, STAMP)
                self.assertEqual(open_rules(animal), [rule_id])
                item = animal["suggestions"][0]
                self.assertEqual(item["id"], f"rule-{rule_id}-1")
                self.assertEqual((item["resolvedBy"], item["createdAt"]), (None, STAMP))
        animal = record(**cases["missing_model_inputs_v1"])
        rules.evaluate(animal, STAMP)
        self.assertIn("(intake type, color)", animal["suggestions"][0]["message"])

    def test_unknown_sex_and_single_scored_photo_do_not_fire(self):
        animal = record(photos=[scored("a", 40), {"photoId": "b", "photoScore": {"status": "model_error"}}])
        rules.evaluate(animal, STAMP)
        self.assertEqual(animal["suggestions"], [])

    def test_confirmed_breed_does_not_fire(self):
        animal = record(predictions={"breed": {"assessment": {"requiresHumanReview": True}}}, breedConfirmed=True)
        rules.evaluate(animal, STAMP)
        self.assertEqual(animal["suggestions"], [])

    def test_condition_clearing_closes_by_system_and_reappearing_adds_a_new_one(self):
        animal = record(description={"text": ""})
        rules.evaluate(animal, STAMP)
        rules.evaluate(animal, STAMP)  # idempotent
        self.assertEqual(len(animal["suggestions"]), 1)
        animal["description"]["text"] = "Adopt Toby."
        rules.evaluate(animal, STAMP)
        self.assertEqual((animal["suggestions"][0]["status"], animal["suggestions"][0]["resolvedBy"]),
                         ("done", "system"))
        animal["description"]["text"] = ""
        rules.evaluate(animal, STAMP)
        self.assertEqual([s["id"] for s in animal["suggestions"]],
                         ["rule-no_description_v1-1", "rule-no_description_v1-2"])

    def test_snooze_holds_until_condition_clears(self):
        animal = record(description={"text": ""}, ruleSnoozed=["no_description_v1"])
        rules.evaluate(animal, STAMP)
        self.assertEqual(animal["suggestions"], [])
        animal["description"]["text"] = "Adopt Toby."
        rules.evaluate(animal, STAMP)
        self.assertEqual(animal["ruleSnoozed"], [])

    def test_public_strips_bookkeeping(self):
        animal = rules.public(record(breedConfirmed=True, ruleSnoozed=[], completionLogs={}))
        for name in rules.INTERNAL_FIELDS:
            self.assertNotIn(name, animal)


def uncertain_breed(request):
    if request.url.path.endswith("/breed"):
        return httpx.Response(200, json={
            "predictions": [{"breed": "pug", "probability": .41}],
            "assessment": {"status": "uncertain", "is_uncertain": True, "requires_human_review": True},
            "dataset_version": "fixture", "model_version": "fixture"})
    return fixture_prediction(request)


class RuleApiTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        env = patch.dict(os.environ, {"FURCAST_MEDIA_SIGNING_KEY": "a" * 64, "FURCAST_GATEWAY_URL": "http://gateway"})
        env.start()
        self.addCleanup(env.stop)
        self.client = self.enterContext(TestClient(build_app(lambda: self.store, httpx.MockTransport(uncertain_breed))))
        self.staff = {"Authorization": "Bearer operator"}

    def publish(self, description="", values=None):
        key = self.client.post("/api/v1/intakes", headers=self.staff).json()["intakeId"]
        buf = io.BytesIO()
        Image.new("RGB", (20, 20)).save(buf, "PNG")
        photo = self.client.post(f"/api/v1/intakes/{key}/photos", headers=self.staff,
                                 files=[("files", ("a.png", buf.getvalue(), "image/png"))]).json()["photos"][0]
        payload = {"intakeId": key, "submittedAt": STAMP, "ai": {}, "edits": [],
                   "final": {"coverPhotoId": photo["photoId"], "intakeDate": today().isoformat(),
                             "predictionInput": values or {"species": "Dog"}, "isMixed": False,
                             "profile": {"name": "Toby"}, "description": description, "descriptionSource": "staff"}}
        response = self.client.post(f"/api/v1/intakes/{key}/publish", headers=self.staff, json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return key, response.json()

    def suggestions(self, key):
        return {s["sourceInfo"].get("ruleId"): s
                for s in self.client.get(f"/api/v1/animals/{key}", headers=self.staff).json()["suggestions"]}

    def change(self, key, sid, status):
        return self.client.patch(f"/api/v1/animals/{key}/suggestions/{sid}", headers=self.staff, json={"status": status})

    def test_publish_generates_rules_and_hides_bookkeeping(self):
        key, animal = self.publish()
        self.assertEqual(open_rules(animal), ["confirm_breed_v1", "missing_model_inputs_v1", "no_description_v1"])
        for name in rules.INTERNAL_FIELDS:
            self.assertNotIn(name, animal)
        self.assertEqual(self.client.get("/api/v1/animals", headers=self.staff).json()["openSuggestionCount"], 3)

    def test_edit_closes_rule_by_system_and_system_closed_cannot_change(self):
        key, _ = self.publish()
        sid = self.suggestions(key)["no_description_v1"]["id"]
        saved = self.client.patch(f"/api/v1/animals/{key}", headers=self.staff,
                                  json={"description": {"text": "Adopt Toby."}})
        self.assertEqual(saved.status_code, 200, saved.text)
        closed = self.suggestions(key)["no_description_v1"]
        self.assertEqual((closed["status"], closed["resolvedBy"]), ("done", "system"))
        conflict = self.change(key, sid, "open")
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["suggestion"]["id"], sid)

    def test_dismissed_rule_is_not_recreated_and_cannot_change(self):
        key, _ = self.publish()
        sid = self.suggestions(key)["no_description_v1"]["id"]
        response = self.change(key, sid, "dismissed")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNotNone(response.json()["actionLog"])
        self.client.patch(f"/api/v1/animals/{key}", headers=self.staff, json={"name": "Toby"})
        items = self.client.get(f"/api/v1/animals/{key}", headers=self.staff).json()["suggestions"]
        self.assertEqual(sum(s["sourceInfo"].get("ruleId") == "no_description_v1" for s in items), 1)
        self.assertEqual(self.change(key, sid, "open").status_code, 409)
        self.assertEqual(self.change(key, sid, "done").status_code, 409)

    def test_confirm_breed_done_then_unchecked_reverts(self):
        key, _ = self.publish()
        sid = self.suggestions(key)["confirm_breed_v1"]["id"]
        done = self.change(key, sid, "done")
        self.assertEqual(done.status_code, 200, done.text)
        log_id = done.json()["actionLog"]["id"]
        history = self.client.get(f"/api/v1/animals/{key}", headers=self.staff).json()["actionHistory"]
        self.assertIn(log_id, [x["id"] for x in history])
        reopened = self.change(key, sid, "open")
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertIsNone(reopened.json()["actionLog"])
        animal = self.client.get(f"/api/v1/animals/{key}", headers=self.staff).json()
        self.assertNotIn(log_id, [x["id"] for x in animal["actionHistory"]])
        self.assertEqual([s["status"] for s in animal["suggestions"]
                          if s["sourceInfo"].get("ruleId") == "confirm_breed_v1"], ["open"])

    def test_staff_breed_edit_confirms_breed(self):
        key, _ = self.publish()
        response = self.client.patch(f"/api/v1/animals/{key}", headers=self.staff,
                                     json={"predictionInput": {"breedAtIntake": "Pug"}})
        self.assertEqual(response.status_code, 200, response.text)
        item = self.suggestions(key)["confirm_breed_v1"]
        self.assertEqual((item["status"], item["resolvedBy"]), ("done", "system"))

    def test_record_saved_before_rules_gets_stable_ids_on_read_and_write(self):
        key, _ = self.publish(description="Adopt Toby.", values=dict(FULL_INPUT))
        stored = self.store.documents["animals", key]
        stored["description"]["text"], stored["suggestions"] = "", []
        for name in rules.INTERNAL_FIELDS:
            stored.pop(name, None)
        first = self.suggestions(key)["no_description_v1"]
        self.assertEqual(first, self.suggestions(key)["no_description_v1"])
        response = self.change(key, first["id"], "done")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["suggestion"]["id"], first["id"])


if __name__ == "__main__":
    unittest.main()
