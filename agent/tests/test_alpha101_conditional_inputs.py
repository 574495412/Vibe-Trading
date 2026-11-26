"""Conditional source support, source arithmetic and default compatibility."""
from copy import deepcopy
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.alpha101_inputs import alpha101_snapshots,CONDITIONAL_SUPPORTED,SUPPORTED,ADDITIONAL_SUPPORTED,CORRECTED_SUPPORTED
from src.factors.registry import Registry
from tests.test_alpha101_volume_range_inputs import inputs


def test_explicit_new_selection_does_not_change_old_default_or_optins():
    path=Path(__file__).parents[1]/'research/alpha101_conditional_native_20261117_v1/references/prior_alpha101_inputs.py.txt'
    spec=importlib.util.spec_from_loader('prior_conditional_input_owner',SourceFileLoader('prior_conditional_input_owner',str(path)))
    prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
    data=inputs();reg=Registry()
    for names in [None,list(ADDITIONAL_SUPPORTED),list(CORRECTED_SUPPORTED)]:
        old=prior.alpha101_snapshots(**data,registry=reg,identifiers=names)
        new=alpha101_snapshots(**data,registry=reg,identifiers=names)
        assert old['ledger']==new['ledger']and old['registry_errors']==new['registry_errors']
        for name in old['scores']:
            pd.testing.assert_frame_equal(old['scores'][name],new['scores'][name],check_exact=True)
            pd.testing.assert_frame_equal(old['support'][name],new['support'][name],check_exact=True)
    assert list(alpha101_snapshots(**data,registry=reg)['scores'])==list(SUPPORTED)


@pytest.mark.parametrize('name,span',[(k,v['close'])for k,v in CONDITIONAL_SUPPORTED.items()])
def test_exact_source_span_boundary_and_unneeded_volume(name,span):
    data=inputs();day=data['decision_clocks'].index[0];t=data['volume'].index.get_loc(day)
    data['boundaries'].iloc[t-span,0]=True
    data['boundaries'].iloc[t-span+1,1]=True
    data['volume'].loc[:,:]=np.nan
    result=alpha101_snapshots(**data,registry=Registry(),identifiers=[name])
    assert result['support'][name].at[day,'A']
    assert not result['support'][name].at[day,'B']
    assert pd.isna(result['scores'][name].at[day,'B'])


@pytest.mark.parametrize('name',list(CONDITIONAL_SUPPORTED))
def test_invalid_stock_excluded_before_score_and_current_rank(name):
    data=inputs();day=data['decision_clocks'].index[0];data['boundaries'].at[day,'H']=True
    result=alpha101_snapshots(**data,registry=Registry(),identifiers=[name])
    prefix={k:v.loc[:day,list('ABCDEFG')]for k,v in data['ohlc'].items()};prefix['volume']=data['volume'].loc[:day,list('ABCDEFG')]
    expected=Registry().compute(name,prefix).loc[day]
    pd.testing.assert_series_equal(result['scores'][name].loc[day,list('ABCDEFG')],expected,check_exact=True)
    assert pd.isna(result['scores'][name].at[day,'H'])


def test_future_and_actual_truncation_do_not_change_completed_scores():
    data=inputs();reg=Registry();names=list(CONDITIONAL_SUPPORTED)
    original=alpha101_snapshots(**data,registry=reg,identifiers=names)
    cutoff=data['decision_clocks'].index[1];changed=deepcopy(data)
    for x in changed['ohlc'].values():x.loc[x.index>cutoff]*=37
    changed['decision_clocks']=changed['decision_clocks'].loc[:cutoff];changed['eligible']=changed['eligible'].loc[:cutoff]
    future=alpha101_snapshots(**changed,registry=reg,identifiers=names)
    short={**changed,'ohlc':{k:v.loc[:cutoff]for k,v in data['ohlc'].items()},'volume':data['volume'].loc[:cutoff],'boundaries':data['boundaries'].loc[:cutoff]}
    truncated=alpha101_snapshots(**short,registry=reg,identifiers=names)
    for name in names:
        pd.testing.assert_frame_equal(original['scores'][name].loc[:cutoff],future['scores'][name],check_exact=True)
        pd.testing.assert_frame_equal(future['scores'][name],truncated['scores'][name],check_exact=True)


def test_conditional_rules_match_independent_complete_source_math():
    data=inputs();close=data['ohlc']['close'];reg=Registry();t=250
    d=close.diff().iloc[t-4:t+1];expected=d.iloc[-1].where((d.min()>0)|(d.max()<0),-d.iloc[-1])
    pd.testing.assert_series_equal(reg.compute('alpha101_009',data['ohlc']).iloc[t],expected,check_exact=True)
    x=((close.iloc[t-20]-close.iloc[t-10])/10)-((close.iloc[t-10]-close.iloc[t])/10)
    expected=pd.Series(np.where(x>.25,-1.,np.where(x<0,1.,-(close.iloc[t]-close.iloc[t-1]))),index=close.columns,name=close.index[t])
    pd.testing.assert_series_equal(reg.compute('alpha101_046',data['ohlc']).iloc[t],expected,check_exact=True)
    arg=[]
    for col in close:
        transformed=[]
        for k in range(t-4,t+1):
            returns=close[col].iloc[k-20:k+1].to_numpy();returns=returns[1:]/returns[:-1]-1
            value=returns.std(ddof=1)if returns[-1]<0 else close[col].iloc[k]
            transformed.append(value*value)
        arg.append(4-int(np.argmax(np.array(transformed)[::-1])))
    expected=pd.Series(arg,index=close.columns,name=close.index[t]).rank(pct=True)-.5
    pd.testing.assert_series_equal(reg.compute('alpha101_001',data['ohlc']).iloc[t],expected,check_exact=True)
