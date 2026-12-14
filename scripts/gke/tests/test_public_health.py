import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_public_health import wait_healthy


class PublicHealthTests(unittest.TestCase):
    def serve(self, replies):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append(self.path)
                status, body = replies[min(len(calls) - 1, len(replies) - 1)]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/health", calls

    def test_first_healthy_response_needs_no_retry(self):
        url, calls = self.serve([(200, b'{"status":"ok"}')])
        self.assertEqual(wait_healthy(url, interval=0), {"status": "ok"})
        self.assertEqual(len(calls), 1)

    def test_load_balancer_503_recovers(self):
        url, calls = self.serve([(503, b"routing not ready"), (200, b'{"status":"ok"}')])
        with patch("check_public_health.time.sleep") as sleep:
            wait_healthy(url, attempts=3, interval=5)
        self.assertEqual(len(calls), 2)
        sleep.assert_called_once_with(5)

    def test_invalid_json_cannot_pass(self):
        url, calls = self.serve([(200, b"invalid")])
        with self.assertRaisesRegex(RuntimeError, "after 3 attempts"):
            wait_healthy(url, attempts=3, interval=0)
        self.assertEqual(len(calls), 3)

    def test_unhealthy_application_cannot_pass(self):
        url, calls = self.serve([(200, b'{"status":"error"}')])
        with self.assertRaises(RuntimeError):
            wait_healthy(url, attempts=2, interval=0)
        self.assertEqual(len(calls), 2)

    def test_persistent_503_exhausts_retry_budget(self):
        url, calls = self.serve([(503, b"still unavailable")])
        with self.assertRaises(RuntimeError):
            wait_healthy(url, attempts=3, interval=0)
        self.assertEqual(len(calls), 3)

    def test_connection_failure_exhausts_retry_budget(self):
        with patch("check_public_health.urlopen", side_effect=URLError("unreachable")) as opener:
            with self.assertRaises(RuntimeError), contextlib.redirect_stdout(io.StringIO()):
                wait_healthy(attempts=2, interval=0)
        self.assertEqual(opener.call_count, 2)

    def test_invalid_retry_settings_are_rejected(self):
        with self.assertRaises(ValueError):
            wait_healthy(attempts=0)
