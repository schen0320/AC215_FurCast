import io
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock

from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError

from app import AdoptionRequest, decode_image, invoke
from backends import CLIBackends, InferenceTimeout, InferenceUnavailable


class BackendUnitTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock(return_value=subprocess.CompletedProcess([], 0, '{"result": 1}', ''))
        self.backend = CLIBackends(self.runner)

    def test_adoption_passes_prepared_row_and_model_arguments(self):
        self.assertEqual(self.backend.adoption('validation', 7), {'result': 1})
        command = self.runner.call_args.args[0]
        self.assertEqual(Path(command[1]).parts[-2:], ('adoption_prediction', 'predict.py'))
        self.assertEqual(command[-4:], ['--split', 'validation', '--row', '7'])
        self.assertIn('--data-dir', command)
        self.assertIn('--model', command)

    def test_pawpularity_passes_image_and_artifacts(self):
        image = Path('fixtures/pet.png')
        self.assertEqual(self.backend.pawpularity(image), {'result': 1})
        command = self.runner.call_args.args[0]
        self.assertEqual(Path(command[1]).parts[-2:], ('pawpularity', 'predict.py'))
        self.assertEqual(command[-4:], ['--image', str(image), '--threads', '2'])
        self.assertIn('--artifacts', command)

    def test_breed_uses_shared_namespace_and_removes_temporary_path(self):
        self.runner.return_value.stdout = '{"image":"/private/temp.png","predictions":[]}'
        self.assertEqual(self.backend.breed('/tmp/pet.png'), {'predictions': []})
        command = self.runner.call_args.args[0]
        self.assertEqual(command[1:3], ['-m', 'breed_identification.predict'])
        self.assertEqual(command[-3:], ['--top-k', '3', '--json'])
        python_paths = self.runner.call_args.kwargs['env']['PYTHONPATH'].split(os.pathsep)
        self.assertIn(('src', 'model-training'), [Path(path).parts[-2:] for path in python_paths])

    def test_worker_failures_and_invalid_json_are_unavailable(self):
        for error in (FileNotFoundError('private path'), subprocess.CalledProcessError(1, ['worker'])):
            with self.subTest(error=error):
                self.runner.side_effect = error
                with self.assertRaises(InferenceUnavailable):
                    self.backend.adoption('validation', 0)
        self.runner.side_effect = None
        for output in ('bad json', '[]', '{"score": NaN}'):
            with self.subTest(output=output):
                self.runner.return_value.stdout = output
                with self.assertRaises(InferenceUnavailable):
                    self.backend.pawpularity('/tmp/pet.png')

    def test_timeout_maps_to_504_and_unavailable_to_503(self):
        for error, status in ((InferenceTimeout(), 504), (InferenceUnavailable(), 503)):
            with self.subTest(status=status), self.assertRaises(HTTPException) as caught:
                invoke(Mock(side_effect=error))
            self.assertEqual(caught.exception.status_code, status)
        self.runner.side_effect = subprocess.TimeoutExpired('worker', 120)
        with self.assertRaises(InferenceTimeout):
            self.backend.breed('/tmp/pet.png')

    def test_adoption_rejects_invalid_rows_extra_fields_and_test_split(self):
        for data in ({'row': -1}, {'row': True}, {'row': '0'}, {'row': 0, 'split': 'test'},
                     {'row': 0, 'extra': 1}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                AdoptionRequest.model_validate(data)

    def test_image_decoder_accepts_png_and_rejects_corruption_or_disguised_gif(self):
        for format_, status in (('PNG', None), ('GIF', 415)):
            data = io.BytesIO()
            Image.new('RGB', (8, 8)).save(data, format=format_)
            if status is None:
                decode_image(data.getvalue())
            else:
                with self.assertRaises(HTTPException) as caught:
                    decode_image(data.getvalue())
                self.assertEqual(caught.exception.status_code, status)
        with self.assertRaises(HTTPException) as caught:
            decode_image(b'bad image')
        self.assertEqual(caught.exception.status_code, 400)
