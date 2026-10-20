"""Predict Oxford cat or dog breeds from pixels in an uploaded image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import torch
from PIL import Image, ImageOps

if __package__:
    from .dataset import build_transform
    from .model import build_model
else:
    from dataset import build_transform
    from model import build_model


class BreedPredictor:
    """Load one trusted checkpoint once, then reuse it for many images."""

    def __init__(self, checkpoint_path: str | Path) -> None:
        self.checkpoint_path = Path(checkpoint_path)
        if not self.checkpoint_path.is_file():
            raise FileNotFoundError(self.checkpoint_path)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_sha256 = hashlib.sha256(self.checkpoint_path.read_bytes()).hexdigest()
        checkpoint = torch.load(self.checkpoint_path, map_location=self.device, weights_only=True)
        self.class_names = checkpoint["class_names"]
        self.model_name = checkpoint["model_name"]
        self.model_version = checkpoint.get(
            "model_version",
            f"{self.model_name}-epoch-{checkpoint.get('epoch', 'unknown')}-{self.model_sha256[:12]}",
        )
        self.dataset_version = checkpoint.get("dataset_version", "unknown")
        self.transform = build_transform("test", checkpoint.get("image_size", 224))
        self.model = build_model(self.model_name, len(self.class_names), pretrained=False)
        self.model.load_state_dict(checkpoint["model_state_dict"])
        self.model.to(self.device).eval()

    def predict_image(self, image: Image.Image, top_k: int = 3) -> dict:
        """Accept a PIL image; useful for a backend handling uploaded bytes."""
        if not 1 <= top_k <= len(self.class_names):
            raise ValueError(f"top_k must be between 1 and {len(self.class_names)}")
        tensor = self.transform(ImageOps.exif_transpose(image).convert("RGB")).unsqueeze(0).to(self.device)
        with torch.inference_mode():
            probabilities = self.model(tensor).softmax(dim=1)[0]
        values, indices = probabilities.topk(top_k)
        return {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "model_sha256": self.model_sha256,
            "dataset_version": self.dataset_version,
            "predictions": [
                {"breed": self.class_names[index], "probability": value}
                for value, index in zip(values.tolist(), indices.tolist())
            ],
        }

    def predict_path(self, image_path: str | Path, top_k: int = 3) -> dict:
        path = Path(image_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        with Image.open(path) as source:
            result = self.predict_image(source, top_k)
        return {"image": str(path), **result}


def predict_top_k(
    image_path: str | Path,
    checkpoint_path: str | Path,
    top_k: int = 3,
) -> dict:
    """Backward-compatible single-image helper."""
    return BreedPredictor(checkpoint_path).predict_path(image_path, top_k)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    args = parser.parse_args()
    result = predict_top_k(args.image, args.checkpoint, args.top_k)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    print(f"Image: {result['image']}")
    print(f"Top {len(result['predictions'])} predictions:")
    for rank, prediction in enumerate(result["predictions"], start=1):
        breed = prediction["breed"].replace("_", " ")
        print(f"{rank}. {breed}: {prediction['probability'] * 100:.2f}%")


if __name__ == "__main__":
    main()
