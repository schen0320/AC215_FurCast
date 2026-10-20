"""Describe daily other-exit hazard and assess the proposed dashboard d_min."""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data_io import load_split
from src.paths import FIGURES_DIR, RESULTS_DIR, load_config


def exact_binomial_interval(events, at_risk, alpha=0.05):
    if at_risk == 0:
        return np.nan, np.nan
    lower = 0.0 if events == 0 else float(beta.ppf(alpha / 2, events, at_risk - events + 1))
    upper = 1.0 if events == at_risk else float(beta.ppf(1 - alpha / 2, events + 1, at_risk - events))
    return lower, upper


def early_exit_table(labels, max_day=30):
    times = labels.time.to_numpy(dtype=float)
    events = labels.event_type.to_numpy(dtype=int)
    rows = []
    cumulative = 0
    n = len(labels)
    for day in range(max_day + 1):
        at_risk = int((times >= day).sum())
        count = int(((events == 2) & (times >= day) & (times < day + 1)).sum())
        lower, upper = exact_binomial_interval(count, at_risk)
        cumulative += count
        rows.append({'day': day, 'at_risk': at_risk, 'other_exits': count,
                     'hazard': count / at_risk if at_risk else np.nan,
                     'hazard_ci_lower': lower, 'hazard_ci_upper': upper,
                     'cumulative_other_exit_share': cumulative / n})
    return pd.DataFrame(rows)


def choose_d_min(table, configured=7):
    reference = table.loc[table.day.between(14, 30), 'hazard'].mean()
    target = 1.5 * reference
    candidates = table.loc[table.day.between(0, 30) & table.hazard.le(target), 'day']
    selected = int(candidates.iloc[0]) if not candidates.empty else None
    return configured if selected is not None and abs(selected - configured) <= 2 else selected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    _, labels, _ = load_split('train')
    table = early_exit_table(labels, config['curve_grid_max'] if config['curve_grid_max'] < 30 else 30)
    result_path = RESULTS_DIR / 'product_v1' / 'early_exit_hazard.csv'
    result_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(result_path, index=False)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    axes[0].plot(table.day, table.hazard, color='#b34b36')
    axes[0].fill_between(table.day, table.hazard_ci_lower, table.hazard_ci_upper, color='#d98770', alpha=0.25)
    axes[0].set_ylabel('Other-exit daily hazard')
    axes[1].plot(table.day, table.cumulative_other_exit_share, color='#276b63')
    axes[1].set_ylabel('Cumulative other-exit share')
    axes[1].set_xlabel('Days since intake')
    fig.tight_layout()
    figure_path = FIGURES_DIR / 'early_exit_hazard.png'
    fig.savefig(figure_path, dpi=150)
    plt.close(fig)
    d_min = choose_d_min(table, config['dashboard_min_days'])
    decisions_path = result_path.parent / 'decisions.json'
    decisions = json.loads(decisions_path.read_text()) if decisions_path.exists() else {}
    decisions['dashboard_min_days'] = d_min
    decisions['d_min_working_value'] = config['dashboard_min_days']
    decisions_path.write_text(json.dumps(decisions, indent=2) + '\n')
    print(f'd_min={d_min}; wrote {result_path} and {figure_path}')
    return d_min


if __name__ == '__main__':
    main()