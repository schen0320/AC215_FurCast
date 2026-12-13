"""Test-only HTTP application: real CLI adapter, deterministic worker, no weights.

This file is not copied into the runtime Docker image.
"""
from pathlib import Path
import subprocess
import sys

from app import create_app
from backends import CLIBackends


def fixture_runner(command, **kwargs):
    return subprocess.run(
        [sys.executable, str(Path(__file__).with_name("fixture_worker.py")), *command[1:]],
        **kwargs,
    )


app = create_app(CLIBackends(fixture_runner))
