"""Native monthly reference, split units, stop clock and funded execution tests."""
from dataclasses import asdict

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.engines.monthly_price_stop import monthly_stop_reference


def case():
    cal = xcals.get_calendar('XNYS')
    all_days = cal.sessions_in_range('2023-03-30', '2023-05-05').tz_localize(None)
    dates = all_days[all_days >= '2023-04-03']
    frame = pd.DataFrame(dict(open=100., high=140., low=50., close=100., volume=100000.), index=all_days)
    cfg = dict(initial_cash=1000., us_cash_account=True, us_whole_shares=True,
        us_commission=0., us_minimum_fee=0., slippage_us=0., position_adjustment='rebalance', interval='1D',
        equity_profit_guard=True, equity_profit_guard_mode='month_reference_loss10',
        rebalance_mask=['2023-04-03', '2023-04-12', '2023-05-01'],
        us_settlement_dates=[str(d.date()) for d in cal.sessions_in_range('2023-03-01', '2023-06-01')])
    return dates, cfg, {'A.US': frame}, pd.DataFrame({'A.US': 1.}, index=dates)


def run(dates, config, frames, targets):
    engine = GlobalEquityEngine(config, market='us')
    engine._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}), targets,
                          list(frames), rebalance_selector=lambda scores, held: {s: v for s, v in scores.items() if v > 0})
    return engine


def test_month_reference_is_prior_true_exchange_close_not_first_fill():
    dates, cfg, frames, targets = case(); f = frames['A.US']
    f.loc['2023-03-30', 'close'] = 800
    f.loc['2023-04-03', ['open', 'close']] = 110
    r = monthly_stop_reference('A.US', f, dates[0], [])
    assert r['anchor'] == '2023-03-31' and r['reference_close'] == 100 and r['stop_level'] == 90


def test_boundary_close_queues_actual_next_open_gap_and_blocks_same_month():
    dates, cfg, frames, targets = case(); f = frames['A.US']
    f.loc['2023-04-05', 'close'] = 90
    f.loc['2023-04-06', 'open'] = 70
    engine = run(dates, cfg, frames, targets)
    exits = [x for x in engine.fill_records if x.reason == 'profit_guard']
    assert len(exits) == 1 and exits[0].timestamp == pd.Timestamp('2023-04-06')
    assert exits[0].execution_price == 70
    entries = [x.timestamp for x in engine.fill_records if x.action == 'open']
    assert entries == [pd.Timestamp('2023-04-03'), pd.Timestamp('2023-05-01')]
    assert engine._cash_journal


def test_intraday_low_without_completed_close_breach_does_not_trigger():
    dates, cfg, frames, targets = case()
    engine = run(dates, cfg, frames, targets)
    assert all(x.reason != 'profit_guard' for x in engine.fill_records)


def test_new_month_expires_prior_month_pending_before_new_election():
    dates, cfg, frames, targets = case()
    frames['A.US'].loc['2023-04-28', 'close'] = 89
    engine = run(dates, cfg, frames, targets)
    assert all(x.reason != 'profit_guard' for x in engine.fill_records)
    assert any(r.get('reason') == 'monthly_reference_reset' for r in engine._profit_guard_journal)
    may = next(r for r in engine._profit_guard_journal if r['event'] == 'observe' and r['date'] == '2023-05-01')
    assert may['reference_close'] == 89


def test_known_split_rebases_reference_and_native_held_quantity():
    dates, cfg, frames, targets = case(); f = frames['A.US']
    cfg['us_corporate_actions'] = [dict(symbol='A.US', date='2023-04-10', kind='split', ratio=2., priority=0, source='synthetic unit fixture')]
    for name in ['open', 'high', 'low', 'close']:
        f.loc['2023-04-10':, name] /= 2
    engine = run(dates, cfg, frames, targets)
    row = next(r for r in engine._profit_guard_journal if r['event'] == 'observe' and r['date'] == '2023-04-10')
    assert row['quantity'] == 20 and row['reference_close'] == 50 and row['split_ratio'] == 2
    assert not row['pending'] and all(x.reason != 'profit_guard' for x in engine.fill_records)


def test_pending_exit_survives_supported_split_at_next_open():
    dates, cfg, frames, targets = case(); f = frames['A.US']
    f.loc['2023-04-05', 'close'] = 89
    cfg['us_corporate_actions'] = [dict(symbol='A.US', date='2023-04-06', kind='split', ratio=2., priority=0, source='synthetic unit fixture')]
    for name in ['open', 'high', 'low', 'close']:
        f.loc['2023-04-06':, name] /= 2
    engine = run(dates, cfg, frames, targets)
    exit_fill = next(x for x in engine.fill_records if x.reason == 'profit_guard')
    assert abs(exit_fill.signed_quantity) == 20 and exit_fill.execution_price == 50


def test_missing_exact_anchor_cannot_use_older_bar_or_entry_price():
    dates, cfg, frames, targets = case(); frames['A.US'] = frames['A.US'].drop(pd.Timestamp('2023-03-31'))
    with pytest.raises(ValueError, match='UNKNOWN_MONTHLY_STOP_REFERENCE'):
        run(dates, cfg, frames, targets)


@pytest.mark.parametrize('kind', ['unsupported', 'distribution', 'merger'])
def test_non_split_parent_or_incoming_child_reference_is_unknown(kind):
    dates, cfg, frames, targets = case()
    event = dict(symbol='B.US', child='A.US', date='2023-04-05', kind=kind)
    with pytest.raises(ValueError, match='UNKNOWN_MONTHLY_STOP_ACTION'):
        monthly_stop_reference('A.US', frames['A.US'], pd.Timestamp('2023-04-06'), [event])


def test_future_price_and_action_perturbations_preserve_reference_and_native_prefix():
    dates, cfg, frames, targets = case(); f = frames['A.US']
    a = monthly_stop_reference('A.US', f, dates[2], [])
    changed = f.copy();changed.loc[changed.index > dates[2], ['open', 'high', 'low', 'close']] *= 11
    b = monthly_stop_reference('A.US', changed, dates[2], [dict(symbol='A.US', date='2024-01-02', kind='split', ratio=7)])
    assert a == b
    first = run(dates, cfg, frames, targets)
    later = run(dates, cfg, {'A.US': changed}, targets)
    assert [r for r in first._profit_guard_journal if r['date'] <= str(dates[2].date())] == [r for r in later._profit_guard_journal if r['date'] <= str(dates[2].date())]
    assert [asdict(x) for x in first.fill_records if x.timestamp <= dates[2]] == [asdict(x) for x in later.fill_records if x.timestamp <= dates[2]]


def test_disabled_new_mode_preserves_native_cash_and_fill_evidence():
    dates, cfg, frames, targets = case();cfg['equity_profit_guard'] = False
    a = run(dates, cfg, frames, targets)
    cfg.pop('equity_profit_guard_mode');b = run(dates, cfg, frames, targets)
    assert [asdict(x) for x in a.fill_records] == [asdict(x) for x in b.fill_records]
    assert a._cash_journal == b._cash_journal and not a._profit_guard_journal
