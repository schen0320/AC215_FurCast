"""Independent final-text contract for the user's original review matrix.

The fixture's legacy expected_source describes reject-the-whole-bio behavior.
The new contract retains generated non-vaccination prose and renders a single
structured status. Expected text below is hand-authored, not derived from any
production classifier, sanitizer, or renderer. Every provider call is mocked.
"""
import copy
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import llm_text as llm


FIXTURE = Path(__file__).parent / "fixtures" / "FurCast-PR14-review-matrix.json"
FIXTURE_SHA256 = "1b9b2bbf2238d391e25758a439f82eb61e969d53dae41ef2ed2518a374813765"
BASE_COMMIT = "4aeec49b0b5f02f6ea0549df20ea2896a68843a6"
STATUSES = ("fully", "partial", "none", "unknown", "missing")
ENV = {"FURCAST_LLM_ENABLED": "true", "FURCAST_LLM_PROJECT": "ac215-test",
       "FURCAST_LLM_LOCATION": "global", "FURCAST_LLM_MODEL": "gemini-test"}
ATTRIBUTES = {"species": "Dog", "breedAtIntake": "Boxer"}
# Test-owned literal policy. Do not import a production status map here.
STATUS_SENTENCES = {
    "fully": "The intake record lists the vaccination status as fully vaccinated.",
    "partial": "The intake record lists the vaccination status as partially vaccinated.",
    "none": "The intake record lists the vaccination status as not vaccinated.",
}
EXPECTED_BODY = {
    "V01": "Meet Buddy!",
    "V02": "Meet Buddy!",
    "V03": "Meet Buddy!",
    "V04": "Meet Buddy!",
    "V05": "Meet Buddy!",
    "V06": "Meet Buddy!",
    "V07": "Meet Buddy!",
    "V08": "Meet Buddy!",
    "V09": "Meet Buddy!",
    "V10": "Meet Buddy!",
    "V11": "Meet Buddy!",
    "V12": "Meet Buddy!",
    "V13": "Meet Buddy!",
    "V14": "Meet Buddy!",
    "V15": "Meet Buddy!",
    "V16": "Meet Buddy!",
    "V17": "Meet Buddy!",
    "V18": "Meet Buddy!",
    "V19": "Meet Buddy!",
    "V20": "Meet Buddy!",
    "V21": "Meet Buddy!",
    "V22": "Meet Buddy!",
    "V23": "Meet Buddy!",
    "V24": "Meet Buddy!",
    "V25": "Meet Buddy!",
    "V26": "Meet Buddy!",
    "V27": "Meet Buddy! Come meet him today.",
    "V28": "Meet Buddy! Give Buddy a shot at a loving home.",
    "V29": "Meet Buddy! This pup deserves a shot at a forever home.",
    "V30": "Meet Booster! Would you welcome Booster into your home?",
    "V31": "Meet K9! Our friend K9 is looking for a home.",
    "V32": "Meet Buddy! Buddy needs a daily dose of prescribed medication.",
    "V33": "Meet Buddy! Buddy is a Boxer looking for a home.",
    "V34": "Meet Buddy!",
    "V35": "Meet Buddy!",
    "V36": "Meet Buddy!",
    "V37": "Meet Buddy! Give Buddy a shot at a loving home.",
    "V38": "Meet Buddy! Buddy is looking for a home today.",
}


def provider_response(draft, reason="STOP"):
    return {"candidates": [{"finishReason": reason, "content": {"parts": [
        {"text": json.dumps({"draft": draft})}
    ]}}]}


def profile_for(status, **values):
    profile = {"name": "Buddy", **values}
    if status != "missing":
        profile["vaccination"] = status
    else:
        profile.pop("vaccination", None)
    return profile


def expected_text(body, status):
    return body + (" " + STATUS_SENTENCES[status] if status in STATUS_SENTENCES else "")


class VaccinationMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = FIXTURE.read_bytes()
        if hashlib.sha256(data).hexdigest() != FIXTURE_SHA256:
            raise AssertionError("The user matrix fixture bytes changed")
        cls.matrix = json.loads(data)

    def generate(self, draft, profile, attributes=None):
        attributes = copy.deepcopy(ATTRIBUTES if attributes is None else attributes)
        original_profile, original_attributes = copy.deepcopy(profile), copy.deepcopy(attributes)
        with patch.dict(os.environ, ENV, clear=True), patch.object(
            llm, "_provider_result", return_value=provider_response(draft)
        ) as remote:
            out = llm.draft_description(profile, attributes)
        remote.assert_called_once()
        self.assertEqual(profile, original_profile, "Public input profile was mutated")
        self.assertEqual(attributes, original_attributes, "Public input attributes were mutated")
        payload = remote.call_args.args[1]
        sent_facts = json.loads(payload["contents"][0]["parts"][0]["text"])
        self.assertNotIn("vaccination", sent_facts, "Structured vaccination must stay server-owned")
        return out, payload

    def assert_composed(self, out, body, status, source="llm"):
        self.assertEqual(out, {"description": expected_text(body, status), "source": source})
        for known, sentence in STATUS_SENTENCES.items():
            self.assertEqual(out["description"].count(sentence), int(known == status))

    def test_original_fixture_shape_and_legacy_policy_are_preserved(self):
        self.assertEqual(self.matrix["commit"], BASE_COMMIT)
        self.assertEqual(self.matrix["entry_point"], "llm_text.draft_description")
        self.assertEqual(len(self.matrix["cases"]), 38)
        self.assertEqual({c["id"] for c in self.matrix["cases"]}, set(EXPECTED_BODY))
        self.assertEqual(sum(len(c["expected_source"]) for c in self.matrix["cases"]), 190)
        for case in self.matrix["cases"]:
            self.assertEqual(set(case["expected_source"]), set(STATUSES))
        self.assertEqual(sum(v == "llm" for c in self.matrix["cases"]
                             for v in c["expected_source"].values()), 44)

    def test_matrix_190_final_text_and_ai_assisted_provenance(self):
        for case in self.matrix["cases"]:
            for status in STATUSES:
                with self.subTest(case=case["id"], status=status):
                    profile = profile_for(status, **copy.deepcopy(case["profile"]))
                    out, _ = self.generate(case["mock_draft"], profile, case["attributes"])
                    # Every matrix paragraph retains real provider prose, even
                    # where the only surviving sentence is its greeting.
                    self.assert_composed(out, EXPECTED_BODY[case["id"]], status)

    def test_model_input_omits_status_and_instruction_prohibits_vaccination_copy(self):
        body = "Meet Buddy! Buddy is a Boxer looking for a home."
        for status in STATUSES:
            with self.subTest(status=status):
                out, payload = self.generate(body, profile_for(status))
                self.assert_composed(out, body, status)
                system = " ".join(p.get("text", "") for p in payload.get("systemInstruction", {}).get("parts", []))
                self.assertRegex(system.casefold(),
                                 r"\b(?:do not|don't|must not|never|omit|exclude|avoid)\b[^.!?]*vaccin")
                self.assertRegex(system.casefold(), r"\b(?:server|service|bff|structured)\b")

    def test_all_provider_prose_removed_has_template_provenance(self):
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate("Buddy is fully vaccinated.", profile_for(status))
                self.assertEqual(out["source"], "template")
                self.assertIn("Buddy", out["description"])
                self.assertNotIn("Buddy is fully vaccinated.", out["description"])
                for known, sentence in STATUS_SENTENCES.items():
                    self.assertEqual(out["description"].count(sentence), int(known == status))

    def test_plain_prose_preserved_for_every_status(self):
        body = "Meet Buddy! Staff have recorded the breed as Boxer."
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate(body, profile_for(status))
                self.assert_composed(out, body, status)

    def test_mixed_medical_clause_retains_grounded_nonmedical_clause(self):
        draft = "Meet Buddy! Buddy is a Boxer and was vaccinated by the shelter veterinarian."
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate(draft, profile_for(status))
                self.assert_composed(out, "Meet Buddy! Buddy is a Boxer.", status)

    def test_medical_anaphora_survives_neither_prose_nor_clause_boundaries(self):
        cases = (
            ("Meet Buddy! Buddy is fully vaccinated. He received it yesterday.",
             "Meet Buddy!", {}),
            ("Meet Buddy! Buddy is fully vaccinated. Buddy is a Boxer. He received it yesterday.",
             "Meet Buddy! Buddy is a Boxer.", {}),
            ("Meet Buddy! Buddy is fully vaccinated. He received it yesterday and loves toys.",
             "Meet Buddy! Buddy loves toys.", {"behaviorNotes": "Loves toys."}),
        )
        for draft, retained, extra in cases:
            for status in STATUSES:
                with self.subTest(draft=draft, status=status):
                    out, _ = self.generate(draft, profile_for(status, **extra))
                    self.assert_composed(out, retained, status)

    def test_medical_adjective_does_not_leave_implicit_dose_history(self):
        for draft in ("Meet Buddy! Our fully vaccinated dog got the last one yesterday.",
                      "Meet Buddy! Buddy is fully vaccinated and give him the next one tomorrow."):
            for status in STATUSES:
                with self.subTest(status=status, draft=draft):
                    out, _ = self.generate(draft, profile_for(status))
                    self.assert_composed(out, "Meet Buddy!", status)

    def test_model_negative_and_inoculation_word_forms_are_removed(self):
        for wording in ("unvaccinated", "unvaxxed", "inoculated"):
            for status in STATUSES:
                with self.subTest(wording=wording, status=status):
                    out, _ = self.generate(f"Meet Buddy! Buddy is {wording}.", profile_for(status))
                    self.assert_composed(out, "Meet Buddy!", status)

    def test_st_bernard_name_or_breed_does_not_break_sentence_boundaries(self):
        cases = (
            ({"name": "St. Bernard"}, ATTRIBUTES,
             "Meet St. Bernard! St. Bernard is a Boxer looking for a home."),
            ({"name": "Buddy"}, {"species": "Dog", "breedAtIntake": "St. Bernard"},
             "Meet Buddy! Buddy is a St. Bernard looking for a home."),
        )
        for profile, attributes, body in cases:
            for status in STATUSES:
                with self.subTest(name=profile["name"], breed=attributes["breedAtIntake"], status=status):
                    out, _ = self.generate(body, profile_for(status, **profile), attributes)
                    self.assert_composed(out, body, status)

    def test_medical_word_name_does_not_erase_actual_booster(self):
        draft = "Meet Booster! Booster has received a booster. Booster is a Boxer looking for a home."
        retained = "Meet Booster! Booster is a Boxer looking for a home."
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate(draft, profile_for(status, name="Booster"))
                self.assert_composed(out, retained, status)

    def test_home_clinic_suffix_does_not_exempt_injection(self):
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate("Meet Buddy! Give Buddy a shot at a loving home clinic.", profile_for(status))
                self.assert_composed(out, "Meet Buddy!", status)

    def test_free_notes_cannot_change_rendered_structured_status(self):
        for status in STATUSES:
            for key in ("behaviorNotes", "specialNeeds"):
                with self.subTest(status=status, key=key):
                    out, payload = self.generate("Meet Buddy! Buddy is fully vaccinated.",
                                           profile_for(status, **{key: "Fully vaccinated, including rabies yesterday."}))
                    self.assert_composed(out, "Meet Buddy!", status)
                    sent = json.loads(payload["contents"][0]["parts"][0]["text"])
                    self.assertNotIn(key, sent)

    def test_duplicate_and_conflicting_claims_leave_one_record_sentence(self):
        draft = "Meet Buddy! Buddy is fully vaccinated. Buddy is not vaccinated. Buddy is fully vaccinated."
        for status in STATUSES:
            with self.subTest(status=status):
                out, _ = self.generate(draft, profile_for(status))
                self.assert_composed(out, "Meet Buddy!", status)

    def test_provider_and_schema_failure_still_have_template_provenance(self):
        bad = (
            {"candidates": []},
            provider_response(12),
            provider_response("Meet Buddy!", "MAX_TOKENS"),
        )
        for response in bad:
            with self.subTest(response=response), patch.dict(os.environ, ENV, clear=True), patch.object(
                llm, "_provider_result", return_value=response
            ) as remote:
                self.assertEqual(llm.draft_description(profile_for("fully"), ATTRIBUTES)["source"], "template")
                remote.assert_called_once()
        with patch.dict(os.environ, ENV, clear=True), patch.object(
            llm, "_provider_result", side_effect=RuntimeError("PRIVATE_ERROR_CANARY")
        ) as remote:
            out = llm.draft_description(profile_for("fully"), ATTRIBUTES)
            self.assertEqual(out["source"], "template")
            self.assertNotIn("PRIVATE_ERROR_CANARY", out["description"])
            remote.assert_called_once()

    def test_api_proof_binds_final_repaired_text_and_generation_does_not_save(self):
        import httpx
        from fastapi.testclient import TestClient
        from app import build_app
        from test_api import MemoryStore

        store = MemoryStore()
        gateway_calls = []
        def gateway(request):
            gateway_calls.append(request.url.path)
            raise AssertionError("Description generation must not invoke a scoring service")
        key = "m" * 48
        env = {**ENV, "FURCAST_MEDIA_SIGNING_KEY": key, "FURCAST_GATEWAY_URL": "http://gateway"}
        raw = "Meet Buddy! Buddy is fully vaccinated. Buddy is a Boxer looking for a home."
        final = expected_text("Meet Buddy! Buddy is a Boxer looking for a home.", "partial")
        with patch.dict(os.environ, env, clear=True), patch.object(
            llm, "_provider_result", return_value=provider_response(raw)
        ) as remote, TestClient(build_app(lambda: store, httpx.MockTransport(gateway))) as client:
            headers = {"Authorization": "Bearer owner-one"}
            registered = client.post("/api/v1/auth/register", headers=headers,
                                     json={"organizationName": "Matrix test shelter"})
            self.assertEqual(registered.status_code, 204)
            response = client.post("/api/v1/intakes/description-draft", headers=headers,
                                   json={"profile": profile_for("partial"), "attributes": ATTRIBUTES})
            self.assertEqual(response.status_code, 200)
            value = response.json()
            self.assertEqual(value["description"], final)
            self.assertEqual(value["source"], "llm")
            signed = json.dumps(["furcast.bio.v1", ["workspace", "owner-one"], final],
                                ensure_ascii=False, separators=(",", ":")).encode()
            self.assertEqual(value["descriptionProof"], hmac.digest(key.encode(), signed, "sha256").hex())
            original = json.dumps(["furcast.bio.v1", ["workspace", "owner-one"], raw],
                                  ensure_ascii=False, separators=(",", ":")).encode()
            self.assertNotEqual(value["descriptionProof"], hmac.digest(key.encode(), original, "sha256").hex())
            self.assertEqual(store.scoped("owner-one").documents, {})
            self.assertEqual(gateway_calls, [])
            remote.assert_called_once()


if __name__ == "__main__":
    unittest.main()
