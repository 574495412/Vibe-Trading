"""Economic math, fixed-window missingness and causal monthly input contracts."""
from copy import deepcopy
import hashlib

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.cboe_vix import cboe_vix_session_inputs
from backtest.loaders.monthly_vix_beta_inputs import monthly_vix_beta_inputs
from src.factors.registry import Registry


@pytest.fixture
def data():
    cal = xcals.get_calendar('XNYS', start='2023-11-01', end='2024-05-01')
    index = cal.sessions_in_range('2023-12-01', '2024-04-30')
    rng = np.random.default_rng(1619)
    v = pd.DataFrame({'DATE': index.strftime('%m/%d/%Y')})
    levels = 20+np.cumsum(rng.normal(0, .3, len(index)))
    for name in ['OPEN', 'HIGH', 'LOW', 'CLOSE']: v[name] = levels
    body = v.to_csv(index=False).encode()
    vix = cboe_vix_session_inputs(body, index, source_sha256=hashlib.sha256(body).hexdigest())['data']
    factors = pd.DataFrame({'Mkt-RF': rng.normal(0, .01, len(index)), 'RF': .0001}, index=index)
    delta = vix.vix_close-vix.vix_previous_close
    rr = pd.DataFrame({s: factors.RF+.004+.7*factors['Mkt-RF']+b*delta
        for s,b in [('A', .003), ('B', -.007), ('C', 0.)]})
    dates = pd.DatetimeIndex(['2024-01-31', '2024-02-29', '2024-03-28'])
    return dict(stock_returns=rr, blocked=rr*0 > 1, factors=factors, vix=vix,
        decisions=dates, eligible=pd.DataFrame(True, index=dates, columns=rr.columns),
        cash_dividends_included=False, french_release_model='prior_month_by_next_month_end_counterfactual')


def test_recovers_conditional_exposure_and_intercept(data):
    r = monthly_vix_beta_inputs(**data)
    np.testing.assert_allclose(r['beta'], np.broadcast_to([.003, -.007, 0.], (3,3)), atol=1e-14, rtol=0)
    np.testing.assert_allclose(r['market_beta'], .7, atol=1e-13, rtol=0)
    np.testing.assert_allclose(r['intercept'], .004, atol=1e-14, rtol=0)
    assert all(r['joint_observations'].iloc[1:].eq(20).all())
    assert not r['historical_firstseen_certified'] and not r['french_publication_certified']


def test_registry_uses_fixed_negative_direction(data):
    r = monthly_vix_beta_inputs(**data)
    got = Registry().compute('core_equity_neg_vix_beta_20', dict(close=r['beta']*0+100,
        lagged_vix_beta=r['beta'], selection_eligible=r['selection_eligible']))
    pd.testing.assert_frame_equal(got, -r['beta'])
    assert got['A'].lt(0).all() and got['B'].gt(0).all()


def test_fifteen_pairs_admitted_fourteen_unknown_no_calendar_compression(data):
    cal = xcals.get_calendar('XNYS'); span = cal.sessions_window(pd.Timestamp('2024-01-31'), -20)
    data['stock_returns'].loc[span[-5:], 'A'] = np.nan
    data['stock_returns'].loc[span[-6:], 'B'] = np.nan
    r = monthly_vix_beta_inputs(**data)
    assert r['joint_observations'].loc['2024-02-29'].tolist() == [15,14,20]
    assert r['beta'].at[pd.Timestamp('2024-02-29'), 'A'] == pytest.approx(.003)
    assert pd.isna(r['beta'].at[pd.Timestamp('2024-02-29'), 'B'])


def test_identity_boundary_censors_affected_and_next_return(data):
    data['blocked'].loc['2024-01-16', 'A'] = True
    r = monthly_vix_beta_inputs(**data)
    assert r['joint_observations'].at[pd.Timestamp('2024-02-29'), 'A'] == 18
    assert r['joint_observations'].at[pd.Timestamp('2024-02-29'), 'B'] == 20


def test_current_month_and_future_changes_leave_past_exact(data):
    before = monthly_vix_beta_inputs(**data); changed = deepcopy(data)
    changed['stock_returns'].loc['2024-02-01':] += .1
    changed['factors'].loc['2024-02-01':] *= 2
    changed['blocked'].loc['2024-02-01':] = True
    after = monthly_vix_beta_inputs(**changed)
    for name in ['beta', 'market_beta', 'intercept', 'joint_observations', 'status']:
        pd.testing.assert_frame_equal(before[name].loc[:'2024-02-29'], after[name].loc[:'2024-02-29'], check_exact=True)


def test_prefix_truncation_matches_full(data):
    original = monthly_vix_beta_inputs(**data); end = pd.Timestamp('2024-02-29')
    for key in ['stock_returns', 'blocked', 'factors', 'vix']: data[key] = data[key].loc[:end]
    data['decisions'] = data['decisions'][:2]; data['eligible'] = data['eligible'].iloc[:2]
    got = monthly_vix_beta_inputs(**data)
    pd.testing.assert_frame_equal(original['beta'].iloc[:2], got['beta'], check_exact=True)


def test_constant_or_collinear_design_remains_unknown(data):
    data['factors']['Mkt-RF'] = data['vix'].vix_close-data['vix'].vix_previous_close
    assert monthly_vix_beta_inputs(**data)['beta'].isna().all().all()


def test_ineligible_stock_stays_unknown(data):
    data['eligible']['A'] = False
    r = monthly_vix_beta_inputs(**data)
    assert r['beta']['A'].isna().all() and not r['selection_eligible']['A'].any()


@pytest.mark.parametrize('case', ['cash', 'publication', 'grid', 'monthend', 'eligibility', 'clock', 'previous_vix', 'numeric'])
def test_rejects_invalid_input_contract(data, case):
    if case == 'cash': data['cash_dividends_included'] = True
    if case == 'publication': data['french_release_model'] = 'historical_certified'
    if case == 'grid':
        for k in ['stock_returns', 'blocked', 'factors', 'vix']: data[k] = data[k].drop(data[k].index[20])
    if case == 'monthend':
        data['decisions'] = pd.DatetimeIndex(['2024-01-30'])
        data['eligible'] = data['eligible'].iloc[:1].set_axis(data['decisions'])
    if case == 'eligibility': data['eligible'] = data['eligible'].astype(float)
    if case == 'clock': data['vix']['available_at'] += pd.Timedelta(minutes=1)
    if case == 'previous_vix': data['vix']['vix_previous_close'] = 20.
    if case == 'numeric': data['stock_returns'] = data['stock_returns'].astype(str)
    with pytest.raises(ValueError): monthly_vix_beta_inputs(**data)
