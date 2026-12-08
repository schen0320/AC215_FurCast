"""Validate rendered JSON, and omit operator-owned Namespace for namespace-scoped CD."""
import json
from pathlib import Path
import sys

import yaml

from render_release import REGISTRY, SERVICES


def check(document):
    items = document["items"]
    deployments = {o["metadata"]["name"]: o for o in items if o["kind"] == "Deployment"}
    if set(deployments) != set(SERVICES):
        raise ValueError("Expected all six production deployments")
    for name, obj in deployments.items():
        pod = obj["spec"]["template"]
        if not pod["metadata"].get("annotations", {}).get("furcast.io/release-sha256"):
            raise ValueError("Use render_release.py, not the unconfigured base")
        for container in pod["spec"]["containers"]:
            image = container["image"]
            if not image.startswith(REGISTRY) or "@sha256:" not in image:
                raise ValueError(f"Unpinned image: {name}")
    if any(o["kind"] == "Secret" for o in items):
        raise ValueError("Release manifests must not contain secrets")
    if any(o["metadata"].get("namespace") != "furcast" for o in items if o["kind"] != "Namespace"):
        raise ValueError("Release escaped the furcast namespace")
    document["items"] = [o for o in items if o["kind"] != "Namespace"]
    return document


if __name__ == "__main__":
    path = Path(sys.argv[1])
    document = {"apiVersion": "v1", "kind": "List", "items": list(yaml.safe_load_all(path.read_text()))}
    path.write_text(json.dumps(check(document), indent=2) + "\n")
