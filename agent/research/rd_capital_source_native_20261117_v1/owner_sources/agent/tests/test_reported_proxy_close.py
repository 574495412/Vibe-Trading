from copy import deepcopy
import pandas as pd
import pytest
from backtest.loaders.reported_proxy_close import reconstruct_reported_proxy_at_close


def source():
    return dict(asof='2024-03-28T20:05Z',symbols=['TEST'],lifecycle_exclusion=None,market_proxy_unknown_reason=None,
        nominal_quote='100',market_value_proxy='100000',reported_shares=dict(status='AVAILABLE_REPORTED_SHARES',
            accession='Q',form='10-Q',report_date='2023-12-31',filed_date='2024-03-15',
            available_at='2024-03-15T20:00Z',observation_date='2024-03-01',unit='shares',
            tag='dei:EntityCommonStockSharesOutstanding',value='1000',source_rows=[
                dict(accn='Q',form='10-Q',end='2024-03-01',filed='2024-03-15',val=1000)]),
        rolled_shares=dict(status='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES',value='1000',events=[]))


def calculate(row,**kw):
    params=dict(symbol='TEST',asof='2024-03-28T20:00Z',source_date='2024-03-28',nominal_quote=100,quote_session='2024-03-28');params.update(kw)
    return reconstruct_reported_proxy_at_close(row,**params)


def test_components_rebuilt_without_mutating_source_clock():
    row=source();prior=deepcopy(row);actual=calculate(row)
    assert actual['status']=='KNOWN_REPORTED_MARKET_PROXY'and actual['value']=='100000'
    assert pd.Timestamp(actual['original_snapshot_at'])>pd.Timestamp(actual['asof'])
    assert row==prior and not actual['historical_firstseen_certified']


def test_no_selected_future_share_or_older_rescue():
    row=source();row['reported_shares']['available_at']='2024-03-28T20:01Z'
    assert calculate(row)['reason']=='selected_shares_not_available_at_close'


@pytest.mark.parametrize('change',[lambda r:r.update(market_proxy_unknown_reason='missing_quote'),
    lambda r:r.update(symbols=['TEST','OTHER']),lambda r:r.update(asof='2024-03-28T20:06Z'),
    lambda r:r.update(lifecycle_exclusion='unknown'),lambda r:r['reported_shares'].update(tag='wrong')])
def test_unknown_or_unverified_source_stays_unknown(change):
    row=source();change(row);assert calculate(row)['status']=='UNKNOWN'


@pytest.mark.parametrize('kw',[dict(quote_session='2024-03-27'),dict(asof='2024-03-28T20:05Z'),dict(asof='2024-03-28T19:59Z')])
def test_wrong_session_or_clock_rejected(kw):
    with pytest.raises(ValueError):calculate(source(),**kw)


def test_quote_binding_not_rewritten():
    assert calculate(source(),nominal_quote=101)['status']=='UNKNOWN'
