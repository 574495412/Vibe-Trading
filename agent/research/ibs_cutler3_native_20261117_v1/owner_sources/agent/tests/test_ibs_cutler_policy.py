"""Fixed IBS policy plus real native cash execution; no account substitute."""
from copy import deepcopy
from dataclasses import asdict
import math

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from src.quantlib.ibs_cutler_policy import IBSCutlerPolicy


DAY = pd.Timestamp('2025-06-02')


def row(**changes):
    values = dict(close=100., ibs_rsi=25., ibs_latch=1., ibs_ibs=.4,
                  ibs_active=1., ibs_priority=1.)
    values.update(changes)
    return values


def position(symbol='A.US', size=10):
    return dict(size=size, entry_price=100., entry_time='2025-05-30T00:00:00',
                held_bars=1, campaign=dict(id='funded:'+symbol, metadata={}))


def state(positions=None, **changes):
    values = dict(equity=10000., available_cash=0.,
                  positions={} if positions is None else positions)
    values.update(changes)
    return values


def frames(symbols=('A.US',)):
    days = pd.bdate_range('2025-06-02', periods=9)
    data = {symbol: pd.DataFrame(dict(open=100., high=110., low=90., close=100.,
        volume=1000000., ibs_rsi=25., ibs_latch=1., ibs_ibs=.4,
        ibs_active=1., ibs_priority=1.), index=days) for symbol in symbols}
    return days, data


def native(data, policy='ibs_filtered', **changes):
    days = next(iter(data.values())).index
    dates = days[1:]
    config = dict(initial_cash=10000., us_cash_account=True,
        us_whole_shares=True, us_cash_day_orders=True,
        position_adjustment='hold', interval='1D', leverage=1,
        slippage_us=0., us_commission=0., us_minimum_fee=0.,
        us_settlement_dates=list(pd.bdate_range('2025-05-01', '2025-08-01').strftime('%Y-%m-%d')))
    config.update(changes)
    engine = GlobalEquityEngine(config, market='us')
    planner = IBSCutlerPolicy(policy)
    observed = {}
    def plan(bars, account, timestamp):
        observed[timestamp] = deepcopy(account)
        return planner.plan(bars, account, timestamp)
    codes = sorted(data)
    engine.configure_cash_day_orders(plan, dates, data, codes)
    closes = pd.DataFrame({s: f.close for s, f in data.items()}).reindex(dates)
    # Native day mode must ignore this deliberately nonzero target panel.
    engine._execute_bars(dates, data, closes,
                         pd.DataFrame(1., index=dates, columns=codes), codes)
    return engine, observed


def test_a_latch_can_enter_between_thresholds_and_ibs_tie_is_invested():
    orders = IBSCutlerPolicy().plan({'A.US': row(ibs_ibs=.5)}, state(), DAY)
    assert len(orders) == 1 and orders[0]['kind'] == 'buy_open'
    assert orders[0]['quantity'] == 10 and orders[0]['cash_budget'] == 1000.
    assert orders[0]['metadata']['source_rsi'] == 25.
    assert orders[0]['metadata']['source_decision'] == '2025-06-02'


def test_actual_survivors_emit_no_rebalance_and_exit_cannot_reenter_same_name():
    bars = {'A.US': row(ibs_ibs=.5), 'B.US': row(ibs_latch=0.)}
    account = state({s: position(s) for s in bars})
    orders = IBSCutlerPolicy().plan(bars, account, DAY)
    assert orders == [dict(id='2025-06-02:B.US:sell_open', kind='sell_open',
        symbol='B.US', quantity=10, campaign_id='funded:B.US')]


def test_top_ten_slots_use_existing_priority_and_symbol_ties():
    held = {f'H{i}.US': position(f'H{i}.US') for i in range(9)}
    bars = {s: row() for s in held}
    bars.update({'Z.US': row(ibs_priority=2.), 'B.US': row(ibs_priority=3.),
                 'A.US': row(ibs_priority=3.)})
    orders = IBSCutlerPolicy().plan(bars, state(held), DAY)
    assert [o['symbol'] for o in orders] == ['A.US']


def test_exit_frees_a_slot_without_using_expected_sale_cash():
    held = {f'H{i}.US': position(f'H{i}.US') for i in range(10)}
    bars = {s: row() for s in held}
    bars['H0.US']['ibs_ibs'] = .6
    bars['NEW.US'] = row(close=333.)
    orders = IBSCutlerPolicy().plan(bars, state(held), DAY)
    assert [(o['symbol'], o['kind']) for o in orders] == [
        ('H0.US', 'sell_open'), ('NEW.US', 'buy_open')]
    assert orders[1]['quantity'] == 3 and orders[1]['cash_budget'] == 1000.


@pytest.mark.parametrize('change', [dict(ibs_latch=0.), dict(ibs_latch=math.nan),
    dict(ibs_rsi=math.nan), dict(ibs_ibs=.50001), dict(ibs_ibs=math.nan),
    dict(ibs_priority=math.nan), dict(close=0.), dict(close=1001.)])
def test_unknown_ineligible_or_zero_quantity_unheld_name_does_not_enter(change):
    assert IBSCutlerPolicy().plan({'A.US': row(**change)}, state(), DAY) == []


@pytest.mark.parametrize('change', [dict(ibs_rsi=math.nan),
    dict(ibs_latch=math.nan), dict(ibs_latch=2.), dict(ibs_ibs=math.nan)])
def test_unknown_held_state_is_not_rescued_by_empty_cash(change):
    with pytest.raises(ValueError, match='UNKNOWN_IBS_CUTLER_HELD'):
        IBSCutlerPolicy().plan({'A.US': row(**change)},
                              state({'A.US': position()}), DAY)


