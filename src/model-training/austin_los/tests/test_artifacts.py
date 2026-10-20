import sys
import subprocess

import joblib
import pytest

from los_cox.artifacts import load_artifact
from los_cox.models import ridge_days
from los_cox_data import train_only_preprocessing


def test_load_namespaced_model(tmp_path):
    path = tmp_path / 'model.joblib'
    joblib.dump(ridge_days.RidgeDays(), path)
    assert isinstance(load_artifact(path), ridge_days.RidgeDays)


@pytest.mark.parametrize('module,name,attribute', [
    (ridge_days, 'src.models.ridge_days', 'RidgeDays'),
    (train_only_preprocessing, 'train_only_preprocessing', '_month_sin_cos'),
])
def test_load_legacy_artifact_without_leaking_module_aliases(tmp_path, monkeypatch, module, name, attribute):
    path = tmp_path / 'legacy.joblib'
    value = getattr(module, attribute)
    with monkeypatch.context() as legacy:
        legacy.setitem(sys.modules, name, module)
        legacy.setattr(value, '__module__', name)
        joblib.dump(value, path)
    previous = sys.modules.get(name)
    assert load_artifact(path) is value
    assert sys.modules.get(name) is previous


def test_failed_load_restores_module_aliases(tmp_path):
    names = ('src', 'train_only_preprocessing', 'src.models', 'src.models.cox_cr')
    previous = {name: sys.modules.get(name) for name in names}
    with pytest.raises(FileNotFoundError):
        load_artifact(tmp_path / 'absent.joblib')
    assert {name: sys.modules.get(name) for name in names} == previous


def test_legacy_model_loads_without_repository_on_sys_path(tmp_path, monkeypatch):
    path = tmp_path / 'legacy.joblib'
    with monkeypatch.context() as legacy:
        legacy.setitem(sys.modules, 'src.models.ridge_days', ridge_days)
        legacy.setattr(ridge_days.RidgeDays, '__module__', 'src.models.ridge_days')
        joblib.dump(ridge_days.RidgeDays(), path)
    subprocess.run([
        sys.executable, '-I', '-c',
        'import sys; from los_cox.artifacts import load_artifact; '
        'from los_cox.models.ridge_days import RidgeDays; '
        'assert isinstance(load_artifact(sys.argv[1]), RidgeDays); '
        'assert "src" not in sys.modules',
        str(path),
    ], check=True, cwd=tmp_path)
