#!/usr/bin/env bash
# Read-only cluster/HTTP checks; does not exercise write APIs or model inference.
set -euo pipefail
k=(kubectl --context=gke_ac215-508611_us-central1_furcast-demo -n furcast)
"${k[@]}" get deployments,pods,services,gateway,httproute
"${k[@]}" get events --sort-by=.lastTimestamp
python3 "$(dirname "$0")/check_public_health.py"
echo "Public BFF health verified. Login, storage, model outputs and scaling still require E2E verification."
