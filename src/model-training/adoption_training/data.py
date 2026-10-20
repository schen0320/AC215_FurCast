"""Read prepared matrices and validate their contract; never fit a preprocessor."""

from dataclasses import dataclass
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, load_npz

IDENTITY_COLUMNS = ["PetID", "RescuerID", "split_group", "duplicate_component"]
GROUP_COLUMNS = IDENTITY_COLUMNS + ["split", "matrix_row"]
REQUIRED_FILES = [
    *(f"{prefix}_{split}.{extension}" for split in ("train", "validation", "test")
      for prefix, extension in (("X", "npz"), ("labels", "csv"))),
    "feature_names.json", "feature_policy.json", "audit.json",
]
DEFAULT_SNAPSHOT = Path(__file__).with_name("snapshot.json")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass
class PreparedData:
    x_train: csr_matrix
    train_labels: pd.DataFrame
    y_train: np.ndarray
    x_validation: csr_matrix
    validation_labels: pd.DataFrame
    y_validation: np.ndarray
    feature_names: list[str]
    policy: dict
    input_hashes: dict
    snapshot_sha256: str
    split_method: str


def validate_groups(labels, split, expected_rows):
    missing = set(GROUP_COLUMNS) - set(labels.columns)
    if missing:
        raise ValueError(f"{split}: missing metadata columns: {sorted(missing)}")
    if len(labels) != expected_rows:
        raise ValueError(f"{split}: label row count does not match the matrix/audit.")
    for column in IDENTITY_COLUMNS:
        if labels[column].isna().any() or labels[column].astype(str).str.strip().eq("").any():
            raise ValueError(f"{split}: empty identity in {column}.")
    if not labels["PetID"].is_unique:
        raise ValueError(f"{split}: PetID must be unique.")
    if not np.array_equal(pd.to_numeric(labels["matrix_row"], errors="coerce"), np.arange(expected_rows)):
        raise ValueError(f"{split}: matrix_row must match matrix order, starting at zero.")
    if not labels["split"].eq(split).all():
        raise ValueError(f"{split}: incorrect split labels.")


def load_split(data_dir, split, audit, feature_names):
    x = load_npz(data_dir / f"X_{split}.npz").tocsr()
    labels = pd.read_csv(data_dir / f"labels_{split}.csv", dtype={c: str for c in IDENTITY_COLUMNS})
    expected_shape = tuple(audit["internal_splits"][split]["shape"])
    if x.shape != expected_shape or x.shape[1] != len(feature_names):
        raise ValueError(f"{split}: matrix shape {x.shape} does not match the data contract.")
    if not np.isfinite(x.data).all():
        raise ValueError(f"{split}: matrix contains non-finite values.")
    validate_groups(labels, split, x.shape[0])
    for column in ("AdoptionSpeed", "slow_listing_risk_label"):
        if column not in labels:
            raise ValueError(f"{split}: missing target column {column}.")
    if not labels["AdoptionSpeed"].isin([0, 1, 2, 3, 4]).all():
        raise ValueError(f"{split}: AdoptionSpeed must be an integer category from 0 to 4.")
    y = labels["AdoptionSpeed"].isin([3, 4]).astype(int).to_numpy()
    if not np.array_equal(y, labels["slow_listing_risk_label"].to_numpy()):
        raise ValueError(f"{split}: slow_listing_risk_label disagrees with AdoptionSpeed.")
    if set(np.unique(y)) != {0, 1}:
        raise ValueError(f"{split}: both target classes are required.")
    return x, labels, y


def check_disjoint(frames):
    for column in IDENTITY_COLUMNS:
        groups = [set(frame[column].astype(str)) for frame in frames]
        if any(a & b for a, b in itertools.combinations(groups, 2)):
            raise ValueError(f"Split leakage: shared {column} between train/validation/test.")


def load_prepared(data_dir, snapshot_manifest=DEFAULT_SNAPSHOT):
    data_dir = Path(data_dir)
    expected = json.loads(Path(snapshot_manifest).read_text())["input_sha256"]
    if set(expected) != set(REQUIRED_FILES):
        raise ValueError("Snapshot manifest must describe exactly the nine required files.")
    missing = [name for name in REQUIRED_FILES if not (data_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing prepared inputs in {data_dir}: {', '.join(missing)}")
    hashes = {name: sha256(data_dir / name) for name in REQUIRED_FILES}
    changed = [name for name in REQUIRED_FILES if hashes[name] != expected[name]]
    if changed:
        raise ValueError(f"Snapshot checksum mismatch: {', '.join(changed)}")
    snapshot_id = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    feature_names = json.loads((data_dir / "feature_names.json").read_text())
    policy = json.loads((data_dir / "feature_policy.json").read_text())
    audit = json.loads((data_dir / "audit.json").read_text())
    if not isinstance(feature_names, list) or not feature_names or not all(isinstance(n, str) for n in feature_names):
        raise ValueError("feature_names must be a nonempty list of strings.")
    if len(set(feature_names)) != len(feature_names):
        raise ValueError("feature_names must be unique.")
    forbidden = {"AdoptionSpeed", "slow_listing_risk_label", *IDENTITY_COLUMNS, "split", "matrix_row"}
    if forbidden & set(policy["used"]):
        raise ValueError("Feature policy includes target or identity columns.")
    train = load_split(data_dir, "train", audit, feature_names)
    validation = load_split(data_dir, "validation", audit, feature_names)
    # Read test identity metadata only; never load test features or score test targets.
    test_groups = pd.read_csv(data_dir / "labels_test.csv", usecols=GROUP_COLUMNS,
                              dtype={c: str for c in IDENTITY_COLUMNS})
    validate_groups(test_groups, "test", audit["internal_splits"]["test"]["shape"][0])
    check_disjoint([train[1], validation[1], test_groups])
    return PreparedData(*train, *validation, feature_names, policy, hashes, snapshot_id, audit["split_method"])
