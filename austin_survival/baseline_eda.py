"""Step A: EDA for the competing-risks baseline. Train drives all conclusions; validation is only compared.

python baseline_eda.py
Outputs: results/product_v1/eda_*.csv|json and results/product_v1/figures/eda_*.png
"""
import json
import argparse
import warnings
import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import AalenJohansenFitter
import train_only_preprocessing  # noqa: F401  (needed to unpickle the fitted preprocessor)
from furcast_data import AAC_FEATURES, TZ
from src.data_io import FEATURES, SRC, results_dir
from src.paths import load_config

SEED = 42
H = 90
GRID = np.arange(0, H + 1)
EVAL = (30, 60, 90)
OUT = results_dir() / 'product_v1'
FIG = OUT / 'figures'
CATEGORICAL = [c for c in AAC_FEATURES if c not in ('age_days_approx', 'intake_month')]
COLORS = {'adopt': 'tab:green', 'other': 'tab:red', 'shelter': 'lightgray'}
MIN_PLOT_N = 100
AGE_BINS = [0, 365.25 / 2, 365.25 * 2, 365.25 * 7, np.inf]
AGE_LABELS = ['<6m', '6m-2y', '2-7y', '7y+']


def load(split):
    y = pd.read_csv(SRC / f'labels_{split}.csv')
    f = pd.read_csv(FEATURES)
    d = y.merge(f, on='episode_id', validate='one_to_one')
    local = pd.to_datetime(d.prediction_time, utc=True).dt.tz_convert(TZ)
    d['quarter'] = local.dt.year.astype(str) + 'Q' + local.dt.quarter.astype(str)
    d['month'] = local.dt.strftime('%Y-%m')
    age = pd.cut(d.age_days_approx, AGE_BINS, labels=AGE_LABELS, right=False).astype(object)
    d['age_group'] = age.where(d.age_days_approx.notna(), 'unknown')
    return d


def _step(series, grid):
    idx, vals = series.index.values, series.values
    pos = np.searchsorted(idx, grid, side='right') - 1
    return np.where(pos >= 0, vals[np.clip(pos, 0, None)], 0.0)


def fit_cif(time, event):
    """Aalen-Johansen CIFs for causes 1 and 2 on the daily grid, with lifelines 95% bands."""
    res = {'n': len(time), 'n_adopt': int((event == 1).sum()), 'n_other': int((event == 2).sum())}
    for c in (1, 2):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')  # lifelines warns about tied durations; ties are jittered with a fixed seed
            f = AalenJohansenFitter(jitter_level=1e-4, seed=SEED).fit(np.asarray(time), np.asarray(event), event_of_interest=c)
        ci = f.confidence_interval_.fillna(0.0)
        res[f'cif{c}'] = _step(f.cumulative_density_.iloc[:, 0], GRID)
        # lifelines labels the AJ lower/upper columns inconsistently, so order them explicitly
        res[f'lo{c}'] = _step(ci.min(axis=1), GRID)
        res[f'hi{c}'] = _step(ci.max(axis=1), GRID)
    res['surv'] = np.clip(1 - res['cif1'] - res['cif2'], 0, 1)
    return res


def cif_row(res, **keys):
    d = dict(keys, n=res['n'], n_adopt=res['n_adopt'], n_other=res['n_other'])
    for c, name in ((1, 'adopt'), (2, 'other')):
        for t in EVAL:
            d[f'cif_{name}_{t}'] = float(res[f'cif{c}'][t])
            d[f'lo_{name}_{t}'] = float(res[f'lo{c}'][t])
            d[f'hi_{name}_{t}'] = float(res[f'hi{c}'][t])
    return d


def stacked(ax, res, title):
    ax.stackplot(GRID, res['cif1'], res['cif2'], res['surv'], colors=[COLORS['adopt'], COLORS['other'], COLORS['shelter']],
                 labels=['CIF adopt', 'CIF other exit', 'S(t) in shelter'])
    for t in EVAL:
        ax.axvline(t, ls=':', c='k', lw=.7)
    text = '\n'.join(f"CIF_adopt({t})={res['cif1'][t]:.3f}" for t in EVAL)
    ax.text(.03, .97, text, transform=ax.transAxes, va='top', fontsize=8, bbox=dict(fc='white', alpha=.85, ec='none'))
    ax.set_title(f"{title} (n={res['n']})", fontsize=9)
    ax.set_xlim(0, H)
    ax.set_ylim(0, 1)
    ax.set_xlabel('days since intake')


