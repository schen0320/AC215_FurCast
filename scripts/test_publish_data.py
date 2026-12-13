"""Offline publisher tests. All Git/DVC commands are replaced with a local fake."""
import configparser
import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import publish_data


class FakeCommands:
    """A remote byte store plus a preexisting global/shared cache."""

    def __init__(self, root, shared):
        self.root, self.shared = root, shared
        self.calls, self.remote, self.pulled_caches = [], {}, []
        self.ignore_cache_setting = False
        self.populate_cache = False
        self.corrupt = None
        self.after_pull = None
        self.fail_push = None
        self.remote_override = False

    def __call__(self, command, cwd, **kwargs):
        cwd = Path(cwd)
        self.calls.append(command)
        output = ''
        if command[:3] == ['git', 'rev-parse', 'HEAD']:
            output = '28629c25384b0d6d1a673d8615269f1650e282e0\n'
        elif command[1:3] == ['init', '-q'] and command[0] != 'git':
            (cwd / '.dvc').mkdir()
            (cwd / '.dvc/config').write_text('')
        elif command[1:4] == ['cache', 'dir', '--local']:
            if not self.ignore_cache_setting:
                (cwd / '.dvc/config.local').write_text('[cache]\n    dir = ' + command[4] + '\n')
            if self.populate_cache:
                (Path(command[4]) / 'stale-object').write_bytes(b'stale')
        elif command[1:] == ['cache', 'dir']:
            output = str(self.cache(cwd)) + '\n'
        elif command[1:3] == ['remote', 'list']:
            url = ('gs://private-token@different-bucket' if self.remote_override
                   and '--project' not in command else 'gs://example/adoption')
            output = 'adoption   ' + url + '      (default)\n'
        elif command[1] == 'push':
            pointer = command[2]
            if pointer == self.fail_push:
                raise subprocess.CalledProcessError(37, command, output='private-token',
                                                    stderr='private-token')
            payload = self.root / pointer[:-4]
            files = [payload] if payload.is_file() else sorted(payload.rglob('*'))
            self.remote[pointer] = {str(path.relative_to(self.root)): path.read_bytes()
                                    for path in files if path.is_file()}
        elif command[1] == 'pull':
            pointer = command[2]
            cache = self.cache(cwd)
            self.pulled_caches.append(cache)
            for name, data in self.remote[pointer].items():
                target = cwd / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(self.corrupt(data) if self.corrupt else data)
            (cache / 'downloaded-object').write_bytes(b'downloaded')
            if self.after_pull:
                self.after_pull(pointer)
        return subprocess.CompletedProcess(command, 0, stdout=output)

    def cache(self, cwd):
        config = configparser.ConfigParser()
        config.read(cwd / '.dvc/config.local')
        return Path(config.get('cache', 'dir', fallback=str(self.shared)))


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'source'
        (self.root / '.dvc').mkdir(parents=True)
        self.config = '[core]\n    remote = gcs\n[remote "adoption"]\n    url = gs://example/adoption\n'
        (self.root / '.dvc/config').write_text(self.config)
        self.shared = self.base / 'shared-cache'
        self.shared.mkdir()
        (self.shared / 'existing-object').write_bytes(b'not a remote download')
        self.commands = FakeCommands(self.root, self.shared)
        self.report_path = self.base / 'report.json'

    def fixture(self, pointer):
        path = self.root / pointer
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('outs:\n- md5: preserved-pointer-hash\n  path: ' + path.stem + '\n')
        payload = self.root / pointer[:-4]
        if payload.suffix == '.zip':
            payload.write_bytes(b'raw archive')
        else:
            payload.mkdir()
            (payload / 'one.bin').write_bytes(b'first file')
            (payload / 'two.bin').write_bytes(b'second file')

    def execute(self, selected=None):
        args = ['--report', str(self.report_path)]
        for pointer in selected or []:
            args += ['--target', pointer]
        with patch.object(publish_data, 'ROOT', self.root), \
                patch.object(publish_data.shutil, 'which', return_value='fake-dvc'), \
                patch.object(publish_data.subprocess, 'run', side_effect=self.commands), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = publish_data.main(args)
        return code, json.loads(self.report_path.read_text())

    def test_selected_success_reports_each_file_and_cannot_claim_all_six(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        original_pointer = (self.root / pointer).read_bytes()
        code, report = self.execute([pointer, pointer])
        self.assertEqual(code, 0)
        self.assertEqual(report['status'], 'passed_selected_targets')
        self.assertFalse(report['all_six_verified'])
        self.assertFalse(report['gcs_roundtrip_verified'])
        self.assertFalse(report['gcs_push_verified'])
        self.assertFalse(report['gcs_fresh_pull_verified'])
        self.assertTrue(report['selected_targets_roundtrip_verified'])
        self.assertEqual(report['pointers'], [pointer])
        target = report['targets'][pointer]
        self.assertEqual(target['file_count'], 2)
        self.assertEqual(target['total_bytes'], 21)
        item = target['files'][pointer[:-4] + '/one.bin']
        self.assertEqual(item, {'size': 10, 'sha256': hashlib.sha256(b'first file').hexdigest()})
        self.assertEqual((self.root / pointer).read_bytes(), original_pointer)
        self.assertEqual((self.root / '.dvc/config').read_text(), self.config)

    def test_default_requires_all_six_roundtrips(self):
        for pointer in publish_data.POINTERS:
            self.fixture(pointer)
        code, report = self.execute()
        self.assertEqual(code, 0)
        self.assertEqual(report['status'], 'passed')
        self.assertTrue(report['all_six_verified'])
        self.assertTrue(report['gcs_roundtrip_verified'])
        self.assertTrue(report['gcs_push_verified'])
        self.assertTrue(report['gcs_fresh_pull_verified'])
        self.assertEqual(len(report['targets']), 6)
        self.assertEqual(report['files_verified'], 11)
        self.assertTrue(all(target['roundtrip_verified'] for target in report['targets'].values()))

    def test_fresh_pull_overrides_existing_global_shared_cache(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        code, report = self.execute([pointer])
        self.assertEqual(code, 0)
        self.assertTrue(report['fresh_cache'])
        self.assertTrue(report['consumer_cache']['empty_before_pull'])
        self.assertTrue(report['consumer_cache']['explicit_local_cache'])
        self.assertEqual(len(self.commands.pulled_caches), 1)
        self.assertNotEqual(self.commands.pulled_caches[0], self.shared)
        self.assertEqual([path.name for path in self.shared.iterdir()], ['existing-object'])

    def test_rejects_shared_or_nonempty_consumer_cache(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        for setting in ('ignore_cache_setting', 'populate_cache'):
            with self.subTest(setting=setting):
                self.commands = FakeCommands(self.root, self.shared)
                setattr(self.commands, setting, True)
                code, report = self.execute([pointer])
                self.assertEqual(code, 1)
                self.assertEqual(report['failure']['stage'], 'cache_isolation')
                self.assertFalse(report['fresh_cache'])
                self.assertEqual(self.commands.pulled_caches, [])

    def test_missing_source_preflights_entire_selection_before_any_upload(self):
        first, missing = publish_data.POINTERS[0], publish_data.POINTERS[4]
        self.fixture(first)
        path = self.root / missing
        path.parent.mkdir(parents=True)
        path.write_text('outs: []\n')
        code, report = self.execute([first, missing])
        self.assertEqual(code, 1)
        self.assertEqual(report['failure']['stage'], 'preflight')
        self.assertEqual(report['failure']['target'], missing)
        self.assertFalse(any(command[1] == 'push' for command in self.commands.calls))

    def test_restored_hash_and_size_mismatches_fail_verification(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        for corruption in (lambda data: b'x' * len(data), lambda data: data + b'x'):
            with self.subTest(corruption=corruption):
                self.commands = FakeCommands(self.root, self.shared)
                self.commands.corrupt = corruption
                code, report = self.execute([pointer])
                self.assertEqual(code, 1)
                self.assertEqual(report['failure']['stage'], 'restored_verification')
                self.assertEqual(report['failure']['target'], pointer)
                self.assertFalse(report['targets'][pointer]['roundtrip_verified'])

    def test_source_mutation_after_an_earlier_pull_fails_final_recheck(self):
        first, last = publish_data.POINTERS[0], publish_data.POINTERS[4]
        self.fixture(first)
        self.fixture(last)

        def mutate(pointer):
            if pointer == last:
                (self.root / first[:-4]).write_bytes(b'new archive')

        self.commands.after_pull = mutate
        code, report = self.execute([first, last])
        self.assertEqual(code, 1)
        self.assertEqual(report['failure']['stage'], 'source_recheck')
        self.assertEqual(report['failure']['target'], first)
        self.assertFalse(report['selected_targets_roundtrip_verified'])
        self.assertFalse(report['all_six_verified'])

    def test_local_remote_url_override_cannot_claim_a_gcs_push(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        self.commands.remote_override = True
        code, report = self.execute([pointer])
        self.assertEqual(code, 1)
        self.assertEqual(report['failure']['stage'], 'remote_validation')
        self.assertFalse(any(command[1] == 'push' for command in self.commands.calls))
        self.assertNotIn('private-token', self.report_path.read_text())

    def test_pointer_mutation_cannot_claim_the_original_metadata_roundtrip(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)

        def mutate(_):
            (self.root / pointer).write_text('changed pointer\n')

        self.commands.after_pull = mutate
        code, report = self.execute([pointer])
        self.assertEqual(code, 1)
        self.assertEqual(report['failure']['stage'], 'source_metadata_recheck')
        self.assertEqual(report['failure']['target'], pointer)
        self.assertFalse(report['selected_targets_roundtrip_verified'])

    def test_command_failure_reports_exact_target_stage_exit_code_without_output(self):
        pointer = publish_data.POINTERS[4]
        self.fixture(pointer)
        self.commands.fail_push = pointer
        code, report = self.execute([pointer])
        self.assertEqual(code, 37)
        self.assertEqual(report['failure']['stage'], 'push')
        self.assertEqual(report['failure']['target'], pointer)
        self.assertEqual(report['failure']['exit_code'], 37)
        self.assertNotIn('private-token', self.report_path.read_text())
        self.assertFalse(report['gcs_roundtrip_verified'])


if __name__ == '__main__':
    unittest.main()
