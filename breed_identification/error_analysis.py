"""Create error reports from the exact predictions saved by evaluate.py."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import torch
from PIL import Image, ImageOps

if __package__:
    from .dataset import OxfordBreedDataset
else:
    from dataset import OxfordBreedDataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--predictions-csv", help="Default: OUTPUT_DIR/test_predictions.csv")
    parser.add_argument("--examples", type=int, default=12)
    args = parser.parse_args()
    if args.examples < 0:
        parser.error("examples cannot be negative")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    prediction_path = Path(args.predictions_csv) if args.predictions_csv else output_dir / "test_predictions.csv"
    metrics_path = prediction_path.parent / "test_metrics.json"
    if not prediction_path.is_file() or not metrics_path.is_file():
        parser.error("Run evaluate.py first; test_predictions.csv and test_metrics.json are required")

    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    class_names = checkpoint["class_names"]
    dataset = OxfordBreedDataset(
        args.manifest, args.image_root, "test",
        image_size=checkpoint.get("image_size", 224),
    )
    if dataset.class_names != class_names:
        raise ValueError("Checkpoint class mapping does not match the manifest")

    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    checkpoint_sha = hashlib.sha256(Path(args.checkpoint).read_bytes()).hexdigest()
    manifest_sha = hashlib.sha256(Path(args.manifest).read_bytes()).hexdigest()
    if metrics.get("checkpoint_sha256") != checkpoint_sha:
        raise ValueError("Prediction file was made with a different checkpoint")
    if metrics.get("manifest_sha256") != manifest_sha:
        raise ValueError("Prediction file was made with a different manifest")
    if metrics.get("predictions_sha256") and metrics["predictions_sha256"] != hashlib.sha256(prediction_path.read_bytes()).hexdigest():
        raise ValueError("Prediction CSV content differs from the evaluated file")

    predictions = pd.read_csv(prediction_path)
    required = {
        "image_id", "true_breed", "top1_breed", "top1_probability",
        "top2_breed", "top2_probability", "top3_breed", "top3_probability",
        "true_breed_probability",
    }
    if not required.issubset(predictions.columns):
        raise ValueError(f"Prediction CSV is missing {sorted(required - set(predictions.columns))}")
    if len(predictions) != len(dataset):
        raise ValueError("Prediction count does not match the test split")
    if predictions["image_id"].astype(str).tolist() != dataset.frame["image_id"].astype(str).tolist():
        raise ValueError("Prediction order does not match the test split")
    expected_true = [class_names[int(index) - 1] for index in dataset.frame["class_id"]]
    if predictions["true_breed"].tolist() != expected_true:
        raise ValueError("Prediction labels do not match the test split")

    correct1 = int((predictions["true_breed"] == predictions["top1_breed"]).sum())
    correct3 = int(
        ((predictions["true_breed"] == predictions["top1_breed"])
         | (predictions["true_breed"] == predictions["top2_breed"])
         | (predictions["true_breed"] == predictions["top3_breed"])).sum()
    )
    if abs(correct1 / len(dataset) - metrics["accuracy"]) > 1e-12:
        raise ValueError("Top-1 predictions do not match test_metrics.json")
    if abs(correct3 / len(dataset) - metrics["top3_accuracy"]) > 1e-12:
        raise ValueError("Top-3 predictions do not match test_metrics.json")

    wrong = predictions.loc[predictions["true_breed"] != predictions["top1_breed"]].copy()
    members = dataset.frame.set_index("image_id")["archive_member"]
    # Keep committed reports portable: archive_member is relative to image-root,
    # while the host/container-specific absolute path is used only in memory.
    wrong["archive_member"] = wrong["image_id"].map(lambda value: str(members.loc[value]))
    wrong["predicted_breed"] = wrong["top1_breed"]
    wrong["predicted_confidence"] = wrong["top1_probability"]
    wrong["true_breed_confidence"] = wrong["true_breed_probability"]
    wrong = wrong.sort_values("predicted_confidence", ascending=False)
    wrong.to_csv(output_dir / "misclassified_cases.csv", index=False)

    pair_counts = Counter(zip(wrong["true_breed"], wrong["predicted_breed"]))
    pairs = [
        {"true_breed": true, "predicted_breed": predicted, "count": count}
        for (true, predicted), count in pair_counts.most_common()
    ]
    pd.DataFrame(pairs).to_csv(output_dir / "confusion_pairs.csv", index=False)
    summary = {
        "test_samples": len(dataset),
        "misclassified_samples": len(wrong),
        "error_rate": len(wrong) / len(dataset),
        "correct_samples": correct1,
        "top3_correct_samples": correct3,
        "top_confusion_pairs": pairs[:10],
    }
    (output_dir / "error_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    selected = wrong.head(args.examples).to_dict("records")
    if selected:
        image_root = Path(args.image_root)
        columns = 4
        rows = (len(selected) + columns - 1) // columns
        fig, axes = plt.subplots(rows, columns, figsize=(16, 4 * rows))
        axes = axes.ravel() if hasattr(axes, "ravel") else [axes]
        for axis, item in zip(axes, selected):
            with Image.open(image_root / item["archive_member"]) as source:
                axis.imshow(ImageOps.exif_transpose(source).convert("RGB"))
            axis.set_title(
                f"True: {item['true_breed'].replace('_', ' ')}\n"
                f"Pred: {item['predicted_breed'].replace('_', ' ')} "
                f"({item['predicted_confidence']:.1%})",
                fontsize=9,
            )
            axis.axis("off")
        for axis in axes[len(selected):]:
            axis.axis("off")
        fig.suptitle("Highest-confidence test-set mistakes", fontsize=16)
        fig.tight_layout()
        fig.savefig(output_dir / "error_examples.png", dpi=160)
        plt.close(fig)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
