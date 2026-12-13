"""Exercise leakage guards on synthetic metadata; never used for training."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pawpularity_baseline as module


class DataGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bundle = Path(self.tmp.name)
        self.p = self.bundle/'processed'
        self.p.mkdir()
        ids = [f'{i:032x}' for i in range(4)]
        splits = ['train', 'train', 'validation', 'test']
        self.inputs = pd.DataFrame({'Id': ids, 'source_file': [f'train/{i}.jpg' for i in ids],
            'prepared_member': [f'{s}/{i}.jpg' for s, i in zip(splits, ids)],
            'split': splits, 'duplicate_component': ids})
        self.inputs.to_csv(self.p/'image_inputs.csv', index=False)
        self.inputs[['Id', 'prepared_member']].assign(sha256='0'*64).to_csv(self.p/'prepared_image_manifest.csv', index=False)
        for s in ('train', 'validation'):
            self.inputs.loc[self.inputs.split.eq(s), ['Id']].assign(Pawpularity=40).to_csv(self.p/f'labels_{s}.csv', index=False)
        # No test label file exists: normal loading must still succeed.
        self.counts = patch.object(module, 'COUNTS', {'train': 2, 'validation': 1, 'test': 1})
        self.counts.start()
        self.addCleanup(self.counts.stop)

    def test_does_not_require_test_labels(self):
        tables = module.load_tables(self.bundle)
        self.assertEqual(set(tables), {'train', 'validation'})

    def test_rejects_duplicate_group_across_splits(self):
        self.inputs.loc[2, 'duplicate_component'] = self.inputs.loc[0, 'duplicate_component']
        self.inputs.to_csv(self.p/'image_inputs.csv', index=False)
        with self.assertRaisesRegex(ValueError, 'crosses splits'):
            module.load_tables(self.bundle)

    def test_rejects_label_ids_from_other_split(self):
        pd.DataFrame({'Id': [self.inputs.loc[0, 'Id']], 'Pawpularity': [40]}).to_csv(self.p/'labels_validation.csv', index=False)
        with self.assertRaisesRegex(ValueError, 'label IDs'):
            module.load_tables(self.bundle)

    def test_rejects_invalid_scores(self):
        pd.DataFrame({'Id': [self.inputs.loc[2, 'Id']], 'Pawpularity': [101]}).to_csv(self.p/'labels_validation.csv', index=False)
        with self.assertRaisesRegex(ValueError, 'Invalid Pawpularity'):
            module.load_tables(self.bundle)


if __name__ == '__main__':
    unittest.main()
