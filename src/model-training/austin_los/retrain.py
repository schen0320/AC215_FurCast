"""Fit both Austin models from scratch and record their train/tuning provenance."""
import hashlib
import json
from pathlib import Path
import pandas as pd


def animal_token(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def train_pair(current, combined, output, seed=42):
    from los_cox.scripts.train import run
    home = Path(__file__).resolve().parent
    models = {}
    for name, bundle in [('cox_cs', current), ('lgbm', combined)]:
        directory = Path(run(['--model', name, '--config', str(home / f'configs/{name}.yaml'),
                              '--data-uri', str(bundle), '--output-uri', str(output),
                              '--no-wandb', '--seed', str(seed)]))
        # Validation influences selection/early stopping, so include it as well.
        animals = set()
        for split in ('train', 'validation'):
            labels = pd.read_csv(Path(bundle) / f'labels_{split}.csv', dtype={'animal_id': str})
            animals.update(animal_token(value) for value in labels.animal_id)
        (directory / 'fit_provenance.json').write_text(json.dumps({
            'schema_version': 1, 'complete': True, 'identity_scope': 'source animal_id; legacy crosswalk not available',
            'training_mode': 'from_scratch', 'train_validation_animal_sha256': sorted(animals)}, indent=2))
        models[name] = directory
    return models


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args(argv)
    report = json.loads((args.prepared / 'preparation.json').read_text())
    if report['status'] != 'prepared':
        raise ValueError('Preprocessing did not complete')
    current = args.prepared / 'current'
    models = train_pair(current, current if report['simulated'] else args.prepared / 'combined', args.out, args.seed)
    (args.out / 'training.json').write_text(json.dumps({**report, 'training_mode': 'from_scratch',
        'models': {name: str(path.relative_to(args.out)) for name, path in models.items()}}, indent=2))


if __name__ == '__main__':
    main()
