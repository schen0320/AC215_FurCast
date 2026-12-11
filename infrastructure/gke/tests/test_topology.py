"""Offline Pulumi mocks; no credentials, cloud provider calls, or resources."""
from pathlib import Path
import runpy
import unittest

import pulumi
from pulumi import runtime
from pulumi.runtime.config import set_config


class Recorder(runtime.Mocks):
    def __init__(self):
        self.resources = {}

    def new_resource(self, args):
        self.resources[(args.typ, args.name)] = args.inputs
        return args.name, {**args.inputs, "email": args.name + "@test.invalid",
                          "member": "serviceAccount:" + args.name, "address": "192.0.2.1"}

    def call(self, args):
        raise AssertionError("Infrastructure must not require cloud lookup during this test")


recorder = Recorder()
runtime.set_mocks(recorder, project="furcast-gke", stack="demo", preview=False)
for key, value in {"gcp:project": "ac215-508611", "gcp:region": "us-central1",
    "furcast-gke:artifactBucket": "ac215-furcast", "furcast-gke:artifactRepository": "furcast215",
    "furcast-gke:firebaseProject": "furcast-3ccfe", "furcast-gke:domain": "furcast.dpdns.org",
    "furcast-gke:subnetCidr": "10.86.0.0/20", "furcast-gke:podsCidr": "10.88.0.0/16",
    "furcast-gke:servicesCidr": "10.87.0.0/20"}.items():
    set_config(key, value)


class TopologyTests(unittest.TestCase):
    @runtime.test
    def test_isolated_keyless_private_cluster(self):
        program = runpy.run_path(str(Path(__file__).resolve().parents[1] / "__main__.py"))
        resources = program["provision"]()

        def check(_):
            plans = recorder.resources
            forbidden = {"gcp:compute/instance:Instance", "gcp:storage/bucket:Bucket",
                         "gcp:artifactregistry/repository:Repository", "gcp:serviceaccount/key:Key",
                         "gcp:projects/service:Service"}
            self.assertFalse(any(t in forbidden for t, _ in plans))
            cluster = plans["gcp:container/cluster:Cluster", "cluster"]
            self.assertTrue(cluster["enableAutopilot"])
            self.assertTrue(cluster["deletionProtection"])
            self.assertTrue(cluster["privateClusterConfig"]["enablePrivateNodes"])
            self.assertEqual(cluster["gatewayApiConfig"]["channel"], "CHANNEL_STANDARD")
            for name in ("breed", "pawpularity", "austin"):
                grant = plans["gcp:storage/bucketIAMMember:BucketIAMMember", name + "-models"]
                self.assertEqual(grant["role"], "roles/storage.objectViewer")
                self.assertIn("/" + name + "/", grant["condition"]["expression"])
            self.assertEqual(plans["gcp:projects/iAMMember:IAMMember", "bff-firestore"]["project"], "furcast-3ccfe")
            self.assertEqual(plans["gcp:compute/managedSslCertificate:ManagedSslCertificate", "certificate"]["managed"]["domains"], ["furcast.dpdns.org"])

        return pulumi.Output.all(*(r.id for r in resources)).apply(check)


if __name__ == "__main__":
    unittest.main()
