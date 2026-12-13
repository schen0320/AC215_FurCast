"""Train, validate, and evaluate the frozen model on internal test data."""

import argparse
from pathlib import Path
import subprocess
import sys

TRAINING = Path(__file__).resolve().parent.parent.parent / "model-training/adoption_prediction"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--training-dir", type=Path, default=TRAINING,
                        help="Directory containing train.py and evaluate_test.py.")
    parser.add_argument("--evaluate-test", action=argparse.BooleanOptionalAction, default=True,
                        help="Evaluate internal test by default; use --no-evaluate-test for development.")
    parser.add_argument("--plots", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    paths = ["--data-dir", str(args.data_dir.resolve()), "--run-dir", str(args.run_dir.resolve())]

    # Stop immediately if training fails; never evaluate an incomplete model.
    plot_option = "--plots" if args.plots else "--no-plots"
    subprocess.run([sys.executable, "train.py", *paths, plot_option], cwd=args.training_dir, check=True)
    if args.evaluate_test:
        subprocess.run([sys.executable, "evaluate_test.py", *paths], cwd=args.training_dir, check=True)
    print(f"Artifacts: {args.run_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()
