"""Run Adoption training, evaluation, prediction, or workflow in Docker."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[3]
IMAGE = "furcast-adoption-training:0.1.0"


def command(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "results/petfinder_adoption/preprocessing")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--stage", choices=["train", "evaluate-test", "predict", "workflow"], default="train")
    args = parser.parse_args()
    source, destination = args.data_dir.resolve(), args.run_dir.resolve()
    if not source.is_dir():
        parser.error("Prepared data is missing: results/petfinder_adoption/preprocessing.")
    if source == destination or source in destination.parents or destination in source.parents:
        parser.error("Data and experiment directories must not contain each other.")
    new_run = args.stage in {"train", "workflow"}
    if new_run and destination.exists():
        parser.error("--run-dir already exists. Choose a new experiment name.")
    if not new_run and not (destination / "models/baseline_model.joblib").is_file():
        parser.error("Train a model in --run-dir first.")
    if args.stage == "evaluate-test" and (destination / "metrics/evaluation_manifest.json").exists():
        parser.error("Test evaluation already exists. Read the saved results.")

    command("docker", "compose", "-f", "compose.yaml", "build", "adoption-train")
    image_id = command("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}",
                       capture_output=True, text=True).stdout.strip()
    paths = ["--data-dir", "/data", "--run-dir", "/outputs/run"]
    script = {"train": "train.py", "evaluate-test": "evaluate_test.py",
              "workflow": "workflow.py", "predict": "predict.py"}[args.stage]
    script_args = paths
    if args.stage == "workflow":
        script_args = paths + ["--training-dir", "/app"]
    elif args.stage == "predict":
        script_args = ["--data-dir", "/data", "--model", "/outputs/run/models/baseline_model.joblib"]

    name = f"furcast-adoption-{uuid.uuid4().hex[:12]}"
    command("docker", "create", "--name", name, "--init", "--network", "none",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--entrypoint", "/app/.venv/bin/python",
            IMAGE, script, *script_args)
    try:
        # Copy the repository data into the container without fitting preprocessing.
        command("docker", "cp", str(source), f"{name}:/data")
        if not new_run:
            command("docker", "cp", str(destination), f"{name}:/outputs/run")
        extra_script = None
        if args.stage == "workflow":
            extra_script = Path(__file__).with_name("run.py")
        elif args.stage == "predict":
            extra_script = ROOT / "src/model-deploy/adoption_prediction/predict.py"
        if extra_script:
            command("docker", "cp", str(extra_script), f"{name}:/app/{script}")

        subprocess.run(["docker", "start", "--attach", name], cwd=ROOT, check=False)
        exit_code = int(command("docker", "inspect", name, "--format", "{{.State.ExitCode}}",
                                capture_output=True, text=True).stdout.strip())
        if args.stage != "predict":
            if new_run:
                destination.mkdir(parents=True, exist_ok=False)
            # Preserve partial artifacts on failure for diagnosis.
            command("docker", "cp", f"{name}:/outputs/run/.", str(destination))
            receipt = {"image": IMAGE, "image_id": image_id, "stage": args.stage,
                       "exit_code": exit_code, "input_transport": "docker cp"}
            if extra_script:
                receipt["workflow_sha256"] = hashlib.sha256(extra_script.read_bytes()).hexdigest()
            receipt_name = "container_evaluation.json" if args.stage == "evaluate-test" else "container_execution.json"
            (destination / receipt_name).write_text(json.dumps(receipt, indent=2) + "\n")
            print(f"Artifacts: {destination}", flush=True)
        return exit_code
    finally:
        # Remove only the temporary container created by this invocation.
        subprocess.run(["docker", "rm", "--force", name], cwd=ROOT, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
