"""Validate an explicit release and render a self-contained Kustomize directory offline.

No cloud calls, secret reads or Kubernetes mutations. Never accepts mutable image tags.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src/distributed-inference"))
from furcast_serving.artifacts import MODEL_FILES  # noqa: E402

SERVICES = ("frontend", "firebase-bff", "gateway", *MODEL_FILES)
REGISTRY = "us-central1-docker.pkg.dev/ac215-508611/furcast215/"
IDENTITIES = {name: f"fc-gke-demo-{name}@ac215-508611.iam.gserviceaccount.com"
              for name in ("firebase-bff", *MODEL_FILES)}


def validate(release):
    if set(release) != {"schema_version", "release", "images", "artifact_prefix", "artifact_hashes"}:
        raise ValueError("Release must contain exactly the documented fields")
    if release["schema_version"] != 1:
        raise ValueError("Unsupported release schema")
    if not isinstance(release["release"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,90}", release["release"]):
        raise ValueError("Invalid release identifier")
    if not isinstance(release["images"], dict) or set(release["images"]) != set(SERVICES):
        raise ValueError("Exactly six images are required")
    for ref in release["images"].values():
        if not isinstance(ref, str) or not re.fullmatch(re.escape(REGISTRY) + r"[a-z0-9][a-z0-9._-]*@sha256:[a-f0-9]{64}", ref):
            raise ValueError("Images must be digest-pinned in the approved Artifact Registry")
        if ref.endswith("0" * 64):
            raise ValueError("Example digests are not deployable")
    prefix = release["artifact_prefix"]
    if not isinstance(prefix, str) or not re.fullmatch(r"distributed/[a-z0-9][a-z0-9._-]{0,90}", prefix):
        raise ValueError("Use an immutable distributed/RELEASE artifact prefix")
    hashes = release["artifact_hashes"]
    if not isinstance(hashes, dict) or set(hashes) != set(MODEL_FILES):
        raise ValueError("All three model manifests are required")
    for model, filenames in MODEL_FILES.items():
        entries = hashes[model]
        if not isinstance(entries, dict) or set(entries) != set(filenames):
            raise ValueError(f"Incomplete artifact manifest: {model}")
        for digest in entries.values():
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or digest == "0" * 64:
                raise ValueError("Invalid artifact SHA256")


def render(release, output):
    validate(release)
    if output.exists():
        raise FileExistsError("Choose a new output directory; never overwrite a rollback release")
    output.mkdir(parents=True)
    shutil.copytree(ROOT / "deploy/k8s/base", output / "base")
    # The application config is canonical; the base copy also supports standalone kustomize.
    shutil.copyfile(ROOT / "src/frontend-app/my-app/nginx.firebase.conf", output / "base/nginx.conf")
    for name in ("gateway-api.yaml", "backend-policy.yaml"):
        shutil.copyfile(ROOT / "deploy/k8s/overlays/demo" / name, output / name)
    patches = []
    fingerprint = hashlib.sha256(json.dumps(release, sort_keys=True).encode()).hexdigest()
    for name in SERVICES:
        patches.append({"target": {"kind": "Deployment", "name": name}, "patch": json.dumps({
            "apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name},
            "spec": {"template": {"metadata": {"annotations": {
                "furcast.io/release": release["release"], "furcast.io/release-sha256": fingerprint}}}}
        })})
    for name, identity in IDENTITIES.items():
        patches.append({"target": {"kind": "ServiceAccount", "name": name}, "patch": json.dumps({
            "apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": name,
                "annotations": {"iam.gke.io/gcp-service-account": identity}}
        })})
    generators = []
    for model in MODEL_FILES:
        generators.append({"name": model + "-artifacts", "behavior": "replace", "literals": [
            "FURCAST_ARTIFACT_BUCKET=ac215-furcast", "FURCAST_ARTIFACT_PREFIX=" + release["artifact_prefix"],
            "FURCAST_ARTIFACT_SHA256=" + json.dumps(release["artifact_hashes"][model], sort_keys=True)]})
    config = {"apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
              "namespace": "furcast", "resources": ["base", "gateway-api.yaml", "backend-policy.yaml"],
              "images": [{"name": "furcast-" + name, "newName": ref.split("@")[0],
                          "digest": ref.split("@")[1]} for name, ref in release["images"].items()],
              "patches": patches, "configMapGenerator": generators}
    (output / "kustomization.yaml").write_text(json.dumps(config, indent=2) + "\n")
    (output / "release.json").write_text(json.dumps(release, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(json.loads(args.release.read_text()), args.output)
    print(f"Rendered offline: {args.output}")


if __name__ == "__main__":
    main()
