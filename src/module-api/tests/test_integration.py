"""ASGI HTTP + upload decoding + CLI adapter + real subprocess integration.

The subprocess is a deterministic test fixture, not a trained model.
"""
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from app import create_app
from backends import CLIBackends


class ModuleIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.image_paths = []
        self.commands = []

        def runner(command, **kwargs):
            self.commands.append(command)
            if '--image' in command:
                self.image_paths.append(Path(command[command.index('--image') + 1]))
            return subprocess.run([sys.executable, str(Path(__file__).with_name('fixture_worker.py')),
                                   *command[1:]], **kwargs)

        self.client = TestClient(create_app(CLIBackends(runner)))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        buffer = io.BytesIO()
        Image.new('RGB', (8, 8)).save(buffer, format='PNG')
        self.png = buffer.getvalue()

    def upload(self, route, data=None, mime='image/png'):
        return self.client.post(route, files={'file': ('pet.png', self.png if data is None else data, mime)})

    def test_adoption_speed_request_reaches_worker_and_returns_contract(self):
        result = self.client.post('/predict/adoption-speed', json={'row': 7})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), dict(split='validation', matrix_row=7, p_slow=0.75,
                                            threshold=0.6, predicted_slow=1))

    def test_pawpularity_upload_reaches_worker_and_cleans_temp_file(self):
        result = self.upload('/predict/pawpularity')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['display_score_1_100'], 55.5)
        self.assertIn('not adoption probability', result.json()['meaning'])
        self.assertFalse(self.image_paths[0].exists())

    def test_breed_upload_reaches_worker_and_does_not_expose_server_path(self):
        result = self.upload('/predict/breed')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['predictions'], [{'breed': 'pug', 'probability': 0.9}])
        self.assertFalse(result.json()['assessment']['is_uncertain'])
        self.assertNotIn('image', result.json())
        self.assertFalse(self.image_paths[0].exists())

    def test_invalid_adoption_input_does_not_launch_worker(self):
        for payload in ({}, {'row': -1}, {'row': 0, 'split': 'test'}, {'row': '0'}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post('/predict/adoption-speed', json=payload).status_code, 422)
        self.assertEqual(self.commands, [])

    def test_image_routes_reject_invalid_uploads_before_worker(self):
        for route in ('/predict/pawpularity', '/predict/breed'):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(route).status_code, 422)
                self.assertEqual(self.upload(route, b'invalid').status_code, 400)
                self.assertEqual(self.upload(route, b'text', 'text/plain').status_code, 415)
                with patch('app.MAX_BYTES', 10):
                    self.assertEqual(self.upload(route).status_code, 413)
                with patch('app.MAX_PIXELS', 10):
                    self.assertEqual(self.upload(route).status_code, 413)
        self.assertEqual(self.commands, [])

    def test_worker_failure_returns_generic_503(self):
        result = self.client.post('/predict/adoption-speed', json={'row': 999})
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.json(), {'detail': 'Model inference unavailable'})

    def test_image_worker_timeout_returns_504_and_cleans_files(self):
        for route in ('/predict/pawpularity', '/predict/breed'):
            with self.subTest(route=route), patch('subprocess.run', side_effect=subprocess.TimeoutExpired('worker', 120)):
                self.assertEqual(self.upload(route).status_code, 504)
        self.assertTrue(self.image_paths)
        self.assertTrue(all(not path.exists() for path in self.image_paths))

    def test_liveness_and_documented_routes(self):
        self.assertEqual(self.client.get('/health').json(), {'status': 'ok', 'check': 'liveness'})
        paths = self.client.get('/openapi.json').json()['paths']
        for route in ('/predict/adoption-speed', '/predict/pawpularity', '/predict/breed'):
            self.assertIn('post', paths[route])
