"""Verify the bytes of every staged model object before publishing images."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from render_release import REGISTRY, SERVICES, validate


def verify_models(models):
    if not isinstance(models, dict) or set(models) != {
        "artifact_prefix",
        "artifact_hashes",
    }:
        raise ValueError("Expected artifact_prefix and artifact_hashes only")
    validate(
        {
            "schema_version": 1,
            "release": "preflight",
            "images": {
                name: REGISTRY + name + "@sha256:" + "a" * 64 for name in SERVICES
            },
            **models,
        }
    )
    root = f"gs://ac215-furcast/{models['artifact_prefix']}"
    for model, files in models["artifact_hashes"].items():
        for filename, expected in files.items():
            uri = f"{root}/{model}/{filename}"
            with subprocess.Popen(
                ["gcloud", "storage", "cat", uri, "--project=ac215-508611"],
                stdout=subprocess.PIPE,
            ) as download:
                actual = hashlib.file_digest(download.stdout, "sha256").hexdigest()
                if download.wait():
                    raise RuntimeError(f"Could not read model artifact: {uri}")
            if actual != expected:
                raise ValueError(f"Model artifact SHA-256 mismatch: {uri}")
            print(f"Verified SHA-256 {actual}  {uri}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        verify_models(json.loads(args.manifest.read_text()))
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f"Model preflight failed: {error}\n")


if __name__ == "__main__":
    main()
