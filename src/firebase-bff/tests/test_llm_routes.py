"""Exercise ordinary staff workflows, not live Firebase or Vertex."""
import os
import unittest
from datetime import timedelta
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import build_app
from domain import today
from test_api import MemoryStore, fixture_prediction


class LanguageRoutesTests(unittest.TestCase):
    facts = {"profile": {"name": "Buddy"}, "attributes": {"species": "Dog", "breedAtIntake": "Boxer"},
             "ageGroup": "Adult"}
    route = "/api/v1/intakes/description-draft"

    def setUp(self):
        self.store = MemoryStore()
        env = patch.dict(os.environ, {"FURCAST_MEDIA_SIGNING_KEY": "s" * 48, "FURCAST_GATEWAY_URL": "http://gateway",
                                      "FURCAST_LLM_ENABLED": "false"})
        env.start()
        self.addCleanup(env.stop)
        self.net_calls = []
        def gateway(request):
            self.net_calls.append(request.url.path)
            return fixture_prediction(request)
        self.client = self.enterContext(TestClient(build_app(lambda: self.store, httpx.MockTransport(gateway))))
        self.a = {"Authorization": "Bearer owner-one"}
        self.b = {"Authorization": "Bearer owner-two"}
        for actor in (self.a, self.b):
            self.assertEqual(self.client.post("/api/v1/auth/register", headers=actor,
                                              json={"organizationName": "Shelter"}).status_code, 204)

    def get_draft(self, actor):
        fake = {"source": "llm", "description": "Meet Buddy! Buddy is an adult dog."}
        with patch("llm_text.draft_description", return_value=fake):
            response = self.client.post(self.route, headers=actor, json=self.facts)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def publish(self, actor, text="Meet Buddy.", source="staff", proof=None, intake_id=None, version=0):
        key = intake_id or self.client.post("/api/v1/intakes", headers=actor).json()["intakeId"]
        final = {"description": text, "descriptionSource": source, "descriptionProof": proof,
                 "intakeDate": today().isoformat(), "isMixed": False,
                 "profile": {"name": "Buddy"}, "predictionInput": {"species": "Dog"}}
        response = self.client.post(f"/api/v1/intakes/{key}/publish", headers=actor, json={
            "intakeId": key, "draftVersion": version, "submittedAt": "2026-12-01T00:00:00Z",
            "ai": {}, "final": final, "edits": []})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_draft_endpoint_auth_schema_and_real_template_fallback(self):
        self.assertEqual(self.client.post(self.route, json=self.facts).status_code, 401)
        with patch("llm_text.draft_description") as writer:
            resp = self.client.post(self.route, headers=self.a, json={"profile": {"name": "Buddy", "behaviorNotes": "raw"}})
            self.assertEqual(resp.status_code, 422)
            writer.assert_not_called()
        value = self.client.post(self.route, headers=self.a, json=self.facts)
        self.assertEqual(value.status_code, 200, value.text)
        self.assertEqual(value.json()["source"], "template")
        self.assertNotIn("descriptionProof", value.json())
        self.assertIn("Buddy", value.json()["description"])

    def test_exact_text_and_workspace_provenance_on_publish_and_edit(self):
        generated = self.get_draft(self.a)
        text, proof = generated["description"], generated["descriptionProof"]
        a = self.publish(self.a, text, "llm", proof)
        self.assertEqual(a["description"]["sourceInfo"]["source"], "llm")
        self.assertNotIn("descriptionProof", a["description"])
        other = self.publish(self.b, text, "llm", proof)
        self.assertEqual(other["description"]["sourceInfo"]["source"], "staff")
        path = "/api/v1/animals/" + a["id"]
        updated = self.client.patch(path, headers=self.a, json={"revision": 0, "description": {
            "text": text + " Staff note.", "source": "llm", "descriptionProof": proof}})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["description"]["sourceInfo"]["source"], "staff")
        restored = self.client.patch(path, headers=self.a, json={"revision": 1, "description": {
            "text": text, "source": "llm", "descriptionProof": proof}})
        self.assertEqual(restored.json()["description"]["sourceInfo"]["source"], "llm")

    def test_shared_draft_keeps_anchor_and_supports_staff_edits(self):
        generated = self.get_draft(self.a)
        key = self.client.post("/api/v1/intakes", headers=self.a).json()["intakeId"]
        path = f"/api/v1/intakes/{key}"
        fields = {"profile": {"name": "Buddy"}, "description": "Edited by staff",
                  "templateDescription": generated["description"], "generatedDescriptionSource": "llm",
                  "descriptionProof": generated["descriptionProof"]}
        saved = self.client.put(path, headers=self.a, json={"version": 0, "fields": fields})
        self.assertEqual(saved.status_code, 200, saved.text)
        restored = self.client.get(path, headers=self.a).json()["fields"]
        self.assertEqual(restored["description"], "Edited by staff")
        self.assertEqual(restored["descriptionProof"], generated["descriptionProof"])
        altered = {**fields, "templateDescription": "Changed anchor"}
        self.assertEqual(self.client.put(path, headers=self.a, json={"version": 1, "fields": altered}).status_code, 422)
        self.assertEqual(self.client.get(path, headers=self.a).json()["version"], 1)

    def test_explain_reads_current_owned_snapshot_without_model_run_or_mutation(self):
        a = self.publish(self.a)
        key = a["id"]
        path = f"/api/v1/animals/{key}/explain-estimates"
        self.net_calls.clear()
        scoped = self.store.scoped("owner-one")
        before = scoped.get("animals", key)
        self.assertEqual(self.client.post(path).status_code, 401)
        with patch("llm_text.explain_predictions", return_value={"source": "llm", "explanation": "Test explanation."}) as writer:
            self.assertEqual(self.client.post(path, headers=self.b).status_code, 404)
            self.assertEqual(self.client.post(path, headers=self.a, json={"pAdoptNext30": 1}).status_code, 422)
            writer.assert_not_called()
            response = self.client.post(path, headers=self.a)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"source": "llm", "explanation": "Test explanation.", "animalRevision": 0,
                                           "daysInShelter": 0})
        self.assertEqual(writer.call_args.args[0]["predictions"]["adoption30d"]["pAdoptNext30"], .42)
        self.assertEqual(before, scoped.get("animals", key))
        self.assertFalse(self.net_calls)

    def test_stale_or_outside_model_window_never_explains_old_predictions(self):
        animal = self.publish(self.a)
        store = self.store.scoped("owner-one")
        old = store.get("animals", animal["id"])
        old["intakeDate"] = (today() - timedelta(days=65)).isoformat()
        store.create("animals", animal["id"], old)
        response = self.client.post(f"/api/v1/animals/{animal['id']}/explain-estimates", headers=self.a)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["daysInShelter"], 65)
        self.assertNotIn("42%", response.json()["explanation"])
        self.assertNotIn("11 days", response.json()["explanation"])
        self.assertEqual(response.json()["source"], "template")
