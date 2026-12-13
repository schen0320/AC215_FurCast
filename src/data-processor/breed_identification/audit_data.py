"""Verify frozen Oxford split labels, file contents, and image readability."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

from .dataset import VALID_SPLITS, load_manifest


def audit(manifest: Path, image_root: Path, output: Path) -> dict:
    frame, classes = load_manifest(manifest)
    active = frame.loc[frame["clean_split"].isin(VALID_SPLITS)]
    if "file_sha256" not in active.columns or active["file_sha256"].isna().any():
        raise ValueError("Frozen manifest must contain file_sha256 for every active image")
    for count, row in enumerate(active.to_dict("records"), start=1):
        path = (image_root / row["archive_member"]).resolve()
        if not path.is_relative_to(image_root.resolve()):
            raise ValueError(f"Image escapes root: {path}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["file_sha256"]:
            raise ValueError(f"Image content changed: {path}")
        with Image.open(path) as image:
            image.load()
            if image.width < 1 or image.height < 1:
                raise ValueError(f"Invalid image: {path}")
        if count % 1000 == 0:
            print(f"AUDIT: verified {count}/{len(active)} active Oxford images", flush=True)
    result = {
        "status": "passed", "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "rows": len(frame), "active_images_verified": len(active), "classes": len(classes),
        "split_counts": {str(k): int(v) for k, v in frame["clean_split"].value_counts().items()},
        "checks": ["consecutive class IDs", "one-to-one breed mapping", "all classes in every split",
            "no repeated active image IDs/paths", "no cross-split file/pixel/component hash leakage",
            "actual image bytes match manifest SHA-256", "all active images decode"],
        "limits": "Preserves the team's cleaning decisions; does not independently certify the visual breed labels or detect every near-duplicate.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit(args.manifest, args.image_root, args.output)


if __name__ == "__main__":
    main()
