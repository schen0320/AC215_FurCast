"""Run maintained inference CLIs in their own dependency environments."""
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


class InferenceUnavailable(Exception):
    pass


class InferenceTimeout(Exception):
    pass


class CLIBackends:
    def __init__(self, runner=subprocess.run):
        self.runner = runner

    def run(self, module, arguments):
        project = ROOT / 'src/model-training' / module
        python = os.environ.get(f'{module.upper()}_PYTHON', str(project / '.venv/bin/python'))
        environment = os.environ.copy()
        environment['PYTHONPATH'] = os.pathsep.join([
            str(ROOT / 'src/model-training'), str(ROOT / 'src/data-processor'),
            str(ROOT / 'src/model-deploy'), environment.get('PYTHONPATH', '')])
        try:
            result = self.runner([python, *map(str, arguments)], cwd=ROOT, env=environment,
                                 capture_output=True, text=True, timeout=120, check=True)
            output = json.loads(result.stdout)
            if not isinstance(output, dict):
                raise ValueError('Expected an object')
            # Reject nonfinite JSON from a failing model implementation.
            json.dumps(output, allow_nan=False)
            return output
        except subprocess.TimeoutExpired as exc:
            raise InferenceTimeout() from exc
        except (OSError, subprocess.CalledProcessError, ValueError) as exc:
            raise InferenceUnavailable() from exc

    def adoption(self, split, row):
        return self.run('adoption_prediction', [
            ROOT / 'src/model-deploy/adoption_prediction/predict.py',
            '--model', os.environ.get('ADOPTION_MODEL_PATH', ROOT / 'results/petfinder_adoption/experiments/baseline_v1/models/baseline_model.joblib'),
            '--data-dir', os.environ.get('ADOPTION_DATA_DIR', ROOT / 'results/petfinder_adoption/preprocessing'),
            '--split', split, '--row', row])

    def pawpularity(self, image):
        return self.run('pawpularity', [ROOT / 'src/model-deploy/pawpularity/predict.py',
            '--artifacts', os.environ.get('PAWPULARITY_MODEL_DIR', ROOT / 'results/pawpularity/experiments/baseline_v1'),
            '--image', image, '--threads', '2'])

    def breed(self, image):
        result = self.run('breed_identification', ['-m', 'breed_identification.predict',
            '--checkpoint', os.environ.get('BREED_MODEL_PATH', ROOT / 'results/breed_identification/experiments/product_v1/best_model.pth'),
            '--image', image, '--top-k', '3', '--json'])
        result.pop('image', None)  # The CLI's temporary server path is not public output.
        return result
