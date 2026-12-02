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
# Keep the documented architecture independent of the production role registry.
MODEL_ROLES = ("breed", "pawpularity", "austin")
ROLES = ("gateway", "breed", "pawpularity", "austin")
PRIVATE_ADDRESSES = {
    "gateway": "10.85.10.4",
    "breed": "10.85.10.5",
    "pawpularity": "10.85.10.6",
    "austin": "10.85.10.7",
}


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
        self.assertEqual(set(MODEL_FILES), set(MODEL_ROLES))
        stack = runpy.run_path(str(ROOT / "infrastructure/gcp/__main__.py"))
        instances = stack["provision"]()
        self.assertEqual(set(instances), set(ROLES))

        def check(_ids):
            plans = recorder.resources

            def resources(kind):
                return {name: inputs for (typ, name), inputs in plans.items() if typ == kind}

            self.assertEqual(set(resources("gcp:compute/instance:Instance")), set(ROLES))
            self.assertEqual(set(resources("gcp:serviceaccount/account:Account")), set(ROLES))
            addresses = resources("gcp:compute/address:Address")
            self.assertEqual(set(addresses), set(ROLES))
            self.assertFalse(any(t == "gcp:compute/routerNat:RouterNat" for t, _ in plans))
            network = plans["gcp:compute/network:Network", "network"]
            self.assertFalse(network["autoCreateSubnetworks"])
            subnet = plans["gcp:compute/subnetwork:Subnetwork", "subnet"]
            self.assertTrue(subnet["privateIpGoogleAccess"])
            self.assertEqual(subnet["ipCidrRange"], "10.85.10.0/24")
            self.assertEqual(subnet["network"], "network")
            for name, address in PRIVATE_ADDRESSES.items():
                self.assertEqual(addresses[name]["addressType"], "INTERNAL")
                self.assertEqual(addresses[name]["address"], address)
                self.assertEqual(addresses[name]["subnetwork"], "subnet")
                entry = plans["gcp:compute/instance:Instance", name]
                (nic,) = entry["networkInterfaces"]
                self.assertNotIn("accessConfigs", nic)
                self.assertEqual(nic["networkIp"], address)
                self.assertEqual(nic["subnetwork"], "subnet")
                self.assertEqual(entry["serviceAccount"]["email"], f"{name}@test.invalid")
                self.assertEqual(entry["metadata"]["enable-oslogin"], "TRUE")
                self.assertEqual(entry["metadata"]["block-project-ssh-keys"], "TRUE")
                self.assertIn("@sha256:", entry["metadata"]["startup-script"])

            firewalls = resources("gcp:compute/firewall:Firewall")
            self.assertEqual(set(firewalls), {"models", "iap-gateway"})
            firewall = plans["gcp:compute/firewall:Firewall", "models"]
            self.assertEqual(firewall["network"], "network")
            self.assertEqual(firewall["sourceServiceAccounts"], ["gateway@test.invalid"])
            self.assertEqual(set(firewall["targetServiceAccounts"]), {f"{role}@test.invalid" for role in MODEL_ROLES})
            self.assertNotIn("sourceRanges", firewall)
            self.assertEqual(firewall["allows"], [{"protocol": "tcp", "ports": ["8080"]}])
            iap = plans["gcp:compute/firewall:Firewall", "iap-gateway"]
            self.assertEqual(iap["network"], "network")
            self.assertEqual(iap["sourceRanges"], ["35.235.240.0/20"])
            self.assertEqual(iap["targetServiceAccounts"], ["gateway@test.invalid"])
            self.assertEqual(iap["allows"], [{"protocol": "tcp", "ports": ["8080"]}])

            # No Gateway bucket access, bucket-wide reads, cross-model prefixes,
            # or project-level storage grants may replace these three grants.
            reads = resources("gcp:storage/bucketIAMMember:BucketIAMMember")
            self.assertEqual(set(reads), set(MODEL_ROLES))
            for role in MODEL_ROLES:
                read = reads[role]
                self.assertEqual(read["bucket"], "test-bucket")
                self.assertEqual(read["role"], "roles/storage.objectViewer")
                self.assertEqual(read["member"], f"serviceAccount:{role}")
                self.assertEqual(read["condition"]["expression"], (
                    'resource.name.startsWith("projects/_/buckets/test-bucket/'
                    f'objects/distributed/test-release/{role}/")'
                ))

            registry_reads = resources("gcp:artifactregistry/repositoryIamMember:RepositoryIamMember")
            self.assertEqual(set(registry_reads), set(ROLES))
            project_grants = resources("gcp:projects/iAMMember:IAMMember")
            self.assertEqual(set(project_grants), {f"{role}-logs" for role in ROLES})
            for role in ROLES:
                registry_read = registry_reads[role]
                self.assertEqual(registry_read["repository"], "test-repo")
                self.assertEqual(registry_read["role"], "roles/artifactregistry.reader")
                self.assertEqual(registry_read["member"], f"serviceAccount:{role}")
                self.assertEqual(project_grants[f"{role}-logs"]["role"], "roles/logging.logWriter")
                self.assertEqual(project_grants[f"{role}-logs"]["member"], f"serviceAccount:{role}")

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
