"""Standard-library-only gates to run BEFORE opening held-out data.

Artifact verification reads four pinned files, never deserializes a model, and
does not read a dataset. claim_once consumes a fresh output directory even if a
later scoring step fails; it never resumes, deletes, or overwrites old evidence.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time


FILE_FIELDS = ('model_file', 'preprocessor_file', 'feature_names_file', 'schema_file')
KINDS = ('cox', 'lgbm')
DYNAMIC_FEATURES = ['landmark_day', 'age_at_landmark_days']
DATASET_FILES = {'X_train.npz', 'X_validation.npz', 'X_test.npz', 'labels_train.csv',
                 'labels_validation.csv', 'labels_test.csv', 'labels_and_splits.csv',
                 'intake_features.csv'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _hex(value, length, name):
    _require(isinstance(value, str) and re.fullmatch('[0-9a-fA-F]{%d}' % length, value),
             name + ' must be a full hexadecimal digest')
    return value.lower()


def _names(value, n, context):
    _require(isinstance(value, list) and len(value) == n
             and all(isinstance(x, str) and x.strip() for x in value),
             context + ': expected the complete ordered feature-name list')
    _require(len(set(value)) == n, context + ': feature names must be unique')
    return list(value)


def validate_selection(selection, kind):
    """Return an independent spec copy; hashes are keyed by the four *_file keys.

    code_commit is selection-level. Each models[kind] pins its data_dvc_md5,
    paths, hashes, n_encoded_features and ordered encoded feature_names.
    This function performs no file reads.
    """
    _require(kind in KINDS, 'kind must be cox or lgbm')
    _require(isinstance(selection, dict) and selection.get('status') == 'frozen_before_test',
             'Selection must have status frozen_before_test')
    commit = _hex(selection.get('code_commit'), 40, 'code_commit')
    models = selection.get('models')
    _require(isinstance(models, dict) and isinstance(models.get(kind), dict),
             'Selection must contain models[' + kind + ']')
    spec = deepcopy(models[kind])
    n = spec.get('n_encoded_features')
    _require(type(n) is int and n > 0, 'n_encoded_features must be a positive integer')
    spec['feature_names'] = _names(spec.get('feature_names'), n, 'Selection')
    version = spec.get('data_dvc_md5')
    _require(isinstance(version, str) and re.fullmatch(r'[0-9a-fA-F]{32}(?:\.dir)?', version),
             'data_dvc_md5 must identify a frozen DVC file/directory')
    spec['data_dvc_md5'] = version.lower()
    hashes = spec.get('hashes')
    _require(isinstance(hashes, dict) and set(hashes) == set(FILE_FIELDS),
             'hashes must contain exactly the four *_file keys')
    spec['hashes'] = {key: _hex(hashes[key], 64, 'hashes.' + key) for key in FILE_FIELDS}
    for key in FILE_FIELDS:
        value = spec.get(key)
        _require(isinstance(value, str) and value.strip() and '\x00' not in value,
                 key + ' must be a nonempty path string')
        _require(Path(value).name not in DATASET_FILES, 'Dataset targets are prohibited in artifact verification')
    _require(len(set(spec[key] for key in FILE_FIELDS)) == 4, 'The four artifact paths must be distinct')
    if 'code_commit' in spec:
        _require(_hex(spec['code_commit'], 40, 'model code_commit') == commit,
                 'Model and selection code_commit differ')
    spec.update(kind=kind, code_commit=commit, status='frozen_before_test')
    return spec


def verify_artifacts(spec):
    """Verify pinned bytes/JSON contracts, without loading executable pickle data."""
    _require(isinstance(spec, dict), 'spec must be a validated selection object')
    spec = validate_selection({'status': spec.get('status'), 'code_commit': spec.get('code_commit'),
                               'models': {spec.get('kind'): spec}}, spec.get('kind'))
    payloads, observed = {}, {}
    for key in FILE_FIELDS:
        path = Path(spec[key]).expanduser()
        _require(path.is_file(), key + ' must reference a regular artifact file')
        # Resolve the target basename too, so a symlink cannot disguise a dataset.
        _require(path.resolve().name not in DATASET_FILES, 'Dataset target symlink is prohibited')
        payload = path.read_bytes()
        actual = hashlib.sha256(payload).hexdigest()
        _require(actual == spec['hashes'][key], key + ': SHA256 mismatch')
        _require(bool(payload), key + ': empty artifact')
        payloads[key] = payload
        observed[key] = {'sha256': actual, 'size': len(payload)}
    names = json.loads(payloads['feature_names_file'])
    names = _names(names, spec['n_encoded_features'], 'Artifact')
    _require(names == spec['feature_names'], 'Artifact encoded feature order differs from frozen selection')
    schema = json.loads(payloads['schema_file'])
    _require(isinstance(schema, dict), 'schema_file must contain an object')
    _require(schema.get('feature_names') == names, 'Schema encoded feature order differs')
    if 'n_features' in schema:
        expected = len(names) + (2 if spec['kind'] == 'lgbm' else 0)
        _require(type(schema['n_features']) is int and schema['n_features'] == expected,
                 'Schema model feature count differs from encoded/dynamic contract')
    if 'features' in schema:
        expected_names = names + (DYNAMIC_FEATURES if spec['kind'] == 'lgbm' else [])
        features = schema['features']
        _require(isinstance(features, list) and all(isinstance(x, dict) for x in features),
                 'Schema features must be ordered objects')
        _require([x.get('name') for x in features] == expected_names, 'Schema full model feature order differs')
    return {'status': 'verified', 'kind': spec['kind'], 'artifact_hashes': observed,
            'n_encoded_features': len(names), 'feature_order_verified': True,
            'schema_feature_order_verified': True, 'model_deserialized': False,
            'preprocessor_deserialized': False, 'dataset_read': False}


def claim_once(out_dir, selection_sha256, kind, model_sha256):
    """Exclusively create output/intent; return the written intent dictionary.

    A pre-existing directory (even empty), file, or dangling symlink is refused.
    If writing fails after mkdir, retain the directory as consumed evidence.
    """
    _require(kind in KINDS, 'kind must be cox or lgbm')
    selection_sha256 = _hex(selection_sha256, 64, 'selection_sha256')
    model_sha256 = _hex(model_sha256, 64, 'model_sha256')
    output = Path(out_dir).expanduser().absolute()  # Do not resolve a dangling symlink.
    output.mkdir(parents=True, exist_ok=False)
    intent = {'status': 'scoring_not_started',
              'created_at_utc': datetime.now(timezone.utc).isoformat(),
              'created_unix_seconds': time.time(), 'selection_sha256': selection_sha256,
              'kind': kind, 'model_sha256': model_sha256}
    with (output / 'intent.json').open('x', encoding='utf-8') as stream:
        json.dump(intent, stream, indent=2, allow_nan=False)
        stream.write('\n')
    return intent
