"""Isolated deployment resources; existing Artifact Registry and GCS remain shared."""

import json
import re
import shlex
import sys
from ipaddress import IPv4Network
from pathlib import Path

import pulumi
import pulumi_gcp as gcp

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/distributed-inference"))
from furcast_serving.artifacts import MODEL_FILES  # noqa: E402

ROLES = ("gateway", *MODEL_FILES)
PORT = "8080"
DEFAULT_TYPES = {"gateway": "e2-small", **dict.fromkeys(MODEL_FILES, "e2-standard-2")}
DEFAULT_DISKS = {"gateway": 20, "breed": 40, "pawpularity": 30, "adoption-speed": 25, "austin": 30}
BOOTSTRAP = Path(__file__).with_name("start-container.sh").read_text().split("\n", 1)[1]


def startup(role, image, registry, environment):
    lines = ["#!/bin/bash", "set -euo pipefail", 'install -d -m 0700 /var/lib/furcast',
             "umask 077", "cat > /var/lib/furcast/service.env <<'FURCAST_ENV'"]
    for key, value in environment.items():
        if not re.fullmatch(r"[A-Z0-9_]+", key) or "\n" in value or "\r" in value:
            raise ValueError("Invalid container environment")
        lines.append(f"{key}={value}")
    lines.append("FURCAST_ENV")
    for key, value in {"ROLE": role, "IMAGE": image, "REGISTRY": registry}.items():
        lines.append(f"FURCAST_{key}={shlex.quote(value)}")
    return "\n".join(lines) + "\n" + BOOTSTRAP


