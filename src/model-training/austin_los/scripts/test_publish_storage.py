"""Only toy local fixtures and an in-memory GCS fake; never real cloud writes."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import publish_storage as storage


DEST = 'gs://fixture-bucket/processed/combined/v1'
PREFIX = 'processed/combined/v1/'


class PreconditionFailed(Exception):
    code = 412


class FakeBlob:
    def __init__(self, client, name):
        self.client, self.name = client, name
        self.size = self.md5_hash = self.generation = None

    def upload_from_filename(self, filename, **kwargs):
        self.client.attempts.append((self.name, kwargs))
        if kwargs != {'if_generation_match': 0, 'checksum': 'md5', 'timeout': 90, 'retry': None}:
            raise AssertionError('create-only MD5 options must be explicit')
        if self.name in self.client.objects or self.client.race_name == self.name:
            raise PreconditionFailed('SENSITIVE BACKEND MESSAGE MUST NOT BE PRINTED')
        data = Path(filename).read_bytes()
        self.client.objects[self.name] = data
        self.client.uploaded.append(self.name)
        self.generation = len(self.client.uploaded)

    def reload(self, **kwargs):
        assert kwargs == {'if_generation_match': self.generation, 'timeout': 60, 'retry': None}
        data = self.client.objects[self.name]
        self.size = len(data)
        self.md5_hash = base64.b64encode(hashlib.md5(data).digest()).decode()
        if self.client.bad_metadata == self.name:
            self.md5_hash = 'wrong'


class FakeClient:
    def __init__(self):
        self.objects, self.attempts, self.uploaded, self.list_calls = {}, [], [], []
        self.race_name = self.bad_metadata = self.list_error = None

    def bucket(self, name):
        return self

    def blob(self, name):
        return FakeBlob(self, name)

    def list_blobs(self, bucket, **kwargs):
        self.list_calls.append(kwargs)
        if self.list_error:
            raise self.list_error
        assert kwargs['timeout'] == 60 and kwargs['retry'] is None
        blobs = []
        for name, data in sorted(self.objects.items()):
            if name.startswith(kwargs['prefix']):
                b = FakeBlob(self, name)
                b.size = len(data)
                b.md5_hash = base64.b64encode(hashlib.md5(data).digest()).decode()
                blobs.append(b)
        return blobs[:kwargs['max_results']] if 'max_results' in kwargs else blobs


class PublishStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.core, self.stage, self.provenance = [self.root / n for n in ['core', 'stage', 'provenance']]
        for d in [self.core, self.stage, self.provenance, self.stage / 'splits']:
            d.mkdir()
        (self.core / 'core.bin').write_bytes(b'toy core only\x00')
        (self.stage / 'splits/train.csv').write_text('episode_id\ntoy\n')
        (self.provenance / 'lineage.csv').write_text('episode_id,source\ntoy,fixture\n')
        self.manifest = {'uri': DEST, 'dry_run': False, 'pending': [],
                         'files': {'core.bin': self.spec(self.core / 'core.bin')},
                         'split_ids': {'splits/train.csv': self.spec(self.stage / 'splits/train.csv')},
                         'provenance': {'prefix': 'provenance/',
                                        'files': {'lineage.csv': self.spec(self.provenance / 'lineage.csv')}}}
        self.write_manifest()
        self.client = FakeClient()

    @staticmethod
    def spec(path):
        data = path.read_bytes()
        return {'size': len(data), 'md5': hashlib.md5(data).hexdigest(),
                'sha256': hashlib.sha256(data).hexdigest()}

    def write_manifest(self):
        (self.stage / 'manifest.json').write_text(json.dumps(self.manifest))

    def publish(self):
        return storage.publish(DEST, self.core, self.stage, self.provenance, client=self.client)

    def test_create_only_every_object_and_manifest_last(self):
        receipt = self.publish()
        self.assertEqual(receipt['status'], 'published')
        self.assertEqual(self.client.uploaded[-1], PREFIX + 'manifest.json')
        self.assertEqual(receipt['object_count'], 4)
        self.assertEqual(receipt['total_bytes'], sum(map(len, self.client.objects.values())))
        self.assertTrue(receipt['no_overwrites'])
        self.assertTrue(receipt['exact_prefix_metadata_verified'])
        self.assertFalse(receipt['independent_download_readback_performed'])
        self.assertEqual(len(self.client.list_calls), 3)

    def test_absence_auth_error_is_failure_not_absence(self):
        self.client.list_error = PermissionError('private email and token')
        with self.assertRaises(storage.PublicationError) as caught:
            storage.assert_absent(DEST, client=self.client)
        self.assertEqual(caught.exception.code, 'cloud_request_failed')
        self.assertEqual(self.client.attempts, [])

    def test_existing_prefix_refuses_without_any_upload(self):
        self.client.objects[PREFIX + 'already-there'] = b'existing'
        with self.assertRaises(storage.PublicationError) as caught:
            self.publish()
        self.assertEqual(caught.exception.code, 'destination_not_empty')
        self.assertEqual(self.client.attempts, [])

    def test_core_provenance_and_split_corruption_fail_before_client_or_write(self):
        for target in [self.core / 'core.bin', self.provenance / 'lineage.csv', self.stage / 'splits/train.csv']:
            with self.subTest(path=target.name):
                original = target.read_bytes()
                target.write_bytes(original + b'corrupted')
                with patch.object(storage, '_client') as factory:
                    with self.assertRaises(storage.PublicationError):
                        storage.publish(DEST, self.core, self.stage, self.provenance)
                    factory.assert_not_called()
                target.write_bytes(original)
        self.assertEqual(self.client.attempts, [])

    def test_SHA256_or_missing_size_rejected_even_with_correct_MD5(self):
        for field, value in [('sha256', '0' * 64), ('size', None)]:
            with self.subTest(field=field):
                entry = self.manifest['files']['core.bin']
                original = entry[field]
                if value is None:
                    del entry[field]
                else:
                    entry[field] = value
                self.write_manifest()
                with self.assertRaises(storage.PublicationError):
                    self.publish()
                entry[field] = original
        self.assertEqual(self.client.list_calls, [])
        self.assertEqual(self.client.attempts, [])

    def test_dry_run_and_pending_release_rejected_locally(self):
        for field, value in [('dry_run', True), ('pending', ['decision still needed'])]:
            with self.subTest(field=field):
                original = self.manifest[field]
                self.manifest[field] = value
                self.write_manifest()
                with self.assertRaises(storage.PublicationError) as caught:
                    self.publish()
                self.assertEqual(caught.exception.code, 'dry_run_or_pending_release')
                self.manifest[field] = original
        self.assertEqual(self.client.attempts, [])

    def test_racing_create_uses_generation_precondition_and_leaves_manifest_absent(self):
        self.client.race_name = PREFIX + 'core.bin'
        with self.assertRaises(storage.PublicationError) as caught:
            self.publish()
        self.assertEqual(caught.exception.details['http_status'], 412)
        self.assertEqual(self.client.attempts[0][1]['if_generation_match'], 0)
        self.assertNotIn(PREFIX + 'manifest.json', self.client.objects)

    def test_bad_uploaded_metadata_prevents_manifest_commit(self):
        self.client.bad_metadata = PREFIX + 'provenance/lineage.csv'
        with self.assertRaises(storage.PublicationError) as caught:
            self.publish()
        self.assertEqual(caught.exception.code, 'remote_digest_or_size_mismatch')
        self.assertNotIn(PREFIX + 'manifest.json', self.client.objects)
        self.assertFalse(caught.exception.progress['root_manifest_upload_attempted'])

    def test_extra_file_and_symlink_are_not_uploaded(self):
        extra = self.core / 'unmanifested.txt'
        extra.write_text('must not upload')
        with self.assertRaises(storage.PublicationError):
            self.publish()
        extra.unlink()
        target = self.core / 'core.bin'
        target.unlink()
        target.symlink_to(self.provenance / 'lineage.csv')
        with self.assertRaises(storage.PublicationError):
            self.publish()
        self.assertEqual(self.client.attempts, [])

    def test_unsafe_paths_or_wrong_destination_fail_before_cloud(self):
        self.manifest['files'] = {'../escape': self.manifest['files']['core.bin']}
        self.write_manifest()
        with self.assertRaises(storage.PublicationError):
            self.publish()
        self.manifest['files'] = {'core.bin': self.spec(self.core / 'core.bin')}
        self.manifest['uri'] = 'gs://other-bucket/prefix'
        self.write_manifest()
        with self.assertRaises(storage.PublicationError):
            self.publish()
        self.assertEqual(self.client.attempts, [])

    def test_CLI_never_echoes_backend_credential_message(self):
        self.client.list_error = PermissionError('secret-token@example.com bearer VERYSECRET')
        stderr = io.StringIO()
        with patch.object(storage, '_client', return_value=self.client), contextlib.redirect_stderr(stderr):
            code = storage.main(['absent', DEST])
        self.assertEqual(code, 1)
        self.assertNotIn('VERYSECRET', stderr.getvalue())
        self.assertNotIn('example.com', stderr.getvalue())
        self.assertEqual(json.loads(stderr.getvalue())['error'], 'cloud_request_failed')


if __name__ == '__main__':
    unittest.main()
