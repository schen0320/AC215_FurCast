import pytest
from los_cox_deploy.gke_release import require_eligible, target


def test_simulation_replay_and_rejected_never_deploy():
    good = {'simulated': False, 'evaluation_purpose': 'promotion', 'status': 'validated',
            'gate': {'eligible_for_deployment': True, 'policy_passed': True}}
    require_eligible(good)
    for changes in ({'simulated': True}, {'evaluation_purpose': 'historical-replay'}, {'status': 'rejected'}, {'gate': {}}):
        with pytest.raises(ValueError):
            require_eligible({**good, **changes})


def test_deploy_requires_current_version_and_changes_only_austin():
    current = {'apiVersion': 'apps/v1', 'kind': 'Deployment', 'metadata': {'name': 'austin', 'namespace': 'furcast'},
        'spec': {'template': {'metadata': {'annotations': {'furcast.io/model-release-sha256': 'a'*64}},
            'spec': {'containers': [{'name': 'austin', 'image': 'unchanged@sha256:abc', 'envFrom': []}]}}}}
    plan = {'release_sha256': 'b'*64, 'artifact_prefix': 'distributed/example', 'artifact_hashes': {}}
    with pytest.raises(ValueError, match='changed'):
        target(plan, current, 'c'*64)
    result = target(plan, current, 'a'*64)
    assert [obj['kind'] for obj in result['items']] == ['ConfigMap', 'Deployment']
    assert result['items'][1]['spec']['template']['spec']['containers'][0]['image'] == 'unchanged@sha256:abc'
    assert current['spec']['template']['metadata']['annotations']['furcast.io/model-release-sha256'] == 'a'*64
