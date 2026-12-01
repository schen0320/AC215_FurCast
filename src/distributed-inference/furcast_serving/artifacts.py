"""Fetch only the explicitly staged, checksummed model files on Compute Engine."""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import Request, urlopen

MODEL_FILES = {
    "breed": ("best_model.pth",),
    "pawpularity": ("encoder.pt", "head.npz", "metrics.json"),
    "adoption-speed": ("baseline_model.joblib", "feature_names.json", "X_train.npz", "X_validation.npz"),
    "austin": ("M1.joblib", "train_fitted_preprocessor.joblib", "lgbm/model.joblib",
               "lgbm/preprocessor.joblib", "lgbm/schema.json"),
}
TOKEN_URL = ("http://169.254.169.254/computeMetadata/v1/instance/service-accounts/"
             "default/token")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def materialize(model):
    root = Path(os.getenv("FURCAST_ARTIFACT_DIR", "/models"))
    bucket = os.getenv("FURCAST_ARTIFACT_BUCKET")
    if bucket is None:
        return root  # Local path, mounted read-only in Compose.
    prefix = os.environ["FURCAST_ARTIFACT_PREFIX"].strip("/")
    hashes = json.loads(os.environ["FURCAST_ARTIFACT_SHA256"])
    if set(hashes) != set(MODEL_FILES[model]) or not all(
        isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) for value in hashes.values()
    ):
        raise ValueError("Invalid model artifact checksums")
    with urlopen(Request(TOKEN_URL, headers={"Metadata-Flavor": "Google"}), timeout=5) as response:
        token = json.load(response)["access_token"]
    for filename, digest in hashes.items():
        target = root / filename
        if target.is_file() and sha256(target) == digest:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        key = quote(f"{prefix}/{model}/{filename}", safe="")
        url = f"https://storage.googleapis.com/download/storage/v1/b/{quote(bucket, safe='')}/o/{key}?alt=media"
        request = Request(url, headers={"Authorization": f"Bearer {token}"})
        with NamedTemporaryFile(dir=target.parent, delete=False) as temporary:
            path = Path(temporary.name)
            try:
                with urlopen(request, timeout=60) as response:
                    shutil.copyfileobj(response, temporary, 1024 * 1024)
                temporary.flush()
                if sha256(path) != digest:
                    raise ValueError("Model artifact checksum mismatch")
                path.replace(target)
            finally:
                path.unlink(missing_ok=True)
    return root
