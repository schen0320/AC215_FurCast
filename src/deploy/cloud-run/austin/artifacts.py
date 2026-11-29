"""Materialize the trusted Austin inference pair from its Git-tracked DVC pointers."""

import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


def dvc_blob(bucket, prefix, oid):
    if not re.fullmatch(r"[0-9a-f]{32}(?:\.dir)?", oid):
        raise ValueError(f"Invalid DVC object ID: {oid!r}")
    return bucket.blob(f"{prefix}/files/md5/{oid[:2]}/{oid[2:]}")


def fetch_dvc_file(bucket, prefix, pointer, relative_path, destination):
    import yaml

    with pointer.open(encoding="utf-8") as stream:
        (output,) = yaml.safe_load(stream)["outs"]
    manifest_id = output["md5"]
    if not manifest_id.endswith(".dir"):
        raise ValueError(f"Expected a DVC directory in {pointer.name}")
    manifest = json.loads(dvc_blob(bucket, prefix, manifest_id).download_as_bytes(timeout=30))
    matches = [entry["md5"] for entry in manifest if entry["relpath"] == relative_path]
    if len(matches) != 1:
        raise ValueError(f"Expected one {relative_path} in {pointer.name}; found {len(matches)}")
    oid = matches[0]
    if not re.fullmatch(r"[0-9a-f]{32}", oid):
        raise ValueError(f"Expected a DVC file object for {relative_path}")
    dvc_blob(bucket, prefix, oid).download_to_filename(str(destination), timeout=30)
    with destination.open("rb") as stream:
        if hashlib.file_digest(stream, "md5").hexdigest() != oid:
            raise ValueError(f"DVC checksum mismatch for {relative_path}")


def load_model_pair(project_root):
    from los_cox.artifacts import load_artifact

    model_path = os.environ.get("AUSTIN_MODEL_PATH")
    preprocessor_path = os.environ.get("AUSTIN_PREPROCESSOR_PATH")
    if model_path or preprocessor_path:
        if not (model_path and preprocessor_path):
            raise ValueError("Set both AUSTIN_MODEL_PATH and AUSTIN_PREPROCESSOR_PATH")
        return load_artifact(Path(preprocessor_path)), load_artifact(Path(model_path))

    from google.cloud import storage

    remote = urlsplit(os.environ["AUSTIN_DVC_REMOTE"])
    prefix = remote.path.strip("/")
    if remote.scheme != "gs" or not remote.netloc or not prefix or remote.query or remote.fragment:
        raise ValueError("AUSTIN_DVC_REMOTE must be a gs://bucket/prefix URI")
    bucket = storage.Client().bucket(remote.netloc)
    pointers = project_root / "results" / "austin_los"
    with TemporaryDirectory(prefix="furcast-austin-") as scratch:
        model = Path(scratch) / "M1.joblib"
        preprocessor = Path(scratch) / "train_fitted_preprocessor.joblib"
        fetch_dvc_file(bucket, prefix, pointers / "product_v1.dvc", "models/M1.joblib", model)
        fetch_dvc_file(
            bucket, prefix, pointers / "austin_current_competing.dvc",
            preprocessor.name, preprocessor,
        )
        return load_artifact(preprocessor), load_artifact(model)


def read_adoption_model(directory):
    schema = json.loads((directory / "schema.json").read_text(encoding="utf-8"))
    preprocessor_path = directory / "preprocessor.joblib"
    with preprocessor_path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != schema["preprocessor"]["sha256"]:
        raise ValueError("LightGBM preprocessor checksum mismatch")

    from los_cox.artifacts import load_artifact
    from los_cox.landmark import EXTRA_FEATURES

    preprocessor = load_artifact(preprocessor_path)
    model = load_artifact(directory / "model.joblib")
    columns = list(preprocessor.get_feature_names_out())
    feature_names = columns + list(EXTRA_FEATURES)
    if (
        schema["model"] != "lgbm"
        or schema["horizon_days"] != 30
        or model.name != "lgbm"
        or model.horizon_days != 30
        or columns != schema["feature_names"]
        or feature_names != [entry["name"] for entry in schema["features"]]
        or feature_names != list(model.feature_names_)
        or len(feature_names) != schema["n_features"]
    ):
        raise ValueError("LightGBM serving schema does not match the model and preprocessor")
    return preprocessor, model


def load_adoption_model():
    local = os.environ.get("AUSTIN_ADOPTION_MODEL_DIR")
    if local:
        return read_adoption_model(Path(local))

    from google.cloud import storage

    uri = urlsplit(os.environ["AUSTIN_ADOPTION_MODEL_URI"])
    prefix = uri.path.strip("/")
    if uri.scheme != "gs" or not uri.netloc or not prefix or uri.query or uri.fragment:
        raise ValueError("AUSTIN_ADOPTION_MODEL_URI must be a gs://bucket/prefix URI")
    bucket = storage.Client().bucket(uri.netloc)
    with TemporaryDirectory(prefix="furcast-austin-lgbm-") as scratch:
        directory = Path(scratch)
        for filename in ("schema.json", "preprocessor.joblib", "model.joblib"):
            bucket.blob(f"{prefix}/{filename}").download_to_filename(str(directory / filename), timeout=30)
        return read_adoption_model(directory)
