"""Offline manifest -> verified photos -> real model -> scored report pipeline."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sklearn.metrics import classification_report, f1_score

from breed_identification import EXTERNAL_PHOTOS_ROOT, PRODUCT_MODEL_ROOT, REPOSITORY_ROOT
from .predict import BreedPredictor

BASE = REPOSITORY_ROOT


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_collection(manifest: Path) -> tuple[list[dict], dict]:
    version = json.loads(manifest.with_name("dataset_version.json").read_text(encoding="utf-8"))
    if sha256(manifest) != version["manifest_sha256"]:
        raise ValueError("External manifest does not match its frozen dataset version")
    records = json.loads(manifest.read_text(encoding="utf-8"))
    ids, scored_hashes = set(), set()
    for row in records:
        if row["id"] in ids:
            raise ValueError("Duplicate image ID")
        ids.add(row["id"])
        path = (manifest.parent / row["path"]).resolve()
        if not path.is_relative_to(manifest.parent.resolve()):
            raise ValueError("Photo path escapes the collection")
        if sha256(path) != row["sha256"]:
            raise ValueError(f"Photo hash mismatch: {path}")
        if row["eligible"]:
            if row["exclusion_reasons"] or row["sha256"] in scored_hashes:
                raise ValueError("Scored sample contains an exclusion or internal duplicate")
            scored_hashes.add(row["sha256"])
    if len(records) != version["downloaded"] or len(scored_hashes) != version["scored"]:
        raise ValueError("Collection counts differ from frozen version")
    return records, version


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=EXTERNAL_PHOTOS_ROOT / "manifest.json")
    parser.add_argument("--checkpoint", type=Path, default=PRODUCT_MODEL_ROOT / "best_model.pth")
    parser.add_argument("--output-dir", type=Path, default=BASE / "results/breed_identification/experiments/external_eval_v1")
    args = parser.parse_args()
    if (args.output_dir / "metrics.json").exists():
        parser.error("Choose a new output-dir; do not overwrite an evaluated run")
    records, version = load_collection(args.manifest)
    print(f"INGEST: {len(records)} photos verified by SHA-256; {version['scored']} eligible", flush=True)
    predictor = BreedPredictor(args.checkpoint)
    for row in records:
        if row["eligible"] and row["expected_breed"] not in predictor.class_names:
            raise ValueError("Scored label is outside checkpoint classes")
    results = []
    for index, row in enumerate(records, start=1):
        # Only pixels enter the model. Expected labels are used AFTER inference.
        prediction = predictor.predict_path(args.manifest.parent / row["path"])
        top = prediction["predictions"]
        results.append({**row, "predictions": top,
            "top1_correct": top[0]["breed"] == row["expected_breed"] if row["eligible"] else None,
            "top3_correct": row["expected_breed"] in [p["breed"] for p in top] if row["eligible"] else None})
        if index % 10 == 0 or index == len(records):
            print(f"INFERENCE: {index}/{len(records)}", flush=True)
    scored = [r for r in results if r["eligible"]]
    true = [r["expected_breed"] for r in scored]
    predicted = [r["predictions"][0]["breed"] for r in scored]
    correct1 = sum(r["top1_correct"] for r in scored)
    correct3 = sum(r["top3_correct"] for r in scored)
    metrics = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": version["dataset_version"], "manifest_sha256": sha256(args.manifest),
        "model_sha256": predictor.model_sha256, "model_version": predictor.model_version,
        "matches_original_frozen_model": predictor.model_sha256 == version["frozen_model_sha256"],
        "downloaded": len(results), "scored": len(scored), "excluded": len(results) - len(scored),
        "covered_classes": len(set(true)), "top1_correct": correct1, "top3_correct": correct3,
        "top1_accuracy": correct1 / len(scored), "top3_accuracy": correct3 / len(scored),
        "macro_f1": float(f1_score(true, predicted, labels=predictor.class_names, average="macro", zero_division=0)),
        "per_class_counts": dict(sorted(Counter(true).items())),
        "limitations": [version["label_policy"], version["sampling_policy"],
            "pHash screening is approximate, not proof of independent sampling.",
            "Softmax scores are not calibrated probabilities; model forces one of 37 classes.",
            "After inspecting this report, this collection is a development check, not a future untouched holdout."],
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result_file = args.output_dir / "predictions.json"
    result_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    metrics["predictions_sha256"] = sha256(result_file)
    (args.output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    report = classification_report(true, predicted, labels=predictor.class_names, output_dict=True, zero_division=0)
    (args.output_dir / "classification_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (args.output_dir / "predictions.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "photo_path", "expected_breed", "eligible", "exclusion", "top1", "top1_score", "top2", "top2_score", "top3", "top3_score", "top1_correct", "top3_correct", "source_page"])
        for row in results:
            pred = row["predictions"]
            writer.writerow([row["id"], row["path"], row["expected_breed"], row["eligible"], ";".join(row["exclusion_reasons"]),
                *[value for p in pred for value in (p["breed"], p["probability"])],
                row["top1_correct"], row["top3_correct"], row["source_page"]])
    lines = ["# Oxford B3 External Photo Evaluation", "",
        f"Each photo was re-scored with the saved model. Model SHA-256: `{predictor.model_sha256}`.",
        "The model receives image pixels only; filenames and true labels are used only after prediction for scoring.", "",
        f"- Photos retained: {len(results)}; eligible for scoring: {len(scored)}; represented classes: {len(set(true))}.",
        "- Excluded: four out-of-class photos, four possible Oxford duplicates, and one duplicate within the external collection.",
        "- The old count of 87 scored photos double-counted IDs 28 and 29, which are byte-identical; the corrected count is 86.",
        f"- Top-1: {correct1}/{len(scored)} = {correct1 / len(scored):.2%}.",
        f"- Top-3: {correct3}/{len(scored)} = {correct3 / len(scored):.2%}.",
        f"- Macro F1: {metrics['macro_f1']:.2%}.", "",
        "## Limitations", "",
        "This is a convenience sample of one to three photos per class, not a random shelter test set. Labels come from Commons titles, descriptions, or categories and are not pedigree-verified.",
        "Perceptual-hash checks can find likely duplicates with Oxford but cannot prove independence from ImageNet pretraining data.",
        "The model weights were not changed or tuned on these photos. This run corrected duplicate counting and mobile-photo EXIF orientation handling.",
        "If these results are later used to change the model, this collection must no longer be described as an unseen blind holdout.",
        "Photos outside the 37 classes, mixed-breed animals, and non-pets can still receive high scores; predictions are candidates for staff review only.", "",
        "## Top-1 errors", "",
        "| ID | Source label | Top prediction | Score | Source label in Top 3 |",
        "|---|---|---|---:|---|"]
    for row in scored:
        if not row["top1_correct"]:
            top = row["predictions"][0]
            lines.append(f"| {row['id']} | {row['expected_breed']} | {top['breed']} | {top['probability']:.1%} | {'Yes' if row['top3_correct'] else 'No'} |")
    lines.extend(["", "Per-photo predictions for all 95 retained images are in `predictions.csv` and `predictions.json`. The data manifest and `ATTRIBUTION.md` list sources, authors, licenses, and exclusion reasons.", ""])
    (args.output_dir / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