def group_figure(d, col, name, rows):
    groups = d.groupby(col).size().sort_values(ascending=False)
    shown = groups[groups >= MIN_PLOT_N].index.tolist()
    for g, n in groups.items():
        sub = d[d[col] == g]
        if n >= 30:
            try:
                rows.append(cif_row(fit_cif(sub.time, sub.event_type), grouping=col, level=g))
                continue
            except Exception as e:  # too few events for the estimator
                print(f'skip {col}={g}: {e}')
        rows.append(dict(grouping=col, level=g, n=int(n)))
    ncols = min(3, len(shown))
    nrows = int(np.ceil(len(shown) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.6 * ncols, 3.6 * nrows), squeeze=False, sharey=True)
    for ax, g in zip(axes.ravel(), shown):
        sub = d[d[col] == g]
        stacked(ax, fit_cif(sub.time, sub.event_type), f'{col}={g}')
    for ax in axes.ravel()[len(shown):]:
        ax.axis('off')
    axes[0, 0].legend(loc='lower right', fontsize=7)
    fig.suptitle(f'Train CIF by {col} (groups with n>={MIN_PLOT_N}; others in CSV only)')
    fig.tight_layout()
    fig.savefig(FIG / f'eda_cif_by_{name}.png', dpi=130)
    plt.close(fig)


def a1(train, val):
    comp, qs = [], []
    for name, d in (('train', train), ('validation', val)):
        counts = d.event_type.value_counts()
        comp.append({'split': name, 'n': len(d), 'event_1_adopt': int(counts.get(1, 0)), 'event_2_other': int(counts.get(2, 0)),
                     'event_0_censored': int(counts.get(0, 0)), 'censoring_rate': float(counts.get(0, 0) / len(d))})
        for e, g in d.groupby('event_type').time:
            qs.append({'split': name, 'event_type': int(e), 'n': len(g), **{f'p{q}': float(g.quantile(q / 100)) for q in (25, 50, 75, 90)}})
    pd.DataFrame(comp).to_csv(OUT / 'eda_a1_outcome_composition.csv', index=False)
    pd.DataFrame(qs).to_csv(OUT / 'eda_a1_time_quantiles.csv', index=False)
    return comp, qs


def a2(train):
    rows = []
    overall = fit_cif(train.time, train.event_type)
    rows.append(cif_row(overall, grouping='overall', level='all'))
    fig, ax = plt.subplots(figsize=(6, 4))
    stacked(ax, overall, 'Train overall')
    ax.legend(loc='lower right', fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / 'eda_cif_overall.png', dpi=130)
    plt.close(fig)
    for col in ['species', 'intake_type', 'intake_condition', 'sex_at_intake', 'age_group']:
        group_figure(train, col, col, rows)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / 'eda_a2_cif_by_group.csv', index=False)
    return t


def a3(train):
    x = train.loc[train.event_type.eq(1), 'time']
    qs = {f'p{q}': float(x.quantile(q / 100)) for q in (10, 25, 50, 75, 90, 95, 99)} | {'max': float(x.max()), 'n': int(len(x))}
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(x, bins=np.logspace(np.log10(.5), np.log10(x.max()), 40), color=COLORS['adopt'], alpha=.8)
    ax.set_xscale('log')
    for k, c in (('p50', 'k'), ('p90', 'tab:blue'), ('p99', 'tab:purple')):
        ax.axvline(qs[k], ls='--', c=c, label=f'{k}={qs[k]:.1f}d')
    ax.set_xlabel('days to adoption (log scale)')
    ax.set_ylabel('count')
    ax.set_title('Train adopted animals: time to adoption (reference only: truncated at train C)')
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / 'eda_adoption_days_hist.png', dpi=130)
    plt.close(fig)
    (OUT / 'eda_a3_adoption_days_quantiles.json').write_text(json.dumps(qs, indent=2))
    return qs


def band(ax, res, label, **kw):
    line, = ax.plot(GRID, res['cif1'], label=label, **kw)
    ax.fill_between(GRID, res['lo1'], res['hi1'], color=line.get_color(), alpha=.15)


def a4(train, val):
    rows, results = [], {}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
    for q, g in sorted(train.groupby('quarter')):
        results[f'train_{q}'] = r = fit_cif(g.time, g.event_type)
        rows.append(cif_row(r, series=f'train_{q}', max_followup_days=float(g.time.max())))
        band(axes[0], r, f'{q} (n={r["n"]})')
    axes[0].set_title('Train: CIF adoption by intake quarter')
    results['train'], results['validation'] = fit_cif(train.time, train.event_type), fit_cif(val.time, val.event_type)
    for k, d in (('train', train), ('validation', val)):
        rows.append(cif_row(results[k], series=f'{k}_overall', max_followup_days=float(d.time.max())))
        band(axes[1], results[k], f'{k} (n={results[k]["n"]})')
    axes[1].set_title('Overall CIF adoption: train vs validation')
    for ax in axes:
        for t in EVAL:
            ax.axvline(t, ls=':', c='k', lw=.7)
        ax.set_xlabel('days since intake')
        ax.legend(fontsize=8)
        ax.set_xlim(0, H)
    axes[0].set_ylabel('CIF adoption')
    fig.tight_layout()
    fig.savefig(FIG / 'eda_adoption_cif_drift.png', dpi=130)
    plt.close(fig)
    t = pd.DataFrame(rows)
    t.to_csv(OUT / 'eda_a4_drift.csv', index=False)
    cmp = []
    for h in EVAL:
        a, b = results['train'], results['validation']
        cmp.append({'t': h, 'train': float(a['cif1'][h]), 'validation': float(b['cif1'][h]), 'diff': float(b['cif1'][h] - a['cif1'][h]),
                    'ci_overlap': bool(max(a['lo1'][h], b['lo1'][h]) <= min(a['hi1'][h], b['hi1'][h]))})
    pd.DataFrame(cmp).to_csv(OUT / 'eda_a4_train_vs_validation_adopt.csv', index=False)
    return t, cmp


