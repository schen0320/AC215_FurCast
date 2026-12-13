"""Assert resource arguments using Pulumi's offline provider mocks."""

import json
import runpy
import sys
import unittest
from pathlib import Path

import pulumi
from pulumi import runtime
from pulumi.runtime.config import set_config

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/distributed-inference"))

from furcast_serving.artifacts import MODEL_FILES  # noqa: E402

PROJECT = "furcast-inference"
ROLES = ("gateway", *MODEL_FILES)


class ResourceRecorder(runtime.Mocks):
    def __init__(self):
        self.resources = {}

    def new_resource(self, args):
        self.resources[(args.typ, args.name)] = args.inputs
        return args.name, {**args.inputs, "email": f"{args.name}@test.invalid", "member": f"serviceAccount:{args.name}"}

    def call(self, args):
        return args.args


class InfrastructureTests(unittest.TestCase):
    @runtime.test
    def test_private_four_vm_topology(self):
        stack = runpy.run_path(str(ROOT / "infrastructure/gcp/__main__.py"))
        instances = stack["provision"]()

        def check(_ids):
            plans = recorder.resources
            self.assertEqual(len([t for t, _ in plans if t == "gcp:compute/instance:Instance"]), 4)
            self.assertEqual(len([t for t, _ in plans if t == "gcp:storage/bucketIAMMember:BucketIAMMember"]), 3)
            self.assertFalse(any(t == "gcp:compute/routerNat:RouterNat" for t, _ in plans))
            subnet = plans["gcp:compute/subnetwork:Subnetwork", "subnet"]
            self.assertTrue(subnet["privateIpGoogleAccess"])
            for offset, name in enumerate(ROLES, start=4):
                entry = plans["gcp:compute/instance:Instance", name]
                (nic,) = entry["networkInterfaces"]
                self.assertNotIn("accessConfigs", nic)
                self.assertEqual(nic["networkIp"], f"10.85.10.{offset}")
                self.assertIn("@sha256:", entry["metadata"]["startup-script"])
            firewall = plans["gcp:compute/firewall:Firewall", "models"]
            self.assertEqual(firewall["sourceServiceAccounts"], ["gateway@test.invalid"])
            self.assertEqual(set(firewall["targetServiceAccounts"]), {f"{role}@test.invalid" for role in MODEL_FILES})
            self.assertEqual(firewall["allows"], [{"protocol": "tcp", "ports": ["8080"]}])
            iap = plans["gcp:compute/firewall:Firewall", "iap-gateway"]
            self.assertEqual(iap["sourceRanges"], ["35.235.240.0/20"])
            self.assertEqual(iap["targetServiceAccounts"], ["gateway@test.invalid"])
            for role in MODEL_FILES:
                read = plans["gcp:storage/bucketIAMMember:BucketIAMMember", role]
                self.assertIn(f"/distributed/test-release/{role}/", read["condition"]["expression"])

        return pulumi.Output.all(*(vm.id for vm in instances.values())).apply(check)


recorder = ResourceRecorder()
runtime.set_mocks(recorder, project=PROJECT, stack="dev", preview=False)
for key, value in {
    "gcp:project": "test-project",
    "gcp:region": "us-central1",
    "gcp:zone": "us-central1-a",
    f"{PROJECT}:artifactRepository": "test-repo",
    f"{PROJECT}:artifactBucket": "test-bucket",
    f"{PROJECT}:artifactPrefix": "distributed/test-release",
    f"{PROJECT}:images": json.dumps({
        role: f"us-central1-docker.pkg.dev/test-project/test-repo/{role}@sha256:" + "0" * 64 for role in ROLES
    }),
    f"{PROJECT}:artifactHashes": json.dumps({
        role: dict.fromkeys(files, "0" * 64) for role, files in MODEL_FILES.items()
    }),
}.items():
    set_config(key, value)
