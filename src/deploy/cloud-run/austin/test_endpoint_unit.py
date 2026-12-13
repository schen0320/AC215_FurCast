"""Isolated handler tests: no sockets, GCS, or trained artifacts."""
import io
import json
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock

from los_cox_deploy.prediction_schema import PredictionInput, PredictionOutput
from server import make_handler


class EndpointUnitTest(unittest.TestCase):
    def setUp(self):
        self.sample = json.loads(Path(__file__).with_name('sample_request.json').read_text())
        self.predict = Mock(return_value=PredictionOutput(
            episode_id=self.sample['episode_id'], days_in_shelter=14,
            p_adopt_next30=0.25,
            remaining_stay=dict(estimated_days=47, exceeds_prediction_window=False,
                                lower_bound_days=None)))

    def invoke(self, path, payload):
        body = json.dumps(payload).encode()
        handler = object.__new__(make_handler(self.predict))
        handler.path = path
        handler.headers = Message()
        handler.headers['Content-Type'] = 'application/json'
        handler.headers['Content-Length'] = str(len(body))
        handler.rfile = io.BytesIO(body)
        handler.send_json = Mock()
        handler.do_POST()
        return handler.send_json.call_args.args

    def test_adoption_contract_and_validated_input(self):
        status, data = self.invoke('/predict/adoption', self.sample)
        self.assertEqual((status, data), (200, dict(
            episode_id=self.sample['episode_id'], days_in_shelter=14,
            horizon_days=30, p_adopt_next30=0.25)))
        self.predict.assert_called_once()
        self.assertEqual(self.predict.call_args.args[0], PredictionInput(**self.sample))

    def test_remaining_stay_contract(self):
        status, data = self.invoke('/predict/remaining-stay', self.sample)
        self.assertEqual((status, data), (200, dict(
            episode_id=self.sample['episode_id'], days_in_shelter=14,
            remaining_stay=dict(statistic='median', endpoint='any_exit',
                                estimated_days=47, exceeds_prediction_window=False,
                                lower_bound_days=None))))
        self.predict.assert_called_once()

    def test_both_endpoints_reject_invalid_input_without_inference(self):
        for route in ('/predict/adoption', '/predict/remaining-stay'):
            with self.subTest(route=route):
                status, data = self.invoke(route, {**self.sample, 'days_in_shelter': 61})
                self.assertEqual(status, 422)
                self.assertEqual(data['fields'], ['days_in_shelter'])
        self.predict.assert_not_called()

    def test_both_endpoints_hide_inference_errors(self):
        self.predict.side_effect = RuntimeError('secret artifact path')
        for route in ('/predict/adoption', '/predict/remaining-stay'):
            with self.subTest(route=route):
                self.assertEqual(self.invoke(route, self.sample),
                                 (500, {'error': 'prediction failed'}))
