import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rollout


class RolloutTests(unittest.TestCase):
    def run_case(self, fail=False, rehearse=False):
        obj = {'apiVersion': 'apps/v1', 'kind': 'Deployment', 'metadata': {'name': 'austin', 'namespace': 'furcast'},
               'spec': {'template': {'metadata': {'annotations': {'version': 'new'}}}}}
        old = json.loads(json.dumps(obj))
        old['spec']['template']['metadata']['annotations']['version'] = 'old'
        applied = []
        def kube(*args):
            if args[0] == 'get':
                return json.dumps(old)
            if args[0] == 'apply' and '--dry-run=server' not in args:
                applied.append(json.loads(Path(args[-1]).read_text()))
            return 'ok'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / 'manifest.json'
            file.write_text(json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': [obj]}))
            with patch.object(rollout, 'kubectl', side_effect=kube), patch.object(rollout, 'health', side_effect=[RuntimeError('unhealthy'), None] if fail else None):
                if fail:
                    with self.assertRaisesRegex(RuntimeError, 'unhealthy'):
                        rollout.rollout(file, root / 'result')
                else:
                    rollout.rollout(file, root / 'result', rehearse=rehearse)
            result = json.loads((root / 'result/result.json').read_text())
        return applied, result

    def test_success_does_not_restore(self):
        applied, result = self.run_case()
        self.assertEqual(len(applied), 1)
        self.assertEqual(result['status'], 'deployed_and_healthy')

    def test_failure_restores_old_template_and_fails_run(self):
        applied, result = self.run_case(fail=True)
        self.assertEqual(applied[-1]['items'][0]['spec']['template']['metadata']['annotations']['version'], 'old')
        self.assertEqual(result['rollback'], 'verified')

    def test_explicit_rehearsal_performs_actual_restore(self):
        applied, result = self.run_case(rehearse=True)
        self.assertIn('furcast.io/rollback-rehearsal', applied[0]['items'][0]['spec']['template']['metadata']['annotations'])
        self.assertNotIn('furcast.io/rollback-rehearsal', applied[-1]['items'][0]['spec']['template']['metadata']['annotations'])
        self.assertEqual(result['status'], 'rolled_back')