def a5(train, val):
    proc = joblib.load(SRC / 'train_fitted_preprocessor.joblib')
    enc = proc.named_transformers_['cat'].named_steps['encode']
    rows, summary = [], []
    fig, axes = plt.subplots(2, 3, figsize=(16, 8))
    for i, col in enumerate(CATEGORICAL):
        cats = list(enc.categories_[i])
        rare = set(enc.infrequent_categories_[i]) if enc.infrequent_categories_[i] is not None else set()
        tc, vc = train[col].value_counts(), val[col].value_counts()
        for v in tc.index:
            rows.append({'feature': col, 'value': v, 'train_n': int(tc[v]), 'train_share': float(tc[v] / len(train)),
                         'val_n': int(vc.get(v, 0)), 'val_share': float(vc.get(v, 0) / len(val)), 'merged_by_min_frequency': v in rare})
        summary.append({'feature': col, 'levels_in_train': len(cats), 'levels_merged': len(rare),
                        'train_rows_merged_share': float(train[col].isin(rare).mean()),
                        'val_rows_merged_share': float(val[col].isin(rare).mean()),
                        'val_rows_unseen_in_train_share': float((~val[col].isin(cats)).mean())})
        top = tc.head(12)[::-1]
        ax = axes.ravel()[i]
        ax.barh([str(v)[:28] for v in top.index], top.values / len(train), color=['tab:orange' if v in rare else 'tab:blue' for v in top.index])
        ax.set_title(f"{col}: {len(cats)} levels, {len(rare)} merged ({summary[-1]['train_rows_merged_share']:.1%} of rows)", fontsize=9)
        ax.set_xlabel('train share')
        ax.tick_params(axis='y', labelsize=7)
    fig.suptitle('Train category frequencies (top 12; orange = pooled by min_frequency)')
    fig.tight_layout()
    fig.savefig(FIG / 'eda_feature_frequency.png', dpi=130)
    plt.close(fig)
    pd.DataFrame(rows).to_csv(OUT / 'eda_a5_category_frequencies.csv', index=False)
    pd.DataFrame(summary).to_csv(OUT / 'eda_a5_merge_summary.csv', index=False)

    both = pd.concat([train.assign(split='train'), val.assign(split='validation')])
    m = both.groupby('month').agg(n=('episode_id', 'size'), missing_share=('intake_condition', lambda s: float((s == '__MISSING__').mean())),
                                  split=('split', lambda s: s.iloc[0] if s.nunique() == 1 else 'mixed'))
    m.to_csv(OUT / 'eda_a5_intake_condition_missing_by_month.csv')
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(m.index, m.missing_share, marker='o')
    ax.set_ylim(0, 1)
    ax.set_ylabel('share of intake_condition == __MISSING__')
    ax.set_title('intake_condition missingness by intake month (train + validation)')
    ax.tick_params(axis='x', rotation=60)
    ax.axvline('2026-01', ls='--', c='gray')
    fig.tight_layout()
    fig.savefig(FIG / 'eda_intake_condition_missing_by_month.png', dpi=130)
    plt.close(fig)
    return pd.DataFrame(summary), m


def main(argv=None):
    global SEED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=None)
    config = load_config(parser.parse_args(argv).config)
    FIG.mkdir(parents=True, exist_ok=True)
    SEED = int(config['seed'])
    np.random.seed(SEED)
    train, val = load('train'), load('validation')
    comp, qs = a1(train, val)
    print(pd.DataFrame(comp).to_string(index=False)); print(pd.DataFrame(qs).round(2).to_string(index=False))
    cif = a2(train)
    cols = ['grouping', 'level', 'n', 'n_adopt', 'n_other', 'cif_adopt_30', 'cif_adopt_60', 'cif_adopt_90', 'cif_other_30', 'cif_other_90']
    print(cif[cols].round(3).to_string(index=False))
    print(json.dumps(a3(train), indent=1))
    drift, cmp = a4(train, val)
    print(drift[['series', 'n', 'max_followup_days', 'cif_adopt_30', 'cif_adopt_60', 'cif_adopt_90']].round(3).to_string(index=False))
    print(pd.DataFrame(cmp).round(3).to_string(index=False))
    summary, miss = a5(train, val)
    print(summary.round(4).to_string(index=False)); print(miss.round(3).to_string())


if __name__ == '__main__':
    main()
