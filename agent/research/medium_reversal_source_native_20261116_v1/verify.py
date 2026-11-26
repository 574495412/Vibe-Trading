"""Independent raw-day to month, six lags, products and native FA audit."""
from contextlib import closing
from math import fsum, prod, sqrt
import sqlite3
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from scipy.stats import spearmanr
from common import HERE, read, save, sha, panel


def equal_amount(a, b, *, tolerance=1e-12):
    if pd.isna(a):
        assert pd.isna(b)
    else:
        assert pd.notna(b) and abs(a - b) <= max(tolerance, abs(a) * tolerance), (a, b)


def main():
    assert not (HERE / 'independent_verification.json').exists()
    p = read(HERE / 'research_protocol.json')
    f = read(HERE / 'implementation_freeze.json')
    out = HERE / 'runtime/analysis'
    for path, expected in {**f['owner_hashes'], **f['input_hashes'], **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    price, blocked, base = [panel(p['inputs'][key]) for key in ['price', 'nonordinary', 'baseline']]
    native_close, native_return, native_events = [pd.read_csv(out / name, index_col=0, float_precision='round_trip')
        for name in ['monthly_close.csv', 'monthly_return.csv', 'monthly_events.csv']]
    raw = panel(out / 'raw.csv')
    fields = {name: panel(out / (name + '.csv')) for name in ['close', 'selection_eligible'] +
              [f'reversal_month_lag{lag}' for lag in range(13, 19)]}
    cal = xcals.get_calendar('XNYS', start=price.index[0] - pd.Timedelta(days=40),
                             end=price.index[-1] + pd.Timedelta(days=40))
    periods = pd.period_range(price.index[0].to_period('M'), price.index[-1].to_period('M'), freq='M')
    month_closes, returns, events, ends = {}, {}, {}, {}
    monthly_cells = 0
    for month in periods:
        sessions = cal.sessions_in_range(month.start_time, month.end_time.normalize())
        ends[month] = sessions[-1]
        for symbol in base:
            quotes = [price.at[day, symbol] if day in price.index else np.nan for day in sessions]
            closing = quotes[-1] if all(np.isfinite(value) and value > 0 for value in quotes) else np.nan
            boundary = any(day not in blocked.index or blocked.at[day, symbol] for day in sessions)
            month_closes[month, symbol], events[month, symbol] = closing, boundary
            before = month_closes.get((month - 1, symbol), np.nan)
            value = closing / before - 1 if np.isfinite(closing) and np.isfinite(before) else np.nan
            returns[month, symbol] = value
            equal_amount(closing, native_close.at[str(month), symbol], tolerance=0.)
            equal_amount(value, native_return.at[str(month), symbol])
            assert bool(native_events.at[str(month), symbol]) == boundary
            monthly_cells += 1
    ratios = input_cells = old_products = 0
    max_product_error = max_lr_error = 0.
    old = panel(out / 'existing_old_momentum.csv')
    lr = panel(out / 'duplicate_LR_source.csv')
    for day in base.index:
        month = day.to_period('M')
        assert day == ends[month]
        for symbol in base:
            close = month_closes[month, symbol]
            equal_amount(close, fields['close'].at[day, symbol], tolerance=0.)
            identity = all((month - lag, symbol) in events and not events[month - lag, symbol] for lag in range(1, 38))
            eligible = pd.notna(base.at[day, symbol]) and identity
            assert bool(fields['selection_eligible'].at[day, symbol]) == eligible
            previous = []
            for lag in range(13, 19):
                value = returns.get((month - lag, symbol), np.nan)
                equal_amount(value, fields[f'reversal_month_lag{lag}'].at[day, symbol])
                previous.append(value)
                input_cells += 1
            allowed = eligible and np.isfinite(close) and close > 0 and all(np.isfinite(v) and v > -1 for v in previous)
            expected = 1 - prod(1 + v for v in previous) if allowed else np.nan
            equal_amount(expected, raw.at[day, symbol])
            if pd.notna(expected):
                ratios += 1
                max_product_error = max(max_product_error, abs(expected - raw.at[day, symbol]))
            older = [returns.get((month - lag, symbol), np.nan) for lag in range(13, 37)]
            expected_old = prod(1 + v for v in older) - 1 if all(np.isfinite(v) for v in older) else np.nan
            equal_amount(expected_old, old.at[day, symbol])
            if pd.notna(expected_old):
                old_products += 1
                max_lr_error = max(max_lr_error, abs(expected_old - old.at[day, symbol]))
            equal_amount(-expected_old if eligible else np.nan, lr.at[day, symbol])
    assert input_cells == 6 * 42 * 495 and ratios == int(raw.notna().sum().sum())
    pd.testing.assert_frame_equal(old, panel(p['inputs']['existing_old_momentum']), check_exact=True)
    duplicate = read(out / 'LR_duplicate_admission.json')
    assert duplicate['compared_finite_cells'] == old_products
    assert duplicate['new_Registry_definitions'] == duplicate['new_FA_calls'] == duplicate['native_accounts'] == 0
    screen = read(HERE / 'screen_results.json')
    ic_rows = nav_points = 0
    max_ic = max_nav = 0.
    summaries = []
    for split, summary in screen['summaries'].items():
        folder = out / 'diagnostics' / split
        factor = pd.read_csv(folder / 'factor.csv', index_col=0, parse_dates=True)
        labels = pd.read_csv(folder / 'returns.csv', index_col=0, parse_dates=True)
        ic, nav = panel(folder / 'analysis/ic_series.csv'), panel(folder / 'analysis/group_equity.csv')
        running, values = np.ones(5), []
        for day in factor.index:
            shared = [s for s in factor if np.isfinite(factor.at[day, s]) and np.isfinite(labels.at[day, s])]
            correlation = spearmanr([factor.at[day, s] for s in shared], [labels.at[day, s] for s in shared]).statistic
            error = abs(float(ic.loc[day].iloc[0]) - correlation)
            assert error < 1e-12
            max_ic = max(max_ic, error)
            ic_rows += 1
            values.append(correlation)
            ordered = sorted(shared, key=lambda s: factor.at[day, s])
            groups = [[] for _ in range(5)]
            for rank, symbol in enumerate(ordered, 1):
                groups[min(4, max(0, (5 * (rank - 1) - 1) // (len(ordered) - 1)))].append(symbol)
            running *= 1 + np.array([fsum(float(labels.at[day, s]) for s in group) / len(group) for group in groups])
            error = float(np.max(np.abs(running - nav.loc[day].to_numpy())))
            assert error < 1e-12
            max_nav = max(max_nav, error)
            nav_points += 5
        mean = fsum(values) / len(values)
        std = sqrt(fsum((v - mean) ** 2 for v in values) / (len(values) - 1))
        expected = dict(ic_mean=round(mean, 6), ic_std=round(std, 6), ir=round(mean / std, 4),
                        ic_positive_ratio=round(sum(v > 0 for v in values) / len(values), 4), ic_count=len(values))
        assert expected == summary
        summaries.append(dict(split=split, exact_native_summary_match=True))
    artifact = read(out / 'sdm_registration.json')['artifact']
    with closing(sqlite3.connect((out / 'sdm/strategy_store.db').as_uri() + '?mode=ro', uri=True)) as db:
        status, horizon = db.execute('SELECT status,decay_horizon FROM artifacts WHERE id=?', (artifact['id'],)).fetchone()
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert horizon == 252 and benches == 0
    if not screen['conditional_account_admission']:
        assert status == 'disabled'
    for path, expected in {**f['owner_hashes'], **f['input_hashes'], **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    save(HERE / 'independent_verification.json', dict(monthly_stock_cells=monthly_cells,
        original_daily_input_cells=int(price.size), original_decision_cells=42 * 495,
        exact_calendar_lag_input_cells=input_cells, independent_MR_products=ratios,
        max_MR_product_error=max_product_error, independent_LR_products=old_products,
        max_LR_product_error=max_lr_error, existing_old_component_exact=True,
        actual_IC_rows=ic_rows, actual_group_NAV_points=nav_points,
        max_IC_error=max_ic, max_NAV_error=max_nav, independent_summary_checks=summaries,
        actual_SQLite_status=status, actual_bench_rows=benches, registration_decay_horizon=horizon,
        no_independent_account_engine=True, goal_complete=False))
    print('VERIFIED_MEDIUM_REVERSAL', monthly_cells, ratios, old_products, ic_rows, nav_points, status, flush=True)


if __name__ == '__main__':
    main()
