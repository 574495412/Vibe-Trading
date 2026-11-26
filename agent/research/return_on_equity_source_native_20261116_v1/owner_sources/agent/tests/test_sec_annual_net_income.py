"""Annual income identity, clocks, sign and source ROE edge semantics."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.sec_annual_net_income import index_annual_net_income_facts, annual_net_income_snapshot
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings
from src.factors.registry import Registry

ACC = '0000000001-24-000001'


def fixture():
    selected = index_annual_operating_filings([dict(accessionNumber=ACC, reportDate='2023-12-31',
        filingDate='2024-02-01', form='10-K', acceptanceDateTime='2024-02-01T20:00:00Z')])[0]
    row = dict(accn=ACC, start='2023-01-01', end='2023-12-31', filed='2024-02-01', form='10-K', val=20)
    facts = dict(facts={'us-gaap': {'NetIncomeLoss': {'units': {'USD': [row]}}}})
    return selected, facts


def run(selected, facts, now='2024-03-01T21:00:00Z'):
    return annual_net_income_snapshot(selected, index_annual_net_income_facts(facts), asof=now)


@pytest.mark.parametrize('value', [20, 0, -20])
def test_signed_income(value):
    selected, facts = fixture()
    facts['facts']['us-gaap']['NetIncomeLoss']['units']['USD'][0]['val'] = value
    assert run(selected, facts)['value'] == str(value)


@pytest.mark.parametrize('problem', ['unit', 'accession', 'end', 'filed', 'form', 'quarter', 'point', 'start_conflict', 'value_conflict', 'bool', 'nan'])
def test_exact_selected_annual_flow(problem):
    selected, facts = fixture()
    node = facts['facts']['us-gaap']['NetIncomeLoss']
    row = node['units']['USD'][0]
    if problem == 'unit': node['units']['HKD'] = node['units'].pop('USD')
    elif problem == 'accession': row['accn'] = '0000000001-24-000002'
    elif problem == 'end': row['end'] = '2022-12-31'
    elif problem == 'filed': row['filed'] = '2024-02-02'
    elif problem == 'form': row['form'] = '10-Q'
    elif problem == 'quarter': row['start'] = '2023-10-01'
    elif problem == 'point': row.pop('start')
    elif problem == 'start_conflict': node['units']['USD'].append(dict(row, start='2023-01-02'))
    elif problem == 'value_conflict': node['units']['USD'].append(dict(row, val=30))
    elif problem == 'bool': row['val'] = True
    else: row['val'] = float('nan')
    assert run(selected, facts)['status'] == 'UNKNOWN'


def test_no_related_profit_tag_substitution():
    selected, facts = fixture()
    gaap = facts['facts']['us-gaap']
    gaap['ProfitLoss'] = gaap.pop('NetIncomeLoss')
    assert run(selected, facts)['status'] == 'UNKNOWN'


def test_clock_age_and_latest_amendment():
    selected, facts = fixture()
    assert run(selected, facts, '2024-02-01T20:30:00Z')['status'] == 'UNKNOWN'
    assert run(selected, facts, '2026-03-01T21:00:00Z')['status'] == 'UNKNOWN'
    changed = dict(selected, accession='0000000001-24-000002', form='10-K/A')
    assert run(changed, facts)['status'] == 'UNKNOWN'


def test_actual_future_facts_do_not_poison_history():
    selected, facts = fixture()
    changed = deepcopy(facts)
    rows = changed['facts']['us-gaap']['NetIncomeLoss']['units']['USD']
    rows.append(dict(rows[0], val=999999, filed='2025-02-01'))
    assert run(selected, changed) == run(selected, facts)


def test_source_ratio_negative_equity_zero_and_invalid():
    values = [(20, 100), (0, 100), (-20, 100), (20, -100), (-20, -100), (20, 0), (np.nan, 100), (20, np.inf)]
    cols = list('abcdefgh')
    inputs = {key: pd.DataFrame([[v[i] for v in values]], columns=cols, index=pd.to_datetime(['2024-03-28']))
              for key, i in [('fund:annual_parent_net_income', 0), ('fund:conditional_common_equity', 1)]}
    result = Registry().compute('core_annual_return_on_common_equity', inputs).iloc[0]
    np.testing.assert_allclose(result.to_numpy(), [.2, 0, -.2, -.2, .2, np.nan, np.nan, np.nan], equal_nan=True)


def test_factor_future_prefix():
    dates = pd.date_range('2024-01-01', periods=6)
    fields = {key: pd.DataFrame(np.ones((6, 3)) * value, index=dates, columns=list('abc'))
              for key, value in [('fund:annual_parent_net_income', 20), ('fund:conditional_common_equity', 100)]}
    registry = Registry()
    expected = registry.compute('core_annual_return_on_common_equity', fields).iloc[:3]
    changed = {key: frame.copy() for key, frame in fields.items()}
    changed['fund:annual_parent_net_income'].iloc[3:] *= 17
    changed['fund:conditional_common_equity'].iloc[3:] *= 3
    pd.testing.assert_frame_equal(expected, registry.compute('core_annual_return_on_common_equity', changed).iloc[:3])
