"""Check every shell file supplied by pre-commit without executing it."""

import subprocess
import sys

for filename in sys.argv[1:]:
    subprocess.run(["bash", "-n", filename], check=True)
