"""Real TCP -> uvicorn -> production API/adapter -> fixture subprocess.

No browser, model weights, GCS, or production deployment are tested here.
"""
import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def live_api():
    report = ROOT / "reports/ci/module-api"
    report.mkdir(parents=True, exist_ok=True)
    # Hold the listening socket until the child inherits it, avoiding a port race.
    with socket.socket() as listener, (report / "http-server.log").open("w") as log:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        port = listener.getsockname()[1]
        environment = os.environ.copy()
        environment["PYTHONPATH"] = os.pathsep.join([
            str(ROOT / "src/module-api"), str(ROOT / "src/module-api/tests")
        ])
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "http_fixture:app", "--fd", str(listener.fileno())],
            cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            pass_fds=(listener.fileno(),),
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False) as client:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        pytest.fail("HTTP server exited; see reports/ci/module-api/http-server.log")
                    try:
                        response = client.get("/health")
                        if response.status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.2)
                else:
                    pytest.fail("HTTP server readiness timeout; see http-server.log")
                yield client
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_live_adoption_and_worker_failure(live_api):
    response = live_api.post("/predict/adoption-speed", json={"row": 7})
    assert response.status_code == 200
    assert response.json() == {
        "split": "validation", "matrix_row": 7, "p_slow": 0.75,
        "threshold": 0.6, "predicted_slow": 1,
    }
    assert live_api.post("/predict/adoption-speed", json={"row": -1}).status_code == 422
    response = live_api.post("/predict/adoption-speed", json={"row": 999})
    assert response.status_code == 503
    assert response.json() == {"detail": "Model inference unavailable"}


@pytest.mark.parametrize("route,field", [
    ("/predict/pawpularity", "display_score_1_100"),
    ("/predict/breed", "predictions"),
])
def test_live_upload(live_api, route, field):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, format="PNG")
    response = live_api.post(route, files={"file": ("pet.png", buffer.getvalue(), "image/png")})
    assert response.status_code == 200
    expected = 55.5 if field == "display_score_1_100" else [{"breed": "pug", "probability": 0.9}]
    assert response.json()[field] == expected
    assert live_api.post(route, files={"file": ("bad.png", b"invalid", "image/png")}).status_code == 400
