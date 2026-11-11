#!/usr/bin/env bash
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$here/../../../../config/gcp.env"
project=${FURCAST_PROJECT:-$PROJECT_ID}
region=${FURCAST_REGION:-$REGION}
url=$(gcloud run services describe furcast-austin-los --project "$project" --region "$region" \
  --format='value(status.url)')
if [[ "$url" != https://* ]]; then
  echo 'No HTTPS Cloud Run service URL was returned.' >&2
  exit 1
fi

token=$(gcloud auth print-identity-token)
if [[ -z "$token" ]]; then
  echo 'No Google Cloud identity token was returned.' >&2
  exit 1
fi
authorization="Authorization: Bearer $token"

printf '\nGET %s/health\n' "$url"
curl --silent --show-error --fail --max-time 90 -H "$authorization" "$url/health"
printf '\n\nPOST %s/predict\n' "$url"
prediction=$(curl --silent --show-error --fail --max-time 90 -H "$authorization" \
  -H 'Content-Type: application/json' --data-binary "@$here/sample_request.json" "$url/predict")
printf '%s\n' "$prediction" | python3 -c '
import json
import sys

with open(sys.argv[1], encoding="utf-8") as stream:
    request = json.load(stream)
result = json.load(sys.stdin)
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
print(json.dumps(result, indent=2))
' "$here/sample_request.json"

invalid_status=$(curl --silent --show-error --max-time 30 -o /dev/null -w '%{http_code}' \
  -H "$authorization" -H 'Content-Type: application/json' --data '{}' "$url/predict")
if [[ "$invalid_status" != 422 ]]; then
  echo "Expected HTTP 422 for invalid prediction input, got $invalid_status" >&2
  exit 1
fi
printf '\nInvalid input returned HTTP %s\n' "$invalid_status"
