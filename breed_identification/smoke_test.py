"""Fast data/model check that does not download weights or train."""

from __future__ import annotations

import argparse

import torch
from torch.utils.data import DataLoader

if __package__:
    from .dataset import OxfordBreedDataset
    from .model import build_model
else:
    from dataset import OxfordBreedDataset
    from model import build_model


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--model", choices=("efficientnet_b0", "efficientnet_b3"), default="efficientnet_b3")
    args = parser.parse_args()
    image_size = 300 if args.model == "efficientnet_b3" else 224

    datasets = {
        split: OxfordBreedDataset(args.manifest, args.image_root, split, image_size=image_size)
        for split in ("train", "validation", "test")
    }
    class_names = datasets["train"].class_names
    if len(class_names) != 37:
        raise ValueError(f"Expected 37 classes, found {len(class_names)}")

    loader = DataLoader(datasets["train"], batch_size=4, shuffle=False, num_workers=0)
    images, labels = next(iter(loader))
    model = build_model(args.model, len(class_names), pretrained=False)
    model.eval()
    with torch.inference_mode():
        logits = model(images)

    if tuple(images.shape) != (4, 3, image_size, image_size):
        raise ValueError(f"Unexpected image batch shape: {tuple(images.shape)}")
    if tuple(logits.shape) != (4, 37):
        raise ValueError(f"Unexpected model output shape: {tuple(logits.shape)}")
    if labels.min().item() < 0 or labels.max().item() >= 37:
        raise ValueError(f"Labels outside 0..36: {labels.tolist()}")

    print("Smoke test passed")
    print(f"Classes: {len(class_names)}")
    print(f"Train: {len(datasets['train'])}")
    print(f"Validation: {len(datasets['validation'])}")
    print(f"Test: {len(datasets['test'])}")
    print(f"Image batch: {tuple(images.shape)}")
    print(f"Model output: {tuple(logits.shape)}")
    print("First five classes:", class_names[:5])


if __name__ == "__main__":
    main()
