"""Real HTTP + schema + competing-risk output conversion with analytical curves.

These tests do not require GCS or trained artifacts and do not verify Cloud IAM.
"""
import json
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import numpy as np
from los_cox_deploy.product_outputs import prediction_outputs
from server import make_handler


class EndpointIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.sample = json.loads(Path(__file__).with_name('sample_request.json').read_text())
        # Linear hazards: S(t) = 1 - .01*t; at d=14, S(d)=.86.
        # Adoption increment over 30 days = .18; median remaining = 43 days.
        self.adopt = (np.arange(91) * 0.006)[None, :]
        self.other = (np.arange(91) * 0.004)[None, :]
        self.records = []

        def predict(record):
            self.records.append(record)
            return prediction_outputs([record.episode_id], self.adopt, self.other,
                                      [record.days_in_shelter])[0]

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(predict))
        thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def post(self, route, payload):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request('POST', route, json.dumps(payload),
                           {'Content-Type': 'application/json'})
        response = connection.getresponse()
        self.assertEqual(response.getheader('Content-Type'), 'application/json; charset=utf-8')
        return response.status, json.loads(response.read())

    def test_adoption_conditional_probability_over_http(self):
        status, result = self.post('/predict/adoption', self.sample)
        self.assertEqual(status, 200)
        self.assertEqual(set(result), {'episode_id', 'days_in_shelter', 'horizon_days', 'p_adopt_next30'})
        self.assertEqual(result['episode_id'], self.sample['episode_id'])
        self.assertEqual((result['days_in_shelter'], result['horizon_days']), (14, 30))
        self.assertAlmostEqual(result['p_adopt_next30'], 0.18 / 0.86)
        self.assertEqual(self.records[0].model_dump(), self.sample)

    def test_remaining_stay_conditional_median_over_http(self):
        status, result = self.post('/predict/remaining-stay', self.sample)
        self.assertEqual(status, 200)
        self.assertEqual(result, dict(episode_id=self.sample['episode_id'], days_in_shelter=14,
            remaining_stay=dict(statistic='median', endpoint='any_exit', estimated_days=43,
                                exceeds_prediction_window=False, lower_bound_days=None)))

    def test_remaining_stay_beyond_window_over_http(self):
        self.adopt *= 0.1
        self.other *= 0.1
        status, result = self.post('/predict/remaining-stay', self.sample)
        self.assertEqual(status, 200)
        self.assertEqual(result['remaining_stay'], dict(statistic='median', endpoint='any_exit',
            estimated_days=None, exceeds_prediction_window=True, lower_bound_days=76))

    def test_both_routes_validate_inputs_before_curve_calculation(self):
        for route in ('/predict/adoption', '/predict/remaining-stay'):
            for field, value in (('days_in_shelter', -1), ('intake_month', 13), ('extra', True)):
                with self.subTest(route=route, field=field):
                    status, result = self.post(route, {**self.sample, field: value})
                    self.assertEqual(status, 422)
                    self.assertEqual(result['fields'], [field])
        self.assertEqual(self.records, [])

    def test_split_outputs_match_combined_endpoint_at_window_boundaries(self):
        for day in (0, 60):
            with self.subTest(day=day):
                payload = {**self.sample, 'days_in_shelter': day}
                status, combined = self.post('/predict', payload)
                self.assertEqual(status, 200)
                for route in ('/predict/adoption', '/predict/remaining-stay'):
                    status, result = self.post(route, payload)
                    self.assertEqual(status, 200)
                    self.assertEqual(result, {key: combined[key] for key in result})
