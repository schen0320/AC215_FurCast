"""One-command Oxford ingestion audit -> preprocessing/training -> evaluation."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from breed_identification import PACKAGE_ROOT, REPOSITORY_ROOT
from .audit_data import audit

BASE = PACKAGE_ROOT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=BASE / "data/oxford/image_splits.csv")
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--torch-cache", type=Path, required=True)
    parser.add_argument("--model", choices=["efficientnet_b0", "efficientnet_b3"], default="efficientnet_b3")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--smoke", action="store_true", help="Two training batches and one validation batch; no test accuracy claim")
    args = parser.parse_args()
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error("output-dir must be new or empty to preserve earlier evidence")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    log_path = args.output_dir / "pipeline.log"
    commands = []

    def run(module: str, arguments: list[str]) -> None:
        command = [sys.executable, "-u", "-m", f"breed_identification.{module}", *arguments]
        commands.append(command)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(command) + "\n")
            log.flush()
            with subprocess.Popen(command, cwd=REPOSITORY_ROOT, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") as process:
                for line in process.stdout:
                    log.write(line)
                    print(line, end="", flush=True)
                if process.wait() != 0:
                    raise RuntimeError(f"{module} failed; see {log_path}")

    audit(args.manifest, args.image_root, args.output_dir / "data_audit.json")
    shared = ["--manifest", str(args.manifest.resolve()), "--image-root", str(args.image_root.resolve())]
    train_args = [*shared, "--output-dir", str(args.output_dir.resolve()),
        "--torch-cache", str(args.torch_cache.resolve()), "--model", args.model,
        "--epochs", str(1 if args.smoke else args.epochs), "--batch-size", str(args.batch_size)]
    if args.smoke:
        train_args += ["--max-train-batches", "2", "--max-val-batches", "1"]
    run("train", train_args)
    if not args.smoke:
        common = [*shared, "--checkpoint", str((args.output_dir / "best_model.pth").resolve()),
                  "--output-dir", str(args.output_dir.resolve())]
        run("evaluate", [*common, "--batch-size", str(args.batch_size)])
        run("error_analysis", common)
    summary = {"status": "passed", "completed_at_utc": datetime.now(timezone.utc).isoformat(),
               "smoke_only": args.smoke, "commands": commands,
               "note": "Smoke weights are not a usable trained model" if args.smoke else "Training selected by validation; final test used only after training"}
    (args.output_dir / "pipeline_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
