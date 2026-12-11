"""GKE-only stack. Preview/apply require separate cloud and IAM authorization.

Reuses the locked provider environment from the existing VM stack. No bucket,
repository, Firebase database, API enablement, or existing VM is managed here.
"""
from ipaddress import IPv4Network

import pulumi
import pulumi_gcp as gcp


def provision():
    cfg = pulumi.Config()
    project = pulumi.Config("gcp").require("project")
    region = pulumi.Config("gcp").require("region")
    if pulumi.get_stack() != "demo" or project != "ac215-508611" or region != "us-central1":
        raise ValueError("This reviewed stack is restricted to demo / ac215-508611 / us-central1")
    bucket = cfg.require("artifactBucket")
    repo = cfg.require("artifactRepository")
    firebase = cfg.require("firebaseProject")
    domain = cfg.require("domain")
    ranges = [IPv4Network(cfg.require(key)) for key in ("subnetCidr", "podsCidr", "servicesCidr")]
    if any(a.overlaps(b) for i, a in enumerate(ranges) for b in ranges[i + 1:]):
        raise ValueError("Node, Pod and Service CIDRs must not overlap")
    network = gcp.compute.Network("network", name="furcast-demo", project=project, auto_create_subnetworks=False)
    subnet = gcp.compute.Subnetwork("subnet", name="furcast-demo", project=project, region=region,
        network=network.id, ip_cidr_range=str(ranges[0]), private_ip_google_access=True,
        secondary_ip_ranges=[{"range_name": "pods", "ip_cidr_range": str(ranges[1])},
                             {"range_name": "services", "ip_cidr_range": str(ranges[2])}])
    router = gcp.compute.Router("router", name="furcast-demo", project=project, region=region, network=network.id)
    nat = gcp.compute.RouterNat("nat", name="furcast-demo", project=project, region=region,
        router=router.name, nat_ip_allocate_option="AUTO_ONLY",
        source_subnetwork_ip_ranges_to_nat="LIST_OF_SUBNETWORKS",
        subnetworks=[{"name": subnet.id, "source_ip_ranges_to_nats": ["ALL_IP_RANGES"]}])
    node = gcp.serviceaccount.Account("nodes", project=project, account_id="fc-gke-demo-nodes")
    node_roles = [gcp.projects.IAMMember("node-runtime", project=project,
        role="roles/container.defaultNodeServiceAccount", member=node.member),
        gcp.artifactregistry.RepositoryIamMember("node-images", project=project, location=region,
            repository=repo, role="roles/artifactregistry.reader", member=node.member)]
    cluster = gcp.container.Cluster("cluster", name="furcast-demo", project=project, location=region,
        enable_autopilot=True, deletion_protection=cfg.get_bool("deletionProtection") is not False,
        network=network.id, subnetwork=subnet.id, networking_mode="VPC_NATIVE",
        ip_allocation_policy={"cluster_secondary_range_name": "pods", "services_secondary_range_name": "services"},
        private_cluster_config={"enable_private_nodes": True, "enable_private_endpoint": False},
        release_channel={"channel": "REGULAR"}, gateway_api_config={"channel": "CHANNEL_STANDARD"},
        workload_identity_config={"workload_pool": f"{project}.svc.id.goog"},
        cluster_autoscaling={"auto_provisioning_defaults": {"service_account": node.email,
            "oauth_scopes": ["https://www.googleapis.com/auth/cloud-platform"]}},
        resource_labels={"app": "furcast", "environment": "demo"},
        opts=pulumi.ResourceOptions(depends_on=[nat, *node_roles]))
    accounts = {}
    grants = []
    for role in ("firebase-bff", "breed", "pawpularity", "austin"):
        account = gcp.serviceaccount.Account(role, project=project, account_id=f"fc-gke-demo-{role}")
        accounts[role] = account
        grants.append(gcp.serviceaccount.IAMMember(role + "-identity", service_account_id=account.name,
            role="roles/iam.workloadIdentityUser",
            member=f"serviceAccount:{project}.svc.id.goog[furcast/{role}]",
            opts=pulumi.ResourceOptions(depends_on=[cluster])))
        if role != "firebase-bff":
            # Release is segment 2, model is segment 3. Direct object GET only; no list permission needed.
            expression = (f'resource.name.startsWith("projects/_/buckets/{bucket}/objects/distributed/")'
                          f' && resource.name.extract("/objects/distributed/{{release}}/{role}/") != ""')
            grants.append(gcp.storage.BucketIAMMember(role + "-models", bucket=bucket,
                role="roles/storage.objectViewer", member=account.member,
                condition={"title": role + "-releases", "expression": expression}))
    bff = accounts["firebase-bff"]
    for suffix, permission in (("firestore", "roles/datastore.user"), ("auth", "roles/firebaseauth.viewer"),
                               ("quota", "roles/serviceusage.serviceUsageConsumer")):
        grants.append(gcp.projects.IAMMember("bff-" + suffix, project=firebase, role=permission, member=bff.member))
    grants.append(gcp.projects.IAMMember("bff-storage-quota", project=project,
        role="roles/serviceusage.serviceUsageConsumer", member=bff.member))
    grants.append(gcp.storage.BucketIAMMember("bff-photos", bucket=bucket,
        role="roles/storage.objectUser", member=bff.member,
        condition={"title": "furcast-photos-only",
                   "expression": f'resource.name.startsWith("projects/_/buckets/{bucket}/objects/furcast/")'}))
    ip = gcp.compute.GlobalAddress("ip", name="furcast-demo-ip", project=project)
    cert = gcp.compute.ManagedSslCertificate("certificate", name="furcast-demo-tls", project=project,
        managed={"domains": [domain]})
    pulumi.export("clusterName", cluster.name)
    pulumi.export("location", region)
    pulumi.export("publicIp", ip.address)
    pulumi.export("certificate", cert.name)
    pulumi.export("domain", domain)
    pulumi.export("serviceAccounts", {r: a.email for r, a in accounts.items()})
    return [cluster, subnet, ip, cert, *grants]


if __name__ == "__main__":
    provision()
