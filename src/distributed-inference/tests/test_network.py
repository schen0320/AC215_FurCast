"""Exercise real TCP forwarding using separate gateway and backend processes."""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image

from prediction_schema import PredictionOutput

REPO = Path(__file__).resolve().parents[3]
AUSTIN_SAMPLE = REPO / "src/deploy/cloud-run/austin/sample_request.json"


def open_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LiveNetwork(unittest.TestCase):
    @classmethod
    def start(cls, role, *, port=None, **environment):
        port = open_port() if port is None else port
        log_dir = os.environ.get("FURCAST_CI_NETWORK_LOG_DIR")
        if log_dir:
            Path(log_dir).mkdir(parents=True, exist_ok=True)
        output = tempfile.NamedTemporaryFile(mode="w+", dir=log_dir, prefix=f"{role}-", suffix=".log", delete=not bool(log_dir))
        cls.addClassCleanup(output.close)
        target = "furcast_serving.gateway:app" if role == "gateway" else "fixture_apps:app"
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", target, "--host", "127.0.0.1",
             "--port", str(port), "--no-access-log"],
            env={**os.environ, "FIXTURE_MODEL": role, **environment}, stdout=output, stderr=output,
        )
        cls.addClassCleanup(cls.stop, process)
        url = f"http://127.0.0.1:{port}"
        path = "/api/health" if role == "gateway" else "/ready"
        for _ in range(120):
            if process.poll() is not None:
                break
            try:
                if cls.client.get(url + path, timeout=0.25).status_code == 200:
                    return process, port, output
            except httpx.TransportError:
                pass
            time.sleep(0.05)
        raise RuntimeError(f"{role} failed to become ready: {Path(output.name).read_text()}")

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    @classmethod
    def setUpClass(cls):
        cls.client = httpx.Client(trust_env=False)
        cls.addClassCleanup(cls.client.close)
        cls.backends = {model: cls.start(model) for model in ("breed", "pawpularity", "adoption-speed", "austin")}
        urls = {f"{model.upper().replace('-', '_')}_BACKEND_URL": f"http://127.0.0.1:{item[1]}"
                for model, item in cls.backends.items()}
        cls.gateway, port, cls.gateway_log = cls.start("gateway", GATEWAY_DEADLINE_SECONDS="0.8", **urls)
        cls.url = f"http://127.0.0.1:{port}"
        png = io.BytesIO()
        Image.new("RGB", (8, 8)).save(png, format="PNG")
        cls.png = png.getvalue()

    def upload(self, route, data=None, content_type="image/png"):
        return self.client.post(self.url + route, files={"file": ("pet.png", self.png if data is None else data,
                                                                 content_type)})

    def test_multipart_and_frontend_contract(self):
        page = self.client.get(self.url + "/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("fetch('/predict-breed'", page.text)
        result = self.upload("/predict-breed")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["dataset_version"], f"fixture-bytes-{len(self.png)}")
        request_id = result.headers["x-request-id"]
        backend_log = self.backends["breed"][2]
        # Log lines are flushed after responses, so allow the two processes to finish writing.
        for _ in range(25):
            gateway_text = Path(self.gateway_log.name).read_text()
            backend_text = Path(backend_log.name).read_text()
            if request_id in gateway_text and request_id in backend_text:
                break
            time.sleep(0.02)
        self.assertIn(request_id, gateway_text)
        self.assertIn(request_id, backend_text)

    def test_validation_and_stable_error_messages(self):
        self.assertEqual(self.upload("/api/predict/breed", b"not an image").status_code, 400)
        self.assertEqual(self.upload("/api/predict/breed", content_type="text/plain").status_code, 415)
        self.assertEqual(self.upload("/api/predict/breed", b"x" * (8 * 1024 * 1024 + 1)).status_code, 413)
        def chunks():
            yield b" " * 65000
            yield b" " * 1000

        response = self.client.post(self.url + "/api/predict/austin", content=chunks(),
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 413)
        invalid = self.client.post(self.url + "/api/predict/adoption-speed", json={"split": "test", "row": 0})
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["fields"], ["body.split"])
        row = self.client.post(self.url + "/api/predict/adoption-speed", json={"row": 1000})
        self.assertEqual(row.status_code, 400)

    def test_austin_schema_proxy(self):
        result = self.client.post(self.url + "/api/predict/austin", json=json.loads(AUSTIN_SAMPLE.read_text()))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(PredictionOutput.model_validate(result.json()).horizon_days, 30)

    def test_concurrent_requests_overlap(self):
        with ThreadPoolExecutor() as pool:
            photo = pool.submit(self.upload, "/api/predict/pawpularity")
            adoption = pool.submit(self.client.post, self.url + "/api/predict/adoption-speed", json={"row": 0})
            results = [photo.result(), adoption.result()]
        for response in results:
            self.assertEqual(response.status_code, 200, response.text)
        windows = []
        for model in ("pawpularity", "adoption-speed"):
            log = Path(self.backends[model][2].name).read_text()
            events = [json.loads(line) for line in log.splitlines() if line.startswith("{")]
            windows.append([entry for entry in events if entry["event"] == "fixture_window"][-1])
        self.assertLess(max(entry["start"] for entry in windows), min(entry["end"] for entry in windows))

    def test_timeout_unavailable_and_recovery(self):
        self.assertEqual(self.client.get(self.url + "/api/ready").status_code, 200)
        original, port, _ = self.backends["pawpularity"]
        self.stop(original)
        try:
            failed = self.upload("/api/predict/pawpularity")
            self.assertEqual(failed.status_code, 503)
            self.assertEqual(failed.json(), {"detail": "Model service unavailable"})
            ready = self.client.get(self.url + "/api/ready")
            self.assertEqual(ready.status_code, 503)
            self.assertFalse(ready.json()["models"]["pawpularity"])
            self.assertEqual(self.upload("/api/predict/breed").status_code, 200)
            slow = self.start("pawpularity", port=port, FIXTURE_DELAY="1.2")
            try:
                timed_out = self.upload("/api/predict/pawpularity")
                self.assertEqual(timed_out.status_code, 504)
                self.assertEqual(self.upload("/api/predict/breed").status_code, 200)
            finally:
                self.stop(slow[0])
        finally:
            self.backends["pawpularity"] = self.start("pawpularity", port=port)
        self.assertEqual(self.upload("/api/predict/pawpularity").status_code, 200)
        self.assertEqual(self.client.get(self.url + "/api/ready").status_code, 200)
