import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/gke"))
from render_release import MODEL_FILES, REGISTRY, SERVICES, render, validate  # noqa: E402
from validate_manifest import check  # noqa: E402
from verify_model_release import verify_models  # noqa: E402


def release():
    return {"schema_version": 1, "release": "offline-test", "artifact_prefix": "distributed/test",
            "images": {r: REGISTRY + r + "@sha256:" + "a" * 64 for r in SERVICES},
            "artifact_hashes": {r: dict.fromkeys(files, "b" * 64) for r, files in MODEL_FILES.items()}}


class ReleaseTests(unittest.TestCase):
    @patch("verify_model_release.subprocess.Popen")
    def test_model_preflight_reads_every_staged_object(self, popen):
        candidate = release()
        payload = b"offline model fixture"
        expected = hashlib.sha256(payload).hexdigest()
        candidate["artifact_hashes"] = {role: dict.fromkeys(files, expected) for role, files in MODEL_FILES.items()}
        process = popen.return_value.__enter__.return_value
        process.wait.return_value = 0
        urls = []

        def open_object(command, **_kwargs):
            self.assertEqual(command[:3], ["gcloud", "storage", "cat"])
            self.assertEqual(command[4:], ["--project=ac215-508611"])
            urls.append(command[3])
            process.stdout = io.BytesIO(payload)
            return popen.return_value

        popen.side_effect = open_object
        with patch("builtins.print"):
            verify_models({key: candidate[key] for key in ("artifact_prefix", "artifact_hashes")})
        self.assertEqual(urls, [f"gs://ac215-furcast/distributed/test/{role}/{name}"
                                for role, files in MODEL_FILES.items() for name in files])

    @patch("verify_model_release.subprocess.Popen")
    def test_model_preflight_rejects_unreadable_and_mismatched_objects(self, popen):
        models = {key: release()[key] for key in ("artifact_prefix", "artifact_hashes")}
        process = popen.return_value.__enter__.return_value
        for status, error, message in ((1, RuntimeError, "Could not read"), (0, ValueError, "SHA-256 mismatch")):
            with self.subTest(status=status), self.assertRaisesRegex(error, message):
                process.stdout = io.BytesIO(b"offline model fixture")
                process.wait.return_value = status
                verify_models(models)

    def test_rejects_mutable_untrusted_missing_and_example_inputs(self):
        variants = []
        bad = release(); bad["images"]["breed"] = REGISTRY + "breed:latest"; variants.append(bad)
        bad = release(); bad["images"]["breed"] = "evil.example/image@sha256:" + "a" * 64; variants.append(bad)
        bad = release(); del bad["artifact_hashes"]["austin"]["lgbm/schema.json"]; variants.append(bad)
        bad = release(); bad["artifact_prefix"] = "distributed/../production"; variants.append(bad)
        bad = release(); bad["artifact_hashes"]["breed"]["best_model.pth"] = "0" * 64; variants.append(bad)
        bad = release(); bad["secret"] = "must-not-serialize"; variants.append(bad)
        for candidate in variants:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                validate(candidate)

    def test_render_preserves_rollback_and_binds_model_config(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "release"
            render(release(), out)
            with self.assertRaises(FileExistsError):
                render(release(), out)
            raw = subprocess.check_output(["kubectl", "kustomize", str(out)], text=True)
            items = list(yaml.safe_load_all(raw))
            doc = check({"items": copy.deepcopy(items)})
            self.assertFalse(any(o["kind"] == "Namespace" for o in doc["items"]))
            deployments = {o["metadata"]["name"]: o for o in items if o["kind"] == "Deployment"}
            configs = {o["metadata"]["name"]: o["data"] for o in items if o["kind"] == "ConfigMap"}
            for name in SERVICES:
                pod = deployments[name]["spec"]["template"]["spec"]
                container = pod["containers"][0]
                self.assertEqual(container["image"], release()["images"][name])
                self.assertEqual(pod["nodeSelector"]["kubernetes.io/arch"], "amd64")
                if name in MODEL_FILES:
                    config_name = container["envFrom"][0]["configMapRef"]["name"]
                    self.assertEqual(json.loads(configs[config_name]["FURCAST_ARTIFACT_SHA256"]), release()["artifact_hashes"][name])
                    self.assertEqual(container["startupProbe"]["httpGet"]["path"], "/ready")
                    self.assertEqual(container["livenessProbe"]["httpGet"]["path"], "/health")
                    self.assertEqual(pod["securityContext"]["fsGroup"], 65532)
            self.assertEqual(deployments["gateway"]["spec"]["template"]["spec"]["containers"][0]["readinessProbe"]["httpGet"]["path"], "/api/health")
            frontend = deployments["frontend"]["spec"]["template"]["spec"]
            nginx = configs[frontend["volumes"][0]["configMap"]["name"]]["default.conf"]
            self.assertIn("proxy_pass http://firebase-bff:8000", nginx)
            self.assertIn("location = /healthz", nginx)
            self.assertIn("client_max_body_size 41m", nginx)
            self.assertFalse(any(o["kind"] in ("PersistentVolumeClaim", "Secret") for o in items))
            self.assertTrue(all(o["spec"]["type"] == "ClusterIP" for o in items if o["kind"] == "Service"))
            self.assertTrue(all(o["spec"]["policyTypes"] == ["Ingress"] for o in items if o["kind"] == "NetworkPolicy"))

    def test_unconfigured_base_cannot_deploy(self):
        raw = subprocess.check_output(["kubectl", "kustomize", str(ROOT / "deploy/k8s/overlays/demo")], text=True)
        with self.assertRaises(ValueError):
            check({"items": list(yaml.safe_load_all(raw))})

    def test_nginx_base_matches_compose(self):
        self.assertEqual((ROOT / "deploy/k8s/base/nginx.conf").read_text(),
                         (ROOT / "src/frontend-app/my-app/nginx.firebase.conf").read_text())


if __name__ == "__main__":
    unittest.main()
