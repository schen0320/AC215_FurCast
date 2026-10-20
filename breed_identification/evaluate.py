"""Evaluate a saved breed classifier on the frozen test split."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import torch
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from torch.utils.data import DataLoader
from tqdm import tqdm

if __package__:
    from .dataset import OxfordBreedDataset
    from .model import build_model
else:
    from dataset import OxfordBreedDataset
    from model import build_model


def verify_manifest_identity(checkpoint_path, checkpoint, manifest_path) -> str:
    """Support old released weights through a hash-bound provenance sidecar."""
    digest = hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
    expected = checkpoint.get("manifest_sha256")
    if not expected:
        sidecar = Path(checkpoint_path).with_name("provenance.json")
        if sidecar.is_file():
            provenance = json.loads(sidecar.read_text(encoding="utf-8"))
            model_digest = hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest()
            if provenance.get("model_sha256") != model_digest:
                raise ValueError("Checkpoint does not match its provenance.json")
            expected = provenance.get("manifest_sha256")
    if not expected:
        raise ValueError("Checkpoint needs a manifest hash or a matching provenance.json")
    if expected != digest:
        raise ValueError("Checkpoint was trained with a different split manifest")
    return digest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("batch-size must be positive")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=True)
    class_names = checkpoint["class_names"]
    dataset = OxfordBreedDataset(
        args.manifest,
        args.image_root,
        "test",
        image_size=checkpoint.get("image_size", 224),
    )
    if dataset.class_names != class_names:
        raise ValueError("Checkpoint class mapping does not match the manifest")
    manifest_sha256 = verify_manifest_identity(args.checkpoint, checkpoint, args.manifest)

    model = build_model(checkpoint["model_name"], len(class_names), pretrained=False)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device).eval()
    loader = DataLoader(dataset, batch_size=args.batch_size, shuffle=False, num_workers=0)

    y_true: list[int] = []
    y_pred: list[int] = []
    prediction_rows: list[dict] = []
    top3_correct = 0
    cursor = 0
    with torch.inference_mode():
        for images, labels in tqdm(loader, desc="test"):
            logits = model(images.to(device))
            top3 = logits.topk(3, dim=1).indices.cpu()
            probabilities = logits.softmax(dim=1).cpu()
            values = probabilities.gather(1, top3)
            predicted = logits.argmax(dim=1).cpu()
            top3_correct += top3.eq(labels.unsqueeze(1)).any(dim=1).sum().item()
            y_true.extend(labels.tolist())
            y_pred.extend(predicted.tolist())
            for offset in range(len(labels)):
                row = dataset.frame.iloc[cursor + offset]
                true_index = int(labels[offset])
                ids = top3[offset].tolist()
                probs = values[offset].tolist()
                prediction_rows.append({
                    "image_id": str(row["image_id"]),
                    "true_breed": class_names[true_index],
                    "true_class_id": true_index,
                    "true_breed_probability": float(probabilities[offset, true_index]),
                    "top1_breed": class_names[ids[0]],
                    "top1_probability": probs[0],
                    "top2_breed": class_names[ids[1]],
                    "top2_probability": probs[1],
                    "top3_breed": class_names[ids[2]],
                    "top3_probability": probs[2],
                })
            cursor += len(labels)

    checkpoint_sha256 = hashlib.sha256(Path(args.checkpoint).read_bytes()).hexdigest()
    manifest_sha256 = hashlib.sha256(Path(args.manifest).read_bytes()).hexdigest()
    metrics = {
        "samples": len(y_true),
        "accuracy": accuracy_score(y_true, y_pred),
        "top3_accuracy": top3_correct / len(y_true),
        "macro_f1": f1_score(y_true, y_pred, average="macro", zero_division=0),
        "checkpoint_epoch": checkpoint["epoch"],
        "dataset_version": checkpoint["dataset_version"],
        "checkpoint_sha256": checkpoint_sha256,
        "manifest_sha256": manifest_sha256,
        "batch_size": args.batch_size,
    }
    pd.DataFrame(prediction_rows).to_csv(output_dir / "test_predictions.csv", index=False)
    metrics["predictions_sha256"] = hashlib.sha256(
        (output_dir / "test_predictions.csv").read_bytes()
    ).hexdigest()
    (output_dir / "test_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(len(class_names))),
        target_names=class_names,
        output_dict=True,
        zero_division=0,
    )
    (output_dir / "classification_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )

    matrix = confusion_matrix(y_true, y_pred, labels=list(range(len(class_names))))
    fig, axis = plt.subplots(figsize=(18, 16))
    sns.heatmap(matrix, cmap="Blues", xticklabels=class_names, yticklabels=class_names, ax=axis)
    axis.set_xlabel("Predicted breed")
    axis.set_ylabel("True breed")
    axis.set_title(f"Breed confusion matrix ({checkpoint['dataset_version']})")
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png", dpi=160)
    plt.close(fig)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
