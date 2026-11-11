"""Wrap the same standalone submission function as a KFP Python component."""
from pathlib import Path
import sys
from kfp import dsl

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'model-training/austin_los'))
from submit import submit_training

model_training = dsl.component(
    func=submit_training, base_image='python:3.12-slim',
    packages_to_install=['google-cloud-aiplatform==1.165.1'])
