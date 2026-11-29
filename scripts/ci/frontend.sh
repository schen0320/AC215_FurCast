#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
repo="$PWD"
report="$repo/reports/ci/frontend"
mkdir -p "$report"
cd src/frontend-app/my-app
npm run lint 2>&1 | tee "$report/lint.log"
npm test 2>&1 | tee "$report/unit.log"
VITE_USE_MOCK=true VITE_API_BASE_URL=/api/v1 npm run build 2>&1 | tee "$report/build.log"
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort > "$report/preview.log" 2>&1 &
preview_pid=$!
trap 'kill "$preview_pid" 2>/dev/null || true; wait "$preview_pid" 2>/dev/null || true' EXIT
curl --fail --silent --show-error --retry 25 --retry-connrefused --retry-delay 1 --max-time 3 http://127.0.0.1:4173/ > /dev/null
FURCAST_FRONTEND_URL=http://127.0.0.1:4173 FURCAST_BROWSER_REPORT_DIR="$report" \
  "$repo/src/module-api/.venv/bin/python" -m unittest discover -s tests/browser -p test_mock_browser.py -v \
  2>&1 | tee "$report/browser.log"
