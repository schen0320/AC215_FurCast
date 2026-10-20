"""Check observed event support for each 30-day landmark window."""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data_io import load_split
from src.paths import RESULTS_DIR, load_config


def calculate_support(labels, split, windows, min_at_risk, min_events_per_cause):
    rows = []
    time = labels.time.to_numpy(dtype=float)
    event = labels.event_type.to_numpy(dtype=int)
    for lo in windows:
        hi = lo + 30
        at_landmark = ((event == 0) & (time >= lo)) | ((event != 0) & (time > lo))
        adoption = int(((event == 1) & (time > lo) & (time <= hi)).sum())
        other = int(((event == 2) & (time > lo) & (time <= hi)).sum())
        at_risk = int(at_landmark.sum())
        rows.append({'split': split, 'lo': lo, 'hi': hi, 'at_risk': at_risk,
                     'adoption_events': adoption, 'other_exit_events': other,
                     'supported': at_risk >= min_at_risk and min(adoption, other) >= min_events_per_cause})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    gate = config['support_gate']
    rows = []
    for split in ('train', 'validation'):
        _, labels, _ = load_split(split)
        rows.extend(calculate_support(labels, split, (0, 30, 60), gate['min_at_risk'], gate['min_events_per_cause']))
    result = pd.DataFrame(rows)
    output = RESULTS_DIR / 'product_v1' / 'window_support.csv'
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output, index=False)
    lo30_ok = result.loc[result.lo.eq(30), 'supported'].all()
    dashboard_max = config['dashboard_max_days'] if lo30_ok else 30
    decisions_path = output.parent / 'decisions.json'
    decisions = json.loads(decisions_path.read_text()) if decisions_path.exists() else {}
    decisions['dashboard_max_days'] = dashboard_max
    decisions['window_support_pass'] = bool(result.supported.all())
    decisions_path.write_text(json.dumps(decisions, indent=2) + '\n')
    print(result.to_string(index=False))
    print(f'Wrote {output}; dashboard_max_days={dashboard_max}')
    return result


if __name__ == '__main__':
    main()