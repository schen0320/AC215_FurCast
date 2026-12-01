#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
compose=(docker compose -f compose.ms4-test.yaml)
export FURCAST_FRONTEND_URL="http://127.0.0.1:${FURCAST_MS4_TEST_PORT:-3000}"
export FURCAST_E2E_SCREENSHOT="$PWD/build/ms4-browser/dashboard-predictions.png"
export FURCAST_E2E_TIMEOUT_SCREENSHOT="$PWD/build/ms4-browser/dashboard-prediction-timeout.png"
export PYTHONPATH="$PWD/tests/ms4${PYTHONPATH:+:$PYTHONPATH}"
unset FURCAST_E2E_REAL_MODELS
mkdir -p build/ms4-browser

cleanup() {
    "${compose[@]}" logs --no-color > build/ms4-browser/compose.log || true
    "${compose[@]}" down --remove-orphans
}
trap cleanup EXIT

# All fixture workers share the gateway image. Build it once to avoid concurrent
# BuildKit exporters racing to create the same tag (containerd image store).
"${compose[@]}" build gateway firebase-bff frontend
"${compose[@]}" up --no-build --pull never -d
curl --fail --silent --show-error --retry 30 --retry-all-errors --retry-delay 2 --max-time 5 \
    "$FURCAST_FRONTEND_URL/api/v1/health" > /dev/null
"${compose[@]}" exec -T gateway python -c 'import time, urllib.request
for attempt in range(30):
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/api/ready", timeout=5).close()
        break
    except OSError:
        if attempt == 29:
            raise
        time.sleep(2)
'
python -m unittest discover -s src/frontend-app/my-app/tests/browser -p test_live_browser.py -v
"${compose[@]}" logs --no-color --no-log-prefix gateway | python -c 'import json, sys
for line in sys.stdin:
    if not line.startswith("{"):
        continue
    entry = json.loads(line)
    if entry.get("route") == "/api/predict/austin" and entry.get("status") == 504:
        print("Verified Gateway returned 504 for Austin inference")
        break
else:
    sys.exit("Expected the Gateway to return 504 for Austin inference")
'
