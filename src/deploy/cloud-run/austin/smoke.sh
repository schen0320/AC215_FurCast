#!/usr/bin/env bash
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/../../../../config/gcp.env"
project=${FURCAST_PROJECT:-$PROJECT_ID}
region=${FURCAST_REGION:-$REGION}
url=${FURCAST_URL:-}
if [[ -z "$url" ]]; then
  url=$(gcloud run services describe furcast-austin-los --project "$project" --region "$region" \
    --format='value(status.url)')
fi
if [[ "$url" != https://* ]]; then
  echo 'No HTTPS Cloud Run service URL was returned.' >&2
  exit 1
fi

access=${FURCAST_ACCESS:-private}
headers=()
case "$access" in
  private)
    token=$(gcloud auth print-identity-token)
    if [[ -z "$token" ]]; then
      echo 'No Google Cloud identity token was returned.' >&2
      exit 1
    fi
    headers=(-H "Authorization: Bearer $token")
    ;;
  public) ;;
  *) echo 'Set FURCAST_ACCESS to public or private.' >&2; exit 2 ;;
esac

printf '\nGET %s/health\n' "$url"
health=$(curl --silent --show-error --fail --max-time 90 "${headers[@]}" "$url/health")
printf '%s\n' "$health"

responses=$(mktemp -d)
trap 'rm -f -- "$responses/predict.json" "$responses/adoption.json" "$responses/remaining-stay.json"; rmdir -- "$responses"' EXIT
for endpoint in predict predict/adoption predict/remaining-stay; do
  printf '\nPOST %s/%s\n' "$url" "$endpoint"
  curl --silent --show-error --fail --max-time 90 "${headers[@]}" \
    -H 'Content-Type: application/json' --data-binary "@$here/sample_request.json" \
    "$url/$endpoint" > "$responses/${endpoint##*/}.json"
done

python3 - "$here/sample_request.json" "$responses" "$health" <<'PY'
import json
import sys
from pathlib import Path

request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
responses = Path(sys.argv[2])
result = json.loads((responses / "predict.json").read_text())
p = result["p_adopt_next30"]
stay = result["remaining_stay"]
beyond = stay["exceeds_prediction_window"]
day = request["days_in_shelter"]
if not (result["episode_id"] == request["episode_id"] and result["days_in_shelter"] == day
        and result["horizon_days"] == 30 and type(p) in (int, float) and 0 <= p <= 1
        and stay["statistic"] == "median" and stay["endpoint"] == "any_exit"
        and type(beyond) is bool
        and ((beyond and stay["estimated_days"] is None and stay["lower_bound_days"] == 90 - day)
             or (not beyond and type(stay["estimated_days"]) is int
                 and 0 <= stay["estimated_days"] <= 90 - day and stay["lower_bound_days"] is None))):
    raise SystemExit("Cloud Run prediction failed Austin output validation")
if json.loads(sys.argv[3]) != {"status": "ready"}:
    raise SystemExit("Cloud Run readiness response did not report ready")
for endpoint, keys in (
    ("adoption", ("episode_id", "days_in_shelter", "horizon_days", "p_adopt_next30")),
    ("remaining-stay", ("episode_id", "days_in_shelter", "remaining_stay")),
):
    response = json.loads((responses / f"{endpoint}.json").read_text())
    if response != {key: result[key] for key in keys}:
        raise SystemExit(f"/predict/{endpoint} did not match /predict")
    print(f"/predict/{endpoint} {json.dumps(response)}")
print(f"/predict {json.dumps(result)}")
PY

invalid_status=$(curl --silent --show-error --max-time 30 -o /dev/null -w '%{http_code}' \
  "${headers[@]}" -H 'Content-Type: application/json' --data '{}' "$url/predict")
if [[ "$invalid_status" != 422 ]]; then
  echo "Expected HTTP 422 for invalid prediction input, got $invalid_status" >&2
  exit 1
fi
printf '\nInvalid input returned HTTP %s\n' "$invalid_status"

if [[ "$access" == private ]]; then
  anonymous_status=$(curl --silent --show-error --max-time 30 -o /dev/null -w '%{http_code}' "$url/health")
  if [[ "$anonymous_status" != 401 && "$anonymous_status" != 403 ]]; then
    echo "Expected HTTP 401 or 403 without authentication, got $anonymous_status" >&2
    exit 1
  fi
  printf 'Unauthenticated request returned HTTP %s\n' "$anonymous_status"
else
  printf 'Public smoke test passed without credentials\n'
fi
