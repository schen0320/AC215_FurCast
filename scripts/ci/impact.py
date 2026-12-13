"""Conservative CI selection: changed paths plus downstream dependencies.

No third-party dependency. Unknown paths/diff failures select everything.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess

JOBS = ("frontend", "backend", "infrastructure", "austin-model", "images", "training", "application", "breed-model")
TARGETS = ("gateway", "breed", "pawpularity", "austin")
TRAINING = ("preprocessing", "photo-training")
FINAL_BRANCHES = {"milestone4", "milestone5", "main"}


def select(paths, full=False, reason="changed paths", require_api=False):
    selected, images, training = set(), set(), set()
    reasons = []
    for path in paths:
        path = path.removeprefix("./")
        if path.startswith(("docs/ms4/", "src/frontend-app/docs/")):
            selected.update(("frontend", "backend"))
        elif path.startswith("docs/") or path.endswith("README.md"):
            continue
        elif path.startswith("src/frontend-app/my-app/"):
            selected.add("frontend")
        elif path.startswith("src/frontend-app/"):
            selected.add("backend")
            images.add("gateway")
        elif path.startswith(("src/firebase-bff/", "infrastructure/firebase/", "tests/ms4/")):
            selected.update(("backend", "frontend", "application", "infrastructure"))
        elif path.startswith("ops/monitoring/evidence/") and Path(path).suffix.lower() in {".png", ".jpg", ".jpeg"}:
            continue  # Alert screenshots are documentation; full runs still select every job.
        elif path.startswith("ops/monitoring/"):
            selected.add("backend")
        elif path.startswith(("src/data-collector/", "src/common/")):
            selected.update(("austin-model", "backend"))  # Backend runs the offline collector container.
        elif path.startswith("infrastructure/"):
            selected.add("infrastructure")
        elif path.startswith("containers/e2e/breed"):
            selected.add("breed-model")
        elif path.startswith("src/module-api/"):
            selected.add("backend")
            if path in {"src/module-api/pyproject.toml", "src/module-api/uv.lock"}:
                selected.add("frontend")  # Browser tooling shares this environment.
            images.update(TARGETS)  # Shared web environment copied by every target.
        elif path.startswith("src/distributed-inference/"):
            selected.add("backend")
            if path.startswith("src/distributed-inference/breed-runtime/"):
                images.add("breed")
                selected.add("breed-model")
            else:
                images.update(TARGETS)
        elif path.startswith("src/deploy/cloud-run/austin/") or any(
            path.startswith(f"src/{stage}/austin_los/")
            for stage in ("data-processor", "model-training", "model-deploy", "ml-workflow")
        ):
            selected.update(("backend", "austin-model"))
            images.add("austin")
        elif any(
            path.startswith(f"src/{stage}/breed_identification/")
            for stage in ("data-processor", "model-training", "model-deploy", "ml-workflow")
        ):
            selected.add("backend")
            images.add("breed")
            selected.add("breed-model")
        elif any(
            path.startswith(f"src/{stage}/pawpularity/")
            for stage in ("data-processor", "model-training", "model-deploy", "ml-workflow")
        ):
            selected.add("backend")
            images.add("pawpularity")
            training.update(("preprocessing", "photo-training"))
        elif any(
            path.startswith(f"src/{stage}/adoption_prediction/")
            for stage in ("data-processor", "model-training", "model-deploy", "ml-workflow")
        ):
            continue  # Retired PetFinder workstream; shared legacy adapter tests remain.
        else:
            # Shared Compose, configs, CI, collectors, unknown files: fail safe.
            full = True
            reasons.append(f"shared or unmapped: {path}")
    if require_api:
        selected.add("backend")
    if full:
        selected.update(JOBS)
        images.update(TARGETS)
        training.update(TRAINING)
    if selected.intersection({"frontend", "backend", "austin-model"}):
        selected.add("application")
    if images:
        selected.add("images")
    if training:
        selected.add("training")
    return {
        "full": full,
        "reason": reason,
        "details": reasons,
        "paths": paths,
        "jobs": {job: job in selected for job in JOBS},
        "images": [name for name in TARGETS if name in images],
        "training": [name for name in TRAINING if name in training],
    }


def event_diff(event_name, event, ref, git=subprocess.check_output):
    """Return (paths, full, reason). Tests inject git to check event edge cases."""
    branch = ref.removeprefix("refs/heads/")
    target = event.get("pull_request", {}).get("base", {}).get("ref")
    if event_name in {"workflow_dispatch", "merge_group"}:
        return [], True, event_name
    if event_name == "pull_request":
        return [], True, "every PR runs all container and API checks"
    if branch in FINAL_BRANCHES or target in FINAL_BRANCHES:
        return [], True, "final branch or PR targeting final branch"
    try:
        if event_name == "pull_request":
            base = event["pull_request"]["base"]["sha"]
            head = event["pull_request"]["head"]["sha"]
            base = git(["git", "merge-base", base, head], text=True).strip()
        elif event_name == "push":
            base, head = event["before"], event["after"]
            if not base.strip("0") or not head.strip("0"):
                return [], True, "new/deleted branch has no reliable diff"
        else:
            return [], True, "unsupported event"
        raw = git(["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"])
        return raw.decode().rstrip("\0").split("\0") if raw else [], False, "git diff"
    except (KeyError, subprocess.CalledProcessError, OSError):
        return [], True, "diff unavailable; fail-safe full run"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", nargs="*")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--plan", default="reports/ci/plan.json")
    args = parser.parse_args()
    if args.files is not None or args.full:
        paths, full, reason = args.files or [], args.full, "local explicit selection"
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        paths, full, reason = event_diff(os.environ["GITHUB_EVENT_NAME"], event, os.getenv("GITHUB_REF", ""))
    plan = select(paths, full, reason, require_api=os.getenv("GITHUB_EVENT_NAME") == "pull_request")
    destination = Path(args.plan)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(plan, indent=2) + "\n")
    print(json.dumps(plan, indent=2))
    if output := os.getenv("GITHUB_OUTPUT"):
        with Path(output).open("a") as stream:
            for job, enabled in plan["jobs"].items():
                stream.write(f"{job}={str(enabled).lower()}\n")
            stream.write("image-matrix=" + json.dumps({"target": plan["images"] or ["gateway"]}) + "\n")
            stream.write("training-matrix=" + json.dumps({"component": plan["training"] or ["preprocessing"]}) + "\n")
            stream.write("expected=" + json.dumps(plan["jobs"]) + "\n")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a") as stream:
            stream.write("## CI selection\n\n```json\n" + json.dumps(plan, indent=2) + "\n```\n")


if __name__ == "__main__":
    main()