def provision():
    config = pulumi.Config()
    gcp_config = pulumi.Config("gcp")
    project, region, zone = [gcp_config.require(key) for key in ("project", "region", "zone")]
    if not zone.startswith(region + "-"):
        raise ValueError("gcp:zone must be in gcp:region")
    repository = config.require("artifactRepository")
    bucket = config.require("artifactBucket")
    prefix = config.require("artifactPrefix")
    if not re.fullmatch(r"distributed/[a-z0-9][a-z0-9._-]{0,90}", prefix):
        raise ValueError("artifactPrefix must be distributed/<release>")
    images = config.require_object("images")
    hashes = config.require_object("artifactHashes")
    registry = f"{region}-docker.pkg.dev"
    repo = f"{registry}/{project}/{repository}/"
    for role in ROLES:
        image = images.get(role, "")
        if not re.fullmatch(re.escape(repo) + r"[a-z0-9][a-z0-9._-]*@sha256:[a-f0-9]{64}", image):
            raise ValueError(f"Set images.{role} to an immutable digest in {repo}")
    for model, files in MODEL_FILES.items():
        model_hashes = hashes.get(model, {})
        if set(model_hashes) != set(files) or not all(
            re.fullmatch(r"[a-f0-9]{64}", value) for value in model_hashes.values()
        ):
            raise ValueError(f"Set artifactHashes.{model} to the complete staged file manifest")

    sizes = DEFAULT_TYPES | (config.get_object("machineTypes") or {})
    disks = DEFAULT_DISKS | (config.get_object("diskGb") or {})
    boot_image = config.get("bootImage") or "cos-cloud/cos-stable"
    stack = pulumi.get_stack()
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,11}", stack) or stack.endswith("-"):
        raise ValueError("Use a lowercase stack name of at most 12 characters")
    name = f"fc-inf-{stack}"
    cidr = IPv4Network(config.get("subnetCidr") or "10.85.10.0/24")
    if cidr.prefixlen > 28:
        raise ValueError("The subnet needs room for all five reserved VM addresses")

    network = gcp.compute.Network("network", name=name, auto_create_subnetworks=False)
    subnet = gcp.compute.Subnetwork("subnet", name=name, region=region, network=network.id,
                                    ip_cidr_range=str(cidr), private_ip_google_access=True)
    if config.get_bool("enableNat"):
        router = gcp.compute.Router("router", name=name, region=region, network=network.id)
        gcp.compute.RouterNat(
            "nat", name=name, region=region, router=router.name,
            nat_ip_allocate_option="AUTO_ONLY",
            source_subnetwork_ip_ranges_to_nat="LIST_OF_SUBNETWORKS",
            subnetworks=[{"name": subnet.id, "source_ip_ranges_to_nats": ["ALL_IP_RANGES"]}],
        )

    accounts = {}
    short_names = {"pawpularity": "paw", "adoption-speed": "adopt"}
    addresses = {}
    dependencies = {}
    for offset, role in enumerate(ROLES, start=4):
        account = gcp.serviceaccount.Account(role, account_id=f"{name}-{short_names.get(role, role)}", display_name=f"FurCast {stack} {role}")
        accounts[role] = account
        addresses[role] = gcp.compute.Address(
            role, name=f"{name}-{role}", region=region, address_type="INTERNAL",
            subnetwork=subnet.id, address=str(cidr.network_address + offset),
        )
        dependencies[role] = [
            gcp.artifactregistry.RepositoryIamMember(
                role, location=region, repository=repository, role="roles/artifactregistry.reader", member=account.member,
            ),
            gcp.projects.IAMMember(f"{role}-logs", project=project, role="roles/logging.logWriter", member=account.member),
        ]
        if role != "gateway":
            object_prefix = f"projects/_/buckets/{bucket}/objects/{prefix}/{role}/"
            dependencies[role].append(gcp.storage.BucketIAMMember(
                role, bucket=bucket, role="roles/storage.objectViewer", member=account.member,
                condition={"title": f"{name}-{role}-artifacts",
                           "expression": f"resource.name.startsWith({json.dumps(object_prefix)})"},
            ))

    gcp.compute.Firewall("models", name=f"{name}-models", network=network.id,
                         source_service_accounts=[accounts["gateway"].email],
                         target_service_accounts=[accounts[model].email for model in MODEL_FILES],
                         allows=[{"protocol": "tcp", "ports": [PORT]}])
    gcp.compute.Firewall("iap-gateway", name=f"{name}-iap", network=network.id,
                         source_ranges=["35.235.240.0/20"], target_service_accounts=[accounts["gateway"].email],
                         allows=[{"protocol": "tcp", "ports": [PORT]}])
    if config.get_bool("allowIapSsh"):
        gcp.compute.Firewall("iap-ssh", name=f"{name}-iap-ssh", network=network.id,
                             source_ranges=["35.235.240.0/20"],
                             target_service_accounts=[account.email for account in accounts.values()],
                             allows=[{"protocol": "tcp", "ports": ["22"]}])

    gateway_environment = {
        model.upper().replace("-", "_") + "_BACKEND_URL": f"http://{cidr.network_address + index}:{PORT}"
        for index, model in enumerate(MODEL_FILES, start=5)
    }
    instances = {}
    for role in ROLES:
        environment = gateway_environment if role == "gateway" else {
            "FURCAST_ARTIFACT_BUCKET": bucket,
            "FURCAST_ARTIFACT_PREFIX": prefix,
            "FURCAST_ARTIFACT_SHA256": json.dumps(hashes[role], separators=(",", ":")),
        }
        instances[role] = gcp.compute.Instance(
            role, name=f"{name}-{role}", zone=zone, machine_type=sizes[role],
            boot_disk={"initialize_params": {"image": boot_image, "type": "pd-balanced", "size": disks[role]}},
            network_interfaces=[{"subnetwork": subnet.id, "network_ip": addresses[role].address}],
            service_account={"email": accounts[role].email, "scopes": ["cloud-platform"]},
            metadata={"startup-script": startup(role, images[role], registry, environment),
                      "enable-oslogin": "TRUE", "block-project-ssh-keys": "TRUE"},
            shielded_instance_config={"enable_secure_boot": True, "enable_vtpm": True,
                                      "enable_integrity_monitoring": True},
            opts=pulumi.ResourceOptions(depends_on=dependencies[role]),
        )

    pulumi.export("instances", {role: instance.name for role, instance in instances.items()})
    pulumi.export("gatewayName", instances["gateway"].name)
    pulumi.export("gatewayPort", int(PORT))
    pulumi.export("zone", zone)

    return instances


if __name__ == "__main__":
    provision()
