"""Wait briefly for public routing to converge after Kubernetes rollouts."""

import json
import time
from urllib.error import URLError
from urllib.request import urlopen

URL = "https://furcast.dpdns.org/api/v1/health"


def wait_healthy(url=URL, *, attempts=12, interval=5, request_timeout=10):
    """Require HTTP 200 and status=ok; persistent failures still fail the release."""
    if attempts < 1 or interval < 0 or request_timeout <= 0:
        raise ValueError("Invalid health-check retry settings")
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(url, timeout=request_timeout) as response:
                if response.status != 200:
                    raise ValueError(f"Unexpected HTTP status {response.status}")
                payload = json.load(response)
                if not isinstance(payload, dict) or payload.get("status") != "ok":
                    raise ValueError("Public response must contain status=ok")
            print(f"Public health passed on attempt {attempt}/{attempts}", flush=True)
            return payload
        except (OSError, URLError, ValueError) as error:
            last_error = error
            print(f"Public health attempt {attempt}/{attempts} failed: {error}", flush=True)
            if attempt < attempts:
                time.sleep(interval)
    raise RuntimeError(f"Public health failed after {attempts} attempts") from last_error


if __name__ == "__main__":
    wait_healthy()
