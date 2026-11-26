from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.chart_warmup_inputs import cached_chart_context


def fixture():
    dates=pd.date_range('2023-02-06',periods=50,freq='B')
    source=pd.DataFrame({k:np.arange(50,dtype=float)+100 for k in ['open','high','low','close','volume']},index=dates)
    source['high']+=1;source['low']-=1
    account=source.iloc[38:].copy()
    nominal=source.iloc[:,:4].rename(columns=lambda c:'nominal_candidate_'+c).reset_index(names='date')
    nominal['historical_symbol']='A';nominal['package_label']='A';nominal['provider_source']='yahoo'
    nominal['price_basis']='PROVIDER_EVENT_NORMALIZED_OHLC';nominal['error']=None
    volume=source[['volume']].reset_index(names='date');volume['ticker']='A';volume['source']='yahoo'
    return source,account,nominal,volume,dates[:39]


def test_prepend_only_real_past_context_and_keep_observed_account_exact():
    source,account,n,v,span=fixture();out=cached_chart_context(account,n,v,symbol='A',sessions=span)
    pd.testing.assert_frame_equal(out['frame'],source.reindex(span),check_exact=True)
    assert out['warmup_rows_added']==38 and out['asof_overlap_rows']==1 and out['reason'] is None


def test_future_source_values_identity_and_units_cannot_change_current_admission():
    source,account,n,v,span=fixture();before=cached_chart_context(account,n,v,symbol='A',sessions=span)
    changed=n.copy();changed.loc[changed.date>span[-1],'package_label']='FUTURE';changed.loc[changed.date>span[-1],'price_basis']='UNKNOWN'
    future=v.copy();future.loc[future.date>span[-1],'volume']=np.nan
    after=cached_chart_context(account,changed,future,symbol='A',sessions=span)
    pd.testing.assert_frame_equal(before['frame'],after['frame'],check_exact=True)
    assert before['reason']==after['reason'] and before['warmup_rows_added']==after['warmup_rows_added']


def test_source_decimal_text_preserves_roundtrip_overlap_precision():
    source,account,n,v,span=fixture()
    for field in ['open','high','low','close']:
        account.loc[span[-1],field]=138.33999633789062
        n['nominal_candidate_'+field]=n['nominal_candidate_'+field].astype(object)
        n.loc[n.date==span[-1],'nominal_candidate_'+field]='138.33999633789062'
    out=cached_chart_context(account,n,v,symbol='A',sessions=span)
    assert out['reason'] is None and out['frame'].loc[span[-1],'close']==138.33999633789062


@pytest.mark.parametrize('kind',['mismatch','duplicate','units','volume','provider'])
def test_unknown_source_context_never_overwrites_existing_bars(kind):
    source,account,n,v,span=fixture()
    if kind=='mismatch':n.loc[n.date==span[-1],'nominal_candidate_close']+=.001
    if kind=='duplicate':n=pd.concat([n,n.iloc[[0]]])
    if kind=='units':n.loc[0,'price_basis']='TOTAL_RETURN_ADJUSTED'
    if kind=='volume':v.loc[0,'volume']=np.nan
    if kind=='provider':v.loc[0,'source']='other'
    out=cached_chart_context(account,n,v,symbol='A',sessions=span)
    assert out['reason'] and out['warmup_rows_added']==0
    assert out['frame'].iloc[:38].isna().all().all()
    pd.testing.assert_frame_equal(out['frame'].iloc[38:],account.iloc[:1],check_exact=True)
