"""Synthetic integration checks, never evidence of real model quality."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

import numpy as np
import pandas as pd
from PIL import Image
from scipy.sparse import csr_matrix, save_npz

from baselines.run import horizon_labels, images, tabular

ROOT = Path(__file__).parent


class BaselineTests(unittest.TestCase):
    def test_censoring_boundary(self):
        rows = pd.DataFrame({'time': [29, 30, 31, 30, 29, 31], 'event_type': [0, 0, 0, 1, 2, 1]})
        known, y = horizon_labels(rows)
        self.assertEqual(known.tolist(), [False, False, True, True, True, True])
        self.assertEqual(y.tolist(), [1, 0, 0, 1])

    def test_tabular_training_reload_and_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for split in ('train', 'validation', 'test'):
                save_npz(root/f'X_{split}.npz', csr_matrix([[0., 1.], [1., 0.], [0., 2.], [2., 0.]]))
                pd.DataFrame({'matrix_row': range(4), 'PetID': [f'{split}-{i}' for i in range(4)],
                              'AdoptionSpeed': [0, 1, 0, 1]}).to_csv(root/f'labels_{split}.csv', index=False)
            common = [sys.executable, '-m', 'baselines.run', '--task', 'adoption', '--data-dir', str(root)]
            subprocess.run(common+['--output-dir', str(root/'trained')], check=True, capture_output=True, cwd=ROOT)
            subprocess.run(common+['--output-dir', str(root/'reused'), '--model', str(root/'trained/model.joblib')],
                           check=True, capture_output=True, cwd=ROOT)
            self.assertEqual(json.loads((root/'trained/metrics.json').read_text()),
                             json.loads((root/'reused/metrics.json').read_text()))
            subprocess.run([sys.executable, '-m', 'baselines.predict', '--model', str(root/'trained/model.joblib'),
                            '--matrix', str(root/'X_test.npz'), '--output', str(root/'prediction.json')],
                           check=True, capture_output=True, cwd=ROOT)
            self.assertEqual(len(json.loads((root/'prediction.json').read_text())['prediction']), 4)
            labels = pd.read_csv(root/'labels_test.csv')
            labels['matrix_row'] = [3, 2, 1, 0]
            labels.to_csv(root/'labels_test.csv', index=False)
            with self.assertRaisesRegex(ValueError, 'alignment'):
                tabular(root, 'adoption')

    def test_image_archive_and_joint_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows, guards = [], []
            with tarfile.open(root/'images.tar.gz', 'w:gz') as tar, zipfile.ZipFile(root/'prepared.zip', 'w') as z:
                for i, split in enumerate(('train', 'validation', 'test')):
                    for label, color in enumerate(('red', 'blue')):
                        image_id = f'{i}-{label}'
                        member = f'images/{image_id}.jpg'
                        buf = io.BytesIO(); Image.new('RGB', (16, 16), color).save(buf, 'JPEG')
                        raw = buf.getvalue(); entry = tarfile.TarInfo(member); entry.size = len(raw)
                        tar.addfile(entry, io.BytesIO(raw)); z.writestr(member, raw)
                        rows.append(dict(image_id=image_id, archive_member=member, prepared_member=member,
                                         clean_split=split, class_id=label+1))
                        guards.append(dict(key='oxford:'+image_id, clean_split=split))
            pd.DataFrame(rows).to_csv(root/'manifest.csv', index=False)
            pd.DataFrame(guards).to_csv(root/'guard.csv', index=False)
            tar_data, _ = images(root/'manifest.csv', root/'images.tar.gz', root/'guard.csv', 'oxford')
            zip_data, _ = images(root/'manifest.csv', root/'prepared.zip', root/'guard.csv', 'oxford')
            np.testing.assert_array_equal(tar_data['train'][0], zip_data['train'][0])
            subprocess.run([sys.executable, '-m', 'baselines.run', '--task', 'oxford',
                '--manifest', str(root/'manifest.csv'), '--archive', str(root/'images.tar.gz'),
                '--joint-guard', str(root/'guard.csv'), '--output-dir', str(root/'trained')],
                check=True, capture_output=True, cwd=ROOT)
            Image.new('RGB', (16, 16), 'red').save(root/'sample.jpg')
            subprocess.run([sys.executable, '-m', 'baselines.predict', '--model', str(root/'trained/model.joblib'),
                '--image', str(root/'sample.jpg'), '--output', str(root/'pred.json')],
                check=True, capture_output=True, cwd=ROOT)
            self.assertEqual(len(json.loads((root/'pred.json').read_text())['prediction']), 1)
            guards[0]['clean_split'] = 'excluded'
            pd.DataFrame(guards).to_csv(root/'guard.csv', index=False)
            data, _ = images(root/'manifest.csv', root/'images.tar.gz', root/'guard.csv', 'oxford')
            self.assertEqual(len(data['train'][1]), 1)


if __name__ == '__main__':
    unittest.main()
