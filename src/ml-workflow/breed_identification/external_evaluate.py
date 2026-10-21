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

from breed_identification import PACKAGE_ROOT
from .predict import BreedPredictor

BASE = PACKAGE_ROOT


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
    parser.add_argument("--manifest", type=Path, default=BASE / "data/external_commons_v1/manifest.json")
    parser.add_argument("--checkpoint", type=Path, default=BASE / "artifacts/oxford_b3_v1/best_model.pth")
    parser.add_argument("--output-dir", type=Path, default=BASE / "outputs/external_replay")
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
    lines = ["# Oxford B3 外部照片实测报告", "",
        f"本次使用真实模型逐张重新推理，模型 SHA-256：`{predictor.model_sha256}`。",
        "模型只接收图片像素，不读取文件名或正确品种；正确标签仅用于预测后计分。", "",
        f"- 已保存照片：{len(results)} 张；计分：{len(scored)} 张；覆盖：{len(set(true))} 类。",
        "- 排除：4 张不在模型类别中、4 张与 Oxford 疑似重复、1 张外部集合内部重复。",
        "- 纠正旧统计：ID 29 与 ID 28 字节相同；原来 87 张的统计已作废，保留在 history 中。",
        f"- Top-1：{correct1}/{len(scored)} = {correct1 / len(scored):.2%}。",
        f"- Top-3：{correct3}/{len(scored)} = {correct3 / len(scored):.2%}。",
        f"- Macro F1：{metrics['macro_f1']:.2%}。", "",
        "## 必须说明的限制", "",
        "这是每类仅 1–3 张的人工便利抽样，不是随机收容所测试集。标签来自 Commons 标题/描述/分类，未核验血统。",
        "与 Oxford 的 pHash 排查只能发现近似重复，不能证明与 ImageNet 预训练数据独立。",
        "本轮未改变模型权重或按这些照片调参；修正了重复计数及手机照片 EXIF 方向处理。",
        "如果以后用这些结果调整模型，就不能再把这个集合称为未看过的盲测。",
        "37 类之外/混血/非宠物也可能得到高分；输出只能作为工作人员确认的候选建议。", "",
        "## Top-1 错误案例（全部保留）", "",
        "| ID | 来源标签 | 模型第一名 | 分数 | Top-3 包含来源标签 |",
        "|---|---|---|---:|---|"]
    for row in scored:
        if not row["top1_correct"]:
            top = row["predictions"][0]
            lines.append(f"| {row['id']} | {row['expected_breed']} | {top['breed']} | {top['probability']:.1%} | {'是' if row['top3_correct'] else '否'} |")
    lines.extend(["", "所有 95 张的逐图预测见 `predictions.csv` / `predictions.json`；对应照片、来源、作者、许可及排除理由见数据目录的 manifest 和 ATTRIBUTION。", ""])
    (args.output_dir / "REPORT_ZH.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