def test_latch_zero_can_exit_with_unknown_ibs_and_rsi_control_ignores_ibs():
    account = state({'A.US': position()})
    unknown = row(ibs_ibs=math.nan, ibs_active=math.nan)
    assert IBSCutlerPolicy('rsi_only').plan({'A.US': unknown}, account, DAY) == []
    assert IBSCutlerPolicy('rsi_only').plan({'A.US': unknown}, state(), DAY)[0]['kind'] == 'buy_open'
    unknown['ibs_latch'] = 0.
    assert IBSCutlerPolicy().plan({'A.US': unknown}, account, DAY)[0]['kind'] == 'sell_open'


def test_policy_and_positive_native_nav_required():
    with pytest.raises(ValueError): IBSCutlerPolicy('retuned')
    for equity in (0., math.nan, math.inf):
        account = state(); account['equity'] = equity
        with pytest.raises(ValueError, match='native equity'):
            IBSCutlerPolicy().plan({'A.US': row()}, account, DAY)


def test_native_next_open_holds_actual_shares_despite_price_and_nav_drift():
    days, data = frames()
    data['A.US'].loc[days[2]:, ['open', 'high', 'low', 'close']] *= 1.5
    engine, observed = native(data)
    opens = [f for f in engine.fill_records if f.action == 'open']
    assert len(opens) == 1 and opens[0].timestamp == days[1]
    assert opens[0].signed_quantity == 10 and opens[0].execution_price == 100.
    assert {p['positions']['A.US']['size'] for d, p in observed.items() if d > days[0]} == {10}
    assert observed[days[2]]['equity'] == 10500.
    assert all(not r['orders'] for r in engine._day_journal
               if r['event'] == 'plan' and not r['bootstrap'])


def test_native_ibs_exit_then_reentry_uses_independent_intermediate_rsi_latch():
    days, data = frames()
    data['A.US'].loc[days[1], ['ibs_ibs', 'ibs_active']] = [.8, 0.]
    engine, _ = native(data)
    opens = [f for f in engine.fill_records if f.action == 'open']
    exits = [f for f in engine.fill_records if f.reason == 'cash_day_sell_open']
    assert [f.timestamp for f in opens] == [days[1], days[3]]
    assert len(exits) == 1 and exits[0].timestamp == days[2]
    assert all(f.signed_quantity == 10 for f in opens)


def test_native_open_gap_cash_cap_retains_original_slippage_and_fee_model():
    days, data = frames()
    data['A.US'].loc[days[1], ['open', 'high', 'low', 'close']] = [200., 210., 190., 200.]
    engine, _ = native(data, slippage_us=.001, us_commission=.003, us_minimum_fee=1.)
    entry = next(f for f in engine.fill_records if f.action == 'open')
    assert entry.execution_price == pytest.approx(200.2)
    assert entry.signed_quantity == 4  # submitted10, actual slipped budget cap
    assert entry.fee == pytest.approx(4 * 200.2 * .003)
    assert min(r['available_cash'] for r in engine._cash_journal) >= 0.


def test_native_t_plus_one_sale_lock_is_not_reused_for_same_open_entries():
    old = tuple(f'A{i}.US' for i in range(10))
    new = tuple(f'B{i}.US' for i in range(10))
    days, data = frames(old + new)
    for symbol in old:
        data[symbol].loc[days[1]:, ['ibs_rsi', 'ibs_latch', 'ibs_active']] = [60., 0., 0.]
    for symbol in new:
        data[symbol].loc[days[0], ['ibs_rsi', 'ibs_latch', 'ibs_active']] = [60., 0., 0.]
    engine, observed = native(data)
    new_fills = [f for f in engine.fill_records if f.action == 'open' and f.symbol in new]
    assert len(new_fills) == 10 and {f.timestamp for f in new_fills} == {days[4]}
    assert observed[days[2]]['equity'] == 10000.
    assert observed[days[2]]['available_cash'] == observed[days[3]]['available_cash'] == 0.
    assert all(p['available_cash'] >= 0 for p in observed.values())


def test_native_fees_cash_fit_without_borrowing_or_increasing_intents():
    _, data = frames(tuple(f'A{i}.US' for i in range(10)))
    engine, _ = native(data, us_commission=.003, us_minimum_fee=1.)
    entries = [f for f in engine.fill_records if f.action == 'open']
    assert len(entries) == 10 and sum(f.signed_quantity for f in entries) == 99
    assert max(f.signed_quantity for f in entries) == 10
    assert min(r['available_cash'] for r in engine._cash_journal) >= 0.


def test_native_future_changes_cannot_modify_earlier_plans_or_fills():
    days, data = frames()
    data['A.US'].loc[days[1], ['ibs_ibs', 'ibs_active']] = [.8, 0.]
    first, _ = native(data)
    changed = deepcopy(data)
    changed['A.US'].loc[days[4]:, ['open', 'high', 'low', 'close']] *= 3
    changed['A.US'].loc[days[4]:, ['ibs_rsi', 'ibs_latch', 'ibs_active']] = [60., 0., 0.]
    second, _ = native(changed)
    assert [asdict(f) for f in first.fill_records if f.timestamp < days[4]] == [
        asdict(f) for f in second.fill_records if f.timestamp < days[4]]
    assert [r for r in first._day_journal if pd.Timestamp(r['date']) < days[4]] == [
        r for r in second._day_journal if pd.Timestamp(r['date']) < days[4]]


def test_native_unknown_held_feature_fails_before_an_invented_exit():
    days, data = frames()
    data['A.US'].loc[days[1], 'ibs_rsi'] = math.nan
    with pytest.raises(ValueError, match='UNKNOWN_IBS_CUTLER_HELD_STATE'):
        native(data)
