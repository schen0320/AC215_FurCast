#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Match bind-mount ownership on native Linux as well as Docker Desktop.
export FURCAST_UID="${FURCAST_UID:-$(id -u)}"
export FURCAST_GID="${FURCAST_GID:-$(id -g)}"
export RUN_ID="${RUN_ID:-team-$(date -u +%Y%m%dT%H%M%SZ)-$$}"
case "$RUN_ID" in .|..|*/*) echo 'RUN_ID must be one directory name' >&2; exit 2;; esac
export DATA_ROOT="${DATA_ROOT:-$PWD/artifacts/team-inputs}"
export SOURCE_ROOT="${SOURCE_ROOT:-$PWD/artifacts/drive-handoff/starter}"
export TEAM_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT:-$PWD/artifacts/$RUN_ID}"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-furcast-$(printf '%s' "$RUN_ID" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_-' '-')}"
if [[ -e "$TEAM_OUTPUT_ROOT" ]]; then echo 'Choose a new RUN_ID/output directory' >&2; exit 2; fi
python3 scripts/sync_team_sources.py
for path in "${ADOPTION_DATA_DIR:-$DATA_ROOT/prepared/petfinder_adoption}" "$SOURCE_ROOT/raw/pyqf-r2dc.json" "$SOURCE_ROOT/raw/gsvs-ypi7.json"; do
  if [[ ! -e "$path" ]]; then echo "Missing input: $path" >&2; exit 2; fi
done
export INCLUDE_PAWPULARITY="${INCLUDE_PAWPULARITY:-1}"
case "$INCLUDE_PAWPULARITY" in 0|1) ;; *) echo 'INCLUDE_PAWPULARITY must be 0 or 1' >&2; exit 2;; esac
build_services=(breed-evaluate adoption austin-train)
services=(breed-evaluate adoption austin-preprocessing austin-eda austin-train austin-evaluate)
if [[ "$INCLUDE_PAWPULARITY" == 1 ]]; then
  if [[ -z "${PAWPULARITY_BUNDLE:-}" && ! -f artifacts/pawpularity-data-latest.json && ! -d artifacts/pawpularity/FurCast_Pawpularity_Processed_v1 ]]; then
    export PAWPULARITY_RAW_ZIP="${PAWPULARITY_RAW_ZIP:-$PWD/artifacts/pawpularity-download/delivery.download}"
    if [[ -f "$PAWPULARITY_RAW_ZIP" ]]; then
      TEAM_OUTPUT_ROOT="$PWD/artifacts/pawpularity-data-$RUN_ID" bash scripts/prepare_pawpularity_bundle.sh
    fi
  fi
  paw_config="$(python3 scripts/pawpularity_setup.py)"
  PAWPULARITY_BUNDLE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["bundle"])' "$paw_config")"
  PAWPULARITY_MODEL_DIR="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["model_dir"])' "$paw_config")"
  PAWPULARITY_MODE="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["mode"])' "$paw_config")"
  export PAWPULARITY_BUNDLE PAWPULARITY_MODEL_DIR PAWPULARITY_MODE
  build_services+=(pawpularity)
  services+=(pawpularity)
fi
export RUN_PREPROCESSING="${RUN_PREPROCESSING:-1}"
case "$RUN_PREPROCESSING" in
  1)
    if [[ "${ADOPTION_PREPROCESS_MODE:-prepared}" != prepared ]]; then
      echo "Run raw Adoption preparation separately, then select its reviewed data with ADOPTION_DATA_DIR." >&2; exit 2
    fi
    PREPROCESS_OUTPUT_ROOT="${TEAM_OUTPUT_ROOT}-preprocessing" bash scripts/run_preprocessing.sh
    ;;
  0) ;;
  *) echo "RUN_PREPROCESSING must be 0 or 1" >&2; exit 2;;
esac
TEAM_MODE="$(python3 scripts/team_run_setup.py)"
export TEAM_MODE
if [[ "$RUN_PREPROCESSING" == 1 ]]; then
  python3 -c 'import json,os; from pathlib import Path; p=Path(os.environ["TEAM_OUTPUT_ROOT"])/"team_run.json"; d=json.loads(p.read_text()); d["preprocessing_output"]=os.environ["TEAM_OUTPUT_ROOT"]+"-preprocessing"; p.write_text(json.dumps(d,indent=2))'
fi
TEAM_MODELS_ROOT="$(python3 -c 'import json,os; from pathlib import Path; print(json.loads((Path(os.environ["TEAM_OUTPUT_ROOT"])/"team_run.json").read_text())["models_root"])')"
export TEAM_MODELS_ROOT
echo "Actual team models: $TEAM_MODE"
mkdir -p "$TEAM_OUTPUT_ROOT/austin" "$TEAM_OUTPUT_ROOT/breed"
cp team_sources.json "$TEAM_OUTPUT_ROOT/team_sources.json"
compose() { docker compose -f compose.yaml "$@"; }
save_evidence() {
  result=$?
  compose logs --no-color > "$TEAM_OUTPUT_ROOT/containers.log" 2>&1 || true
  compose ps -a > "$TEAM_OUTPUT_ROOT/container-status.txt" 2>&1 || true
  echo "Team baselines: $RUN_ID; project: $COMPOSE_PROJECT_NAME; exit: $result; evidence: $TEAM_OUTPUT_ROOT"
}
trap save_evidence EXIT
compose config --quiet
compose build "${build_services[@]}" 2>&1 | tee "$TEAM_OUTPUT_ROOT/build.log"
compose up -d "${services[@]}"
failed=0
for service in "${services[@]}"; do
  cid="$(compose ps -aq "$service")"
  if [[ -z "$cid" ]]; then echo "Missing: $service" >&2; failed=1; continue; fi
  code="$(docker wait "$cid")"
  if [[ "$code" != 0 ]]; then echo "$service failed: $code" >&2; failed=1; fi
done
if [[ "$failed" == 0 && "$INCLUDE_PAWPULARITY" == 1 ]]; then
  python3 -c 'import json,os; from pathlib import Path; model=Path(os.environ["TEAM_OUTPUT_ROOT"])/"pawpularity/model"; Path("artifacts/pawpularity-latest.json").write_text(json.dumps({"model_dir":str(model.resolve())},indent=2))'
fi
if [[ "$failed" == 0 ]]; then
  python3 -c 'import json,os; from pathlib import Path; p=Path(os.environ["TEAM_OUTPUT_ROOT"])/"team_run.json"; data=json.loads(p.read_text()); data["status"]="succeeded"; p.write_text(json.dumps(data,indent=2)); Path("artifacts/team-latest.json").write_text(json.dumps(data,indent=2))'
fi
exit "$failed"
