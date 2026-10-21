"""Train an EfficientNet baseline on a frozen breed split manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torchvision
from sklearn.metrics import f1_score
from torch import nn
from torch.utils.data import DataLoader
from tqdm import tqdm

if __package__:
    from .dataset import OxfordBreedDataset
    from .model import SUPPORTED_MODELS, build_model
else:
    from dataset import OxfordBreedDataset
    from model import SUPPORTED_MODELS, build_model


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def run_epoch(model, loader, criterion, device, optimizer=None, max_batches=None, scaler=None):
    training = optimizer is not None
    model.train(training)
    if training:
        # Frozen BatchNorm layers must not update running statistics during
        # partial fine-tuning. Only feature blocks with trainable parameters
        # remain in training mode.
        for block in model.features:
            if not any(parameter.requires_grad for parameter in block.parameters()):
                block.eval()
        # Small batches make BatchNorm running statistics unstable during fine-tuning.
        for module in model.features.modules():
            if isinstance(module, nn.modules.batchnorm._BatchNorm):
                module.eval()

    total_loss = 0.0
    total_count = 0
    correct1 = 0
    correct3 = 0
    true_labels: list[int] = []
    predicted_labels: list[int] = []
    amp_enabled = device.type == "cuda"
    progress = tqdm(loader, leave=False, desc="train" if training else "validation")
    for batch_index, (images, labels) in enumerate(progress):
        if max_batches is not None and batch_index >= max_batches:
            break
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)

        if training:
            optimizer.zero_grad(set_to_none=True)
        with torch.set_grad_enabled(training):
            with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=amp_enabled):
                logits = model(images)
                loss = criterion(logits, labels)
            if training:
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()

        batch_size = labels.size(0)
        total_loss += loss.item() * batch_size
        total_count += batch_size
        predictions = logits.argmax(dim=1)
        top3 = logits.topk(3, dim=1).indices
        correct1 += predictions.eq(labels).sum().item()
        correct3 += top3.eq(labels.unsqueeze(1)).any(dim=1).sum().item()
        true_labels.extend(labels.detach().cpu().tolist())
        predicted_labels.extend(predictions.detach().cpu().tolist())
        progress.set_postfix(loss=f"{loss.item():.4f}")

    if total_count == 0:
        raise RuntimeError("No samples were processed")
    return {
        "loss": total_loss / total_count,
        "accuracy": correct1 / total_count,
        "top3_accuracy": correct3 / total_count,
        "macro_f1": f1_score(true_labels, predicted_labels, average="macro", zero_division=0),
        "samples": total_count,
    }


def save_curves(history: list[dict], output_path: Path) -> None:
    epochs = [row["epoch"] for row in history]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(epochs, [row["train"]["loss"] for row in history], label="train")
    axes[0].plot(epochs, [row["validation"]["loss"] for row in history], label="validation")
    axes[0].set_title("Loss")
    axes[0].set_xlabel("Epoch")
    axes[0].legend()
    axes[1].plot(epochs, [row["train"]["accuracy"] for row in history], label="train")
    axes[1].plot(epochs, [row["validation"]["accuracy"] for row in history], label="validation")
    axes[1].set_title("Accuracy")
    axes[1].set_xlabel("Epoch")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--torch-cache", required=True)
    parser.add_argument("--dataset-version", default="oxford_clean_split_v1")
    parser.add_argument("--model", choices=SUPPORTED_MODELS, default="efficientnet_b0")
    parser.add_argument("--image-size", type=int)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--backbone-learning-rate", type=float, default=1e-5)
    parser.add_argument("--label-smoothing", type=float, default=0.0)
    parser.add_argument("--init-checkpoint")
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--seed", type=int, default=215)
    parser.add_argument("--unfreeze", action="store_true")
    parser.add_argument("--unfreeze-last-blocks", type=int, default=0)
    parser.add_argument("--max-train-batches", type=int)
    parser.add_argument("--max-val-batches", type=int)
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing an existing output checkpoint")
    args = parser.parse_args()

    if args.epochs < 1 or args.batch_size < 1 or args.num_workers < 0:
        parser.error("epochs and batch-size must be positive; num-workers cannot be negative")
    if args.learning_rate <= 0 or args.backbone_learning_rate <= 0:
        parser.error("learning rates must be positive")
    if not 0 <= args.label_smoothing < 1 or args.unfreeze_last_blocks < 0:
        parser.error("label smoothing must be in [0, 1); unfreeze-last-blocks cannot be negative")
    if args.max_train_batches is not None and args.max_train_batches < 1:
        parser.error("max-train-batches must be positive")
    if args.max_val_batches is not None and args.max_val_batches < 1:
        parser.error("max-val-batches must be positive")

    set_seed(args.seed)
    image_size = args.image_size or (300 if args.model == "efficientnet_b3" else 224)
    output_dir = Path(args.output_dir)
    destination = output_dir / "best_model.pth"
    if args.init_checkpoint and Path(args.init_checkpoint).resolve() == destination.resolve():
        parser.error("init-checkpoint and output best_model.pth must be different files")
    if destination.exists() and not args.overwrite:
        parser.error("output best_model.pth already exists; choose a new output-dir or --overwrite")
    output_dir.mkdir(parents=True, exist_ok=True)
    torch.hub.set_dir(args.torch_cache)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_dataset = OxfordBreedDataset(args.manifest, args.image_root, "train", image_size=image_size)
    val_dataset = OxfordBreedDataset(args.manifest, args.image_root, "validation", image_size=image_size)
    if train_dataset.class_names != val_dataset.class_names:
        raise ValueError("Train and validation class mappings differ")

    pin_memory = device.type == "cuda"
    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=pin_memory,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=pin_memory,
    )

    if args.unfreeze and args.unfreeze_last_blocks:
        raise ValueError("Choose either --unfreeze or --unfreeze-last-blocks, not both")

    model = build_model(
        args.model,
        len(train_dataset.class_names),
        pretrained=args.init_checkpoint is None,
        freeze_backbone=True,
    ).to(device)
    if args.init_checkpoint:
        initial = torch.load(args.init_checkpoint, map_location=device, weights_only=True)
        if initial["model_name"] != args.model:
            raise ValueError("Initial checkpoint model does not match --model")
        if initial["class_names"] != train_dataset.class_names:
            raise ValueError("Initial checkpoint classes do not match the manifest")
        if __package__:
            from .evaluate import verify_manifest_identity
        else:
            from evaluate import verify_manifest_identity
        initial_manifest = verify_manifest_identity(args.init_checkpoint, initial, args.manifest)
        if initial.get("image_size", 224) != image_size:
            raise ValueError("Initial checkpoint image size does not match this training run")
        model.load_state_dict(initial["model_state_dict"])

    if args.unfreeze:
        for parameter in model.features.parameters():
            parameter.requires_grad = True
    elif args.unfreeze_last_blocks:
        if args.unfreeze_last_blocks > len(model.features):
            raise ValueError(
                f"Cannot unfreeze {args.unfreeze_last_blocks} blocks; "
                f"model has {len(model.features)}"
            )
        for block in model.features[-args.unfreeze_last_blocks :]:
            for parameter in block.parameters():
                parameter.requires_grad = True

    criterion = nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
    parameter_groups = [
        {"params": model.classifier.parameters(), "lr": args.learning_rate},
    ]
    trainable_backbone = [
        parameter for parameter in model.features.parameters() if parameter.requires_grad
    ]
    if trainable_backbone:
        parameter_groups.append(
            {"params": trainable_backbone, "lr": args.backbone_learning_rate}
        )
    optimizer = torch.optim.AdamW(parameter_groups, weight_decay=1e-4)

    baseline_metrics = None
    best_accuracy = -1.0
    if args.init_checkpoint:
        baseline_metrics = run_epoch(model, val_loader, criterion, device,
                                     max_batches=args.max_val_batches)
        best_accuracy = baseline_metrics["accuracy"]
        # Preserve verifiable metadata even if no epoch beats the initial model.
        initial["manifest_sha256"] = initial_manifest
        torch.save(initial, destination)
        print(f"Initial checkpoint validation accuracy={best_accuracy:.4f}")

    config = vars(args).copy()
    config.update(
        {
            "device": str(device),
            "num_classes": len(train_dataset.class_names),
            "train_samples": len(train_dataset),
            "validation_samples": len(val_dataset),
            "image_size": image_size,
            "dataset_version": args.dataset_version,
            "manifest_sha256": hashlib.sha256(Path(args.manifest).read_bytes()).hexdigest(),
            "source_checkpoint_sha256": (
                hashlib.sha256(Path(args.init_checkpoint).read_bytes()).hexdigest()
                if args.init_checkpoint else None
            ),
            "python_version": sys.version.split()[0],
            "torch_version": torch.__version__,
            "torchvision_version": torchvision.__version__,
            "initial_validation_metrics": baseline_metrics,
        }
    )
    (output_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (output_dir / "class_names.json").write_text(
        json.dumps(train_dataset.class_names, indent=2), encoding="utf-8"
    )

    print(f"Device: {device}")
    print(f"Model: {args.model}")
    print(f"Train/validation: {len(train_dataset)}/{len(val_dataset)}")
    history: list[dict] = []
    scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")

    for epoch in range(1, args.epochs + 1):
        train_metrics = run_epoch(
            model,
            train_loader,
            criterion,
            device,
            optimizer=optimizer,
            max_batches=args.max_train_batches,
            scaler=scaler,
        )
        validation_metrics = run_epoch(
            model,
            val_loader,
            criterion,
            device,
            max_batches=args.max_val_batches,
        )
        record = {"epoch": epoch, "train": train_metrics, "validation": validation_metrics}
        history.append(record)
        (output_dir / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
        save_curves(history, output_dir / "training_curves.png")
        print(
            f"Epoch {epoch}/{args.epochs} | "
            f"train loss={train_metrics['loss']:.4f} acc={train_metrics['accuracy']:.4f} | "
            f"val loss={validation_metrics['loss']:.4f} "
            f"acc={validation_metrics['accuracy']:.4f} "
            f"top3={validation_metrics['top3_accuracy']:.4f} "
            f"macro_f1={validation_metrics['macro_f1']:.4f}"
        )

        if validation_metrics["accuracy"] > best_accuracy:
            best_accuracy = validation_metrics["accuracy"]
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "model_name": args.model,
                    "class_names": train_dataset.class_names,
                    "image_size": image_size,
                    "best_validation_accuracy": best_accuracy,
                    "epoch": (initial.get("epoch", 0) if args.init_checkpoint else 0) + epoch,
                    "dataset_version": args.dataset_version,
                    "manifest_sha256": config["manifest_sha256"],
                },
                output_dir / "best_model.pth",
            )
            print(f"Saved new best model: validation accuracy={best_accuracy:.4f}")


if __name__ == "__main__":
    main()
