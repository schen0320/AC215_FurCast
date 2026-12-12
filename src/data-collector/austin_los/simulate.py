"""Isolated deterministic Austin fixtures; never production data."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .snapshots import INTAKES, OUTCOMES

def simulate(root, revision=0):
    """Reproducible public-schema fixtures, never real animal records or production data."""
    rng = np.random.default_rng(42)
    intakes, outcomes = [], []
    for period, start in enumerate(['2027-01-01', '2027-06-01', '2027-09-05']):
        for n in range(180):
            intake = pd.Timestamp(start) + pd.Timedelta(int(rng.integers(0, 35)), unit="D")
            age = int(rng.integers(40, 4000))
            # Both competing causes depend on features; enough long stays for d30.
            adopt = rng.exponential(20 + age / 35)
            other = rng.exponential(140 - age / 40)
            duration = max(1, int(min(adopt, other)))
            if n in (2, 3, 4, 5):
                # Include long stays/censoring with support through the serving horizon.
                intake, duration = pd.Timestamp(start), 110
            animal = f'sim-{period}-{n}'
            if period == 0 and n == 1:
                age += revision
            row = dict(animal_id=animal, source_date=intake.isoformat(), type='Dog' if age > 1800 else 'Cat',
                       source_name='Stray', sex='Male' if n % 2 else 'Female', primary_breed='Mixed',
                       primary_color='Black', intake_health_condition='Normal',
                       date_of_birth=(intake - pd.Timedelta(age, unit="D")).isoformat())
            intakes.append(row)
            outcomes.append(dict(animal_id=animal, intake_date=intake.isoformat(),
                                 outcome_date=(intake + pd.Timedelta(duration, unit="D")).isoformat(),
                                 outcome_status='Adopted' if adopt < other else 'Reclaimed', days_in_shelter=duration))
    Path(root).mkdir(parents=True, exist_ok=False)
    for name, rows in [(INTAKES, intakes), (OUTCOMES, outcomes)]:
        (Path(root) / f'{name}.json').write_text(json.dumps(rows))
