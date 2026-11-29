"""Standard-library-only temporary artifacts; never open real Austin targets."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'final_test_contract.py'
loader = importlib.util.spec_from_file_location('final_contract_under_test', MODULE)
contract = importlib.util.module_from_spec(loader)
loader.loader.exec_module(contract)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.paths = {'model_file': self.root / 'model.joblib',
                      'preprocessor_file': self.root / 'preprocessor.joblib',
                      'feature_names_file': self.root / 'feature_names.json',
                      'schema_file': self.root / 'schema.json'}
        self.paths['model_file'].write_bytes(b'This intentionally is not a loadable pickle.')
        self.paths['preprocessor_file'].write_bytes(b'Non-pickle preprocessor fixture.')
        self.paths['feature_names_file'].write_text(json.dumps(['one', 'two']))
        self.paths['schema_file'].write_text(json.dumps({'feature_names': ['one', 'two'],
                                                       'n_features': 2}))
        self.selection = {'status': 'frozen_before_test', 'code_commit': 'a' * 40,
            'models': {'cox': {**{k: str(v) for k, v in self.paths.items()},
                'hashes': self.hashes(), 'n_encoded_features': 2,
                'feature_names': ['one', 'two'], 'data_dvc_md5': 'b' * 32 + '.dir'}}}

    def hashes(self):
        return {k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in self.paths.items()}

    def spec(self):
        return contract.validate_selection(self.selection, 'cox')

    def test_valid_bytes_and_contract_without_loading_pickle(self):
        result = contract.verify_artifacts(self.spec())
        self.assertEqual(result['status'], 'verified')
        self.assertFalse(result['model_deserialized'])
        self.assertFalse(result['preprocessor_deserialized'])
        self.assertFalse(result['dataset_read'])

    def test_unfrozen_missing_status_and_bad_kind_rejected(self):
        for status in [None, 'draft', 'completed']:
            with self.subTest(status=status):
                candidate = deepcopy(self.selection);candidate['status'] = status
                with self.assertRaisesRegex(ValueError, 'frozen_before_test'):
                    contract.validate_selection(candidate, 'cox')
        with self.assertRaisesRegex(ValueError, 'kind'):
            contract.validate_selection(self.selection, 'other')

    def test_artifact_mutation_rejected_for_each_file(self):
        spec = self.spec()
        for key, path in self.paths.items():
            with self.subTest(key=key):
                original = path.read_bytes();path.write_bytes(original + b'tampered')
                with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                    contract.verify_artifacts(spec)
                path.write_bytes(original)

    def test_wrong_feature_order_rejected_even_with_correct_hash(self):
        self.paths['feature_names_file'].write_text(json.dumps(['two', 'one']))
        self.selection['models']['cox']['hashes'] = self.hashes()
        with self.assertRaisesRegex(ValueError, 'encoded feature order'):
            contract.verify_artifacts(self.spec())

    def test_schema_wrong_order_rejected_even_with_correct_hash(self):
        self.paths['schema_file'].write_text(json.dumps({'feature_names': ['two', 'one']}))
        self.selection['models']['cox']['hashes'] = self.hashes()
        with self.assertRaisesRegex(ValueError, 'Schema encoded feature order'):
            contract.verify_artifacts(self.spec())

    def test_bad_hash_commit_count_duplicate_names_and_version_rejected(self):
        for field, value in [('n_encoded_features', True), ('n_encoded_features', 3),
                             ('feature_names', ['one', 'one']), ('data_dvc_md5', 'latest')]:
            with self.subTest(field=field, value=value):
                candidate = deepcopy(self.selection);candidate['models']['cox'][field] = value
                with self.assertRaises(ValueError):contract.validate_selection(candidate, 'cox')
        candidate = deepcopy(self.selection);candidate['code_commit'] = 'main'
        with self.assertRaises(ValueError):contract.validate_selection(candidate, 'cox')
        candidate = deepcopy(self.selection);candidate['models']['cox']['hashes']['model_file'] = 'bad'
        with self.assertRaises(ValueError):contract.validate_selection(candidate, 'cox')

    def test_spec_is_independent_copy_and_still_requires_frozen_status(self):
        spec = self.spec();self.selection['models']['cox']['feature_names'].reverse()
        self.assertEqual(spec['feature_names'], ['one', 'two'])
        spec['status'] = 'draft'
        with self.assertRaises(ValueError):contract.verify_artifacts(spec)

    def test_dataset_path_rejected_before_reading(self):
        self.selection['models']['cox']['model_file'] = str(self.root / 'labels_test.csv')
        with self.assertRaisesRegex(ValueError, 'Dataset targets'):
            self.spec()

    def test_lgbm_schema_includes_two_ordered_dynamic_features(self):
        model = self.selection['models'].pop('cox');self.selection['models']['lgbm'] = model
        names = ['one', 'two'] + contract.DYNAMIC_FEATURES
        self.paths['schema_file'].write_text(json.dumps({'feature_names': names[:2], 'n_features': 4,
                                                       'features': [{'name': x} for x in names]}))
        model['hashes'] = self.hashes()
        spec = contract.validate_selection(self.selection, 'lgbm')
        self.assertEqual(contract.verify_artifacts(spec)['status'], 'verified')

    def test_claim_success_and_duplicate_preserves_existing_intent(self):
        out = self.root / 'score'
        intent = contract.claim_once(out, 'c' * 64, 'cox', 'd' * 64)
        self.assertEqual(json.loads((out / 'intent.json').read_text()), intent)
        self.assertEqual(intent['status'], 'scoring_not_started')
        before = (out / 'intent.json').read_bytes()
        with self.assertRaises(FileExistsError):contract.claim_once(out, 'e' * 64, 'cox', 'f' * 64)
        self.assertEqual((out / 'intent.json').read_bytes(), before)

    def test_existing_directory_and_dangling_symlink_refused(self):
        out = self.root / 'old';out.mkdir();(out / 'sentinel').write_text('keep')
        with self.assertRaises(FileExistsError):contract.claim_once(out, 'c' * 64, 'cox', 'd' * 64)
        self.assertEqual((out / 'sentinel').read_text(), 'keep')
        link = self.root / 'dangling';link.symlink_to(self.root / 'absent')
        with self.assertRaises(FileExistsError):contract.claim_once(link, 'c' * 64, 'cox', 'd' * 64)
        self.assertTrue(link.is_symlink())

    def test_invalid_claim_digest_does_not_create_output(self):
        out = self.root / 'never'
        with self.assertRaises(ValueError):contract.claim_once(out, 'bad', 'cox', 'd' * 64)
        self.assertFalse(out.exists())

    def test_concurrent_claim_has_exactly_one_winner(self):
        out = self.root / 'race'
        def attempt(_):
            try:contract.claim_once(out, 'c' * 64, 'cox', 'd' * 64);return 'won'
            except FileExistsError:return 'refused'
        with ThreadPoolExecutor(max_workers=2) as pool:results = list(pool.map(attempt, range(2)))
        self.assertCountEqual(results, ['won', 'refused'])


if __name__ == '__main__':
    unittest.main()
