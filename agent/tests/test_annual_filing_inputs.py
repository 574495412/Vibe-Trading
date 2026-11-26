from copy import deepcopy
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.annual_filing_inputs import admit_annual_inputs, annual_snapshot_panel


def annual():
    def field(value, end='2022-12-31', start=None):
        return {'status': 'AVAILABLE', 'unit': 'USD', 'value': str(value), 'end': end, 'start': start,
                'source_rows': [{'accn': 'A', 'start': start, 'end': end, 'val': value,
                                 'form': '10-K', 'filed': '2023-02-01'}]}
    return {'accession': 'A', 'available_at': '2023-02-01T21:30:00Z', 'annual_start': '2022-01-01',
            'period_end': '2022-12-31', 'annual_start_conflict': False,
            'fields': {'assets': field(200), 'previous_assets': field(100, '2021-12-31'),
                       'revenue': field(300, start='2022-01-01'),
                       'gross_profit': {'status': 'UNKNOWN', 'reason': 'missing'}}}


def facts(cost=220, **changes):
    row = {'val': cost, 'start': '2022-01-01', 'end': '2022-12-31', 'accn': 'A', 'form': '10-K', 'filed': '2023-02-01', **changes}
    return {'facts': {'us-gaap': {'CostOfRevenue': {'units': {'USD': [row]}}}}}


def admit(a=None, f=None, asof='2023-02-02T21:05:00Z'):
    return admit_annual_inputs(a or annual(), asof=asof, companyfacts=f or facts())


def test_same_filing_annual_growth_and_derived_gross_profit():
    result = admit()
    assert result['fund:asset_growth'] == 1
    assert result['fund:gross_profitability'] == .4
    assert result['gross_profit_source'] == 'revenue_minus_cogs'


@pytest.mark.parametrize('part', ['assets', 'previous_assets', 'revenue'])
@pytest.mark.parametrize('mutation', ['unit', 'accession', 'period', 'source_value'])
def test_invalid_field_lineage_stays_unknown(part, mutation):
    a = annual(); row = a['fields'][part]
    if mutation == 'unit': row['unit'] = 'HKD'
    elif mutation == 'accession': row['source_rows'][0]['accn'] = 'FUTURE'
    elif mutation == 'period': row['end'] = '2020-12-31'
    else: row['source_rows'][0]['val'] += 1
    result = admit(a)
    expected = 'fund:gross_profitability' if part == 'revenue' else 'fund:asset_growth'
    assert np.isnan(result[expected])


@pytest.mark.parametrize('change', [{'accn': 'FUTURE'}, {'start': '2021-01-01'}, {'filed': '2023-02-03'}, {'form': '10-Q'}])
def test_costs_cannot_cross_filings_periods_or_availability(change):
    assert np.isnan(admit(f=facts(**change))['fund:gross_profitability'])


def test_conflicting_costs_or_direct_gross_profit_are_not_rescued():
    f = facts(); f['facts']['us-gaap']['CostOfRevenue']['units']['USD'].append({**f['facts']['us-gaap']['CostOfRevenue']['units']['USD'][0], 'val': 210})
    assert np.isnan(admit(f=f)['fund:gross_profitability'])
    a = annual(); a['fields']['gross_profit'] = deepcopy(a['fields']['revenue'])
    a['fields']['gross_profit'].update(value='90'); a['fields']['gross_profit']['source_rows'][0]['val'] = 90
    result = admit(a)
    assert np.isnan(result['fund:gross_profitability']) and result['fund:asset_growth'] == 1


def test_future_stale_conflicted_and_naive_clocks():
    for time in ['2023-02-01T21:29:59Z', '2025-02-01T00:00Z']:
        assert all(np.isnan(admit(asof=time)[k]) for k in ['fund:asset_growth', 'fund:gross_profitability'])
    a = annual(); a['annual_start_conflict'] = True
    assert np.isnan(admit(a)['fund:asset_growth'])
    with pytest.raises(ValueError, match='timezone-aware'):
        admit(asof='2023-02-02')


def test_unknown_monthly_snapshot_invalidates_previous_whole_row():
    a = annual()
    source = {'annual_records': {'A': a}, 'states': {'2023-02-28': {'status': 'DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED', 'accession': 'A'},
                                                    '2023-03-31': {'status': 'UNKNOWN', 'accession': 'A'}}}
    dates = pd.to_datetime(['2023-02-27', '2023-02-28', '2023-03-01', '2023-03-31', '2023-04-03'])
    clocks = pd.Series(pd.to_datetime([str(d.date()) + 'T21:05Z' for d in dates]), index=dates)
    snapshots = {'2023-02-28': '2023-02-28T21:05Z', '2023-03-31': '2023-03-31T21:05Z'}
    panel = annual_snapshot_panel(source, snapshot_clocks=snapshots, decision_clocks=clocks, companyfacts=facts())
    assert panel['fund:asset_growth'].isna().tolist() == [True, False, False, True, True]
    # Future snapshot/fact append cannot modify earlier daily rows.
    earlier = annual_snapshot_panel(source, snapshot_clocks={'2023-02-28': snapshots['2023-02-28']}, decision_clocks=clocks.iloc[:3], companyfacts=facts())
    pd.testing.assert_frame_equal(panel.iloc[:3], earlier)


def test_daily_expiry_does_not_wait_for_next_monthly_snapshot():
    source = {'annual_records': {'A': annual()}, 'states': {'2023-02-28': {'status': 'DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED', 'accession': 'A'}}}
    dates = pd.to_datetime(['2023-02-28', '2023-03-06', '2023-04-30'])
    clocks = pd.Series(pd.to_datetime([str(d.date()) + 'T21:05Z' for d in dates]), index=dates)
    panel = annual_snapshot_panel(source, snapshot_clocks={'2023-02-28': '2023-02-28T21:05Z'}, decision_clocks=clocks, companyfacts=facts(), max_age_days=30)
    assert panel['fund:asset_growth'].isna().tolist() == [False, True, True]
