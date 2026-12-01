#!/bin/bash
set -euo pipefail
export HOME=/root
export DOCKER_CONFIG=/var/lib/furcast/docker-config
install -d -m 0700 "$DOCKER_CONFIG"
systemctl start docker
docker-credential-gcr configure-docker --registries "$FURCAST_REGISTRY"

# Pull before removing any existing container. Ignore absent roles during first boot.
for attempt in 1 2 3 4 5; do
  if docker pull "$FURCAST_IMAGE"; then break; fi
  if [[ "$attempt" == 5 ]]; then exit 1; fi
  sleep "$((attempt * 10))"
done

docker container rm -f furcast-inference >/dev/null 2>&1 || true
model_volume=()
if [[ "$FURCAST_ROLE" != gateway ]]; then
  install -d -m 0750 -o 65532 -g 65532 /var/lib/furcast/models
  model_volume=(--mount "type=bind,source=/var/lib/furcast/models,target=/models")
fi

docker run -d --name furcast-inference --init --restart unless-stopped \
  --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges \
  --publish 8080:8080 --log-driver gcplogs \
  --env-file /var/lib/furcast/service.env "${model_volume[@]}" "$FURCAST_IMAGE"
