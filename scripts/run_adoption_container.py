#!/usr/bin/env python3
"""Run the training image without requiring Docker Desktop host-folder sharing."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

REPO = Path(__file__).resolve().parents[1]
IMAGE = "furcast-adoption-training:0.1.0"


def command(*args, **kwargs):
    return subprocess.run(args, cwd=REPO, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    source, destination = args.data_dir.resolve(), args.output_dir.resolve()
    if source == destination or source in destination.parents:
        parser.error("The output directory must be outside the input directory.")
    snapshot = REPO / "src/model-training/adoption_training/snapshot.json"
    files = json.loads(snapshot.read_text())["input_sha256"]
    missing = [name for name in files if not (source / name).is_file()]
    if missing:
        parser.error(f"Missing prepared files: {', '.join(missing)}")
    destination.mkdir(parents=True, exist_ok=True)
    # Build only code and dependencies; copy inputs into this run's container later.
    command("docker", "compose", "-f", "docker-compose.yml", "build", "model-training")
    image_id = command("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}",
                       capture_output=True, text=True).stdout.strip()
    name = f"furcast-adoption-{uuid.uuid4().hex[:12]}"
    created = False
    try:
        command("docker", "create", "--name", name, IMAGE,
                "--data-dir", "/data", "--output-dir", "/outputs")
        created = True
        # No source files are changed, collected, extracted, or preprocessed.
        with tempfile.TemporaryDirectory(prefix="furcast-adoption-input-") as temporary:
            staged = Path(temporary) / "data"
            staged.mkdir()
            for filename in files:
                shutil.copyfile(source / filename, staged / filename)
            command("docker", "cp", str(staged), f"{name}:/data")
        subprocess.run(["docker", "start", "--attach", name], cwd=REPO, check=False)
        # Inspect the container exit status explicitly; docker start alone is not sufficient.
        exit_code = int(command("docker", "inspect", name, "--format", "{{.State.ExitCode}}",
                                capture_output=True, text=True).stdout.strip())
        with tempfile.TemporaryDirectory(prefix=".container-export-", dir=destination) as temporary:
            command("docker", "cp", f"{name}:/outputs/.", temporary)
            for run_dir in Path(temporary).iterdir():
                if not run_dir.is_dir() or not run_dir.name.startswith("petfinder_"):
                    raise RuntimeError(f"Unexpected container output: {run_dir.name}")
                receipt = {
                    "image": IMAGE, "image_id": image_id, "exit_code": exit_code,
                    "input_transport": "docker cp; prepared files copied unchanged",
                }
                (run_dir / "container_execution.json").write_text(json.dumps(receipt, indent=2) + "\n")
                final = destination / run_dir.name
                if final.exists():
                    raise FileExistsError(f"Refusing to overwrite {final}")
                shutil.move(str(run_dir), final)
                print(f"Host artifacts: {final}", flush=True)
        return exit_code
    finally:
        if created:
            # Remove only the uniquely named container created by this invocation.
            subprocess.run(["docker", "rm", "--force", name], cwd=REPO, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
