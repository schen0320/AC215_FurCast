"""Restore the released serving weights and stage them as a checksummed model release.

Runs inside the models-fetch container started by `make models` (or `make up`). It pulls only
the DVC snapshots the four model services read, downloads the Austin LGBM release from GCS, then
reuses stage_artifacts.stage() so the output matches the documented manual runbook exactly.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

TARGETS = [
    "results/breed_identification/experiments/product_v1.dvc",
    "results/pawpularity/experiments/baseline_v1.dvc",
    "results/petfinder_adoption/experiments/baseline_v1.dvc",
    "results/petfinder_adoption/preprocessing.dvc",
    "results/austin_los/product_v1.dvc",
    "results/austin_los/austin_current_competing.dvc",
]
AUSTIN_LGBM = "ac215-furcast/models/austin_los/lgbm/dgc7360k"
AUSTIN_LGBM_FILES = ("model.joblib", "preprocessor.joblib", "schema.json")


def fetch(source=Path("/source"), out=Path("/out")):
    credentials = Path("/gcp/application_default_credentials.json")
    if credentials.is_file():
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials)

    # A persistent DVC workspace under .furcast-cache keeps downloads across reruns.
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)

    def dvc(*args):
        subprocess.run(["dvc", *args], cwd=work, check=True)

    if not (work / ".dvc").exists():
        dvc("init", "--no-scm", "-q")
    for name in [".dvc/config", *TARGETS]:
        destination = work / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, destination)
    # The copied repo config drops init's no_scm flag; keep it in the untracked local config.
    dvc("config", "--local", "core.no_scm", "true")
    dvc("config", "--local", "cache.type", "copy")
    dvc("pull", "--force", *TARGETS)

    import gcsfs

    lgbm = work / "austin_lgbm"
    lgbm.mkdir(exist_ok=True)
    storage = gcsfs.GCSFileSystem(token="google_default")
    for name in AUSTIN_LGBM_FILES:
        storage.get(f"{AUSTIN_LGBM}/{name}", str(lgbm / name))

    sys.path.insert(0, str(source / "src/distributed-inference"))
    from stage_artifacts import stage

    release = out / "serving"
    if release.exists():
        shutil.rmtree(release)
    stage(work, lgbm, release)
    print(f"Staged model release at {release}", flush=True)


if __name__ == "__main__":
    try:
        fetch()
    except Exception:
        print("Model fetch failed. Run `gcloud auth application-default login` with an account "
              "that can read gs://ac215-furcast, then retry `make up`.", file=sys.stderr)
        raise
