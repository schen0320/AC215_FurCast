"""Build a minimal, checksummed release from the existing DVC and Austin artifacts."""

import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from furcast_serving.artifacts import MODEL_FILES, sha256

SOURCE_DIRECTORIES = {
    "breed": "results/breed_identification/experiments/product_v1",
    "pawpularity": "results/pawpularity/experiments/baseline_v1",
    "adoption-speed": "results/petfinder_adoption/preprocessing",
    "austin": "results/austin_los/austin_current_competing",
}
SPECIAL_SOURCES = {
    ("adoption-speed", "baseline_model.joblib"):
        "results/petfinder_adoption/experiments/baseline_v1/models/baseline_model.joblib",
    ("austin", "M1.joblib"): "results/austin_los/product_v1/models/M1.joblib",
}


def stage(root, austin_lgbm, destination):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest = {}
    with TemporaryDirectory(dir=destination.parent, prefix=".furcast-stage-") as scratch:
        temporary = Path(scratch) / "release"
        for model, names in MODEL_FILES.items():
            manifest[model] = {}
            for name in names:
                if model == "austin" and name.startswith("lgbm/"):
                    source = austin_lgbm / Path(name).name
                else:
                    default = f"{SOURCE_DIRECTORIES[model]}/{name}"
                    source = root / SPECIAL_SOURCES.get((model, name), default)
                output = temporary / model / name
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, output)
                output.chmod(0o644)
                manifest[model][name] = sha256(output)
        (temporary / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
        temporary.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--austin-lgbm-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path(".furcast-serving"))
    args = parser.parse_args()
    stage(args.root, args.austin_lgbm_dir, args.output)
