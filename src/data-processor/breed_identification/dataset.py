"""Dataset loading for cleaned breed-classification split manifests."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath

import pandas as pd
from PIL import Image, ImageOps
from torch.utils.data import Dataset
from torchvision import transforms
from torchvision.transforms import InterpolationMode


IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
VALID_SPLITS = {"train", "validation", "test"}


def breed_name_from_image_id(image_id: str) -> str:
    """Convert e.g. 'american_bulldog_123' to 'american_bulldog'."""
    return re.sub(r"_\d+$", "", str(image_id))


def load_manifest(manifest_path: str | Path) -> tuple[pd.DataFrame, list[str]]:
    """Load the frozen manifest and reject accidental split leakage."""
    manifest_path = Path(manifest_path)
    frame = pd.read_csv(manifest_path)
    required = {"image_id", "class_id", "archive_member", "clean_split"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Manifest is missing columns: {sorted(missing)}")

    frame = frame.copy()
    if frame[list(required)].isna().any().any():
        raise ValueError("Manifest has missing required values")
    numeric_ids = pd.to_numeric(frame["class_id"], errors="raise")
    if numeric_ids.isna().any() or (numeric_ids % 1 != 0).any():
        raise ValueError("class_id values must be integers")
    frame["class_id"] = numeric_ids.astype(int)
    if "breed_name" not in frame.columns:
        frame["breed_name"] = frame["image_id"].map(breed_name_from_image_id)
    if frame["breed_name"].isna().any() or frame["breed_name"].astype(str).str.strip().eq("").any():
        raise ValueError("Manifest has empty breed_name values")
    frame["breed_name"] = frame["breed_name"].astype(str)
    for member in frame["archive_member"].astype(str):
        path = PurePosixPath(member.replace("\\", "/"))
        if path.is_absolute() or PureWindowsPath(member).drive or ".." in path.parts:
            raise ValueError(f"archive_member must stay inside image-root: {member}")

    class_ids = sorted(frame["class_id"].unique().tolist())
    expected = list(range(1, len(class_ids) + 1))
    if class_ids != expected:
        raise ValueError(f"class_id values must be consecutive from 1; got {class_ids}")

    class_names: list[str] = []
    for class_id in class_ids:
        names = sorted(frame.loc[frame["class_id"] == class_id, "breed_name"].unique())
        if len(names) != 1:
            raise ValueError(f"class_id {class_id} maps to multiple names: {names}")
        class_names.append(names[0])
    if len(set(class_names)) != len(class_names):
        raise ValueError("Each breed_name must map to exactly one class_id")

    clean_values = set(frame["clean_split"].dropna().astype(str).unique())
    unexpected = clean_values.difference(VALID_SPLITS | {"excluded"})
    if unexpected:
        raise ValueError(f"Unexpected clean_split values: {sorted(unexpected)}")

    active = frame.loc[frame["clean_split"].isin(VALID_SPLITS)]
    for column in ("image_id", "archive_member"):
        if active[column].duplicated().any():
            raise ValueError(f"Active manifest has duplicate {column}")
    for column in ("file_sha256", "pixel_sha256", "duplicate_component"):
        if column not in active.columns:
            continue
        values = active.loc[active[column].notna() & active[column].astype(str).ne("")]
        if values.groupby(column)["clean_split"].nunique().gt(1).any():
            raise ValueError(f"{column} appears in multiple splits")
    for split in VALID_SPLITS:
        ids = set(active.loc[active["clean_split"] == split, "class_id"])
        if ids != set(class_ids):
            raise ValueError(f"{split} does not contain every class")

    return frame, class_names


def build_transform(split: str, image_size: int = 224):
    if split == "train":
        return transforms.Compose(
            [
                transforms.RandomResizedCrop(
                    image_size,
                    scale=(0.75, 1.0),
                    interpolation=InterpolationMode.BICUBIC,
                ),
                transforms.RandomHorizontalFlip(),
                transforms.RandomRotation(10),
                transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
                transforms.ToTensor(),
                transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
            ]
        )
    # Match the preprocessing bundled with the pretrained torchvision weights:
    # EfficientNet-B0 uses resize 256/crop 224 and B3 uses resize 320/crop 300.
    resize_size = 320 if image_size == 300 else round(image_size * 256 / 224)
    return transforms.Compose(
        [
            transforms.Resize(resize_size, interpolation=InterpolationMode.BICUBIC),
            transforms.CenterCrop(image_size),
            transforms.ToTensor(),
            transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ]
    )


class BreedDataset(Dataset):
    """Images selected by the team's frozen clean_split column."""

    def __init__(
        self,
        manifest_path: str | Path,
        image_root: str | Path,
        split: str,
        image_size: int = 224,
    ) -> None:
        if split not in VALID_SPLITS:
            raise ValueError(f"split must be one of {sorted(VALID_SPLITS)}")
        full_frame, self.class_names = load_manifest(manifest_path)
        self.frame = full_frame.loc[full_frame["clean_split"] == split].reset_index(drop=True)
        self.image_root = Path(image_root)
        self.split = split
        self.transform = build_transform(split, image_size)

        if self.frame.empty:
            raise ValueError(f"No rows found for clean_split={split!r}")

    def __len__(self) -> int:
        return len(self.frame)

    def __getitem__(self, index: int):
        row = self.frame.iloc[index]
        image_path = self.image_root / str(row["archive_member"])
        if not image_path.is_file():
            raise FileNotFoundError(image_path)
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        image = self.transform(image)
        label = int(row["class_id"]) - 1
        return image, label


# Backward-compatible name used by the original Oxford training scripts.
OxfordBreedDataset = BreedDataset
