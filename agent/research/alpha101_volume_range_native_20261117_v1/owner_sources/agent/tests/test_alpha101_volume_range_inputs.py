from copy import deepcopy
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.alpha101_inputs import alpha101_snapshots,SUPPORTED,ADDITIONAL_SUPPORTED
from src.factors.registry import Registry


def inputs():
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2022-01-01');dates=cal.sessions_in_range('2020-01-02','2021-12-31')
    rng=np.random.default_rng(951);columns=list('ABCDEFGH')
    close=pd.DataFrame(50*np.exp(rng.normal(.001,.02,(len(dates),8)).cumsum(axis=0)),index=dates,columns=columns)
    volume=pd.DataFrame(rng.integers(10,10000,close.shape),index=dates,columns=columns,dtype=float)
    selected=dates[[250,255,260]]
    return dict(ohlc=dict(close=close,high=close*1.02,low=close*.98,open=close*.99),volume=volume,
        boundaries=close.eq(0),decision_clocks=pd.Series([cal.session_close(d)+pd.Timedelta(minutes=5)for d in selected],index=selected),
        eligible=pd.DataFrame(True,index=selected,columns=columns))


def test_opt_in_matches_native_registry_and_default_stays_original():
    data=inputs();registry=Registry();names=list(ADDITIONAL_SUPPORTED)
    result=alpha101_snapshots(**data,registry=registry,identifiers=names)
    assert set(result['scores'])==set(names)and result['registry_calls']==9 and not result['registry_errors']
    for name in names:
        for day in data['decision_clocks'].index:
            native=registry.compute(name,{**{k:v.loc[:day]for k,v in data['ohlc'].items()},'volume':data['volume'].loc[:day]})
            pd.testing.assert_series_equal(result['scores'][name].loc[day],native.loc[day],check_exact=True)
    assert set(alpha101_snapshots(**data,registry=registry)['scores'])==set(SUPPORTED)


def test_invalid_stock_excluded_before_nested_rank_not_after():
    data=inputs();day=data['decision_clocks'].index[0];data['boundaries'].at[day,'H']=True
    native=alpha101_snapshots(**data,registry=Registry(),identifiers=['alpha101_013'])
    cohort=list('ABCDEFG');prefix={k:v.loc[:day,cohort]for k,v in data['ohlc'].items()};prefix['volume']=data['volume'].loc[:day,cohort]
    expected=Registry().compute('alpha101_013',prefix).loc[day]
    pd.testing.assert_series_equal(native['scores']['alpha101_013'].loc[day,cohort],expected,check_exact=True)
    assert pd.isna(native['scores']['alpha101_013'].at[day,'H'])


def test_missing_formation_inputs_and_unit_crossing_are_not_filled():
    data=inputs();day=data['decision_clocks'].index[0];position=data['volume'].index.get_loc(day)
    data['volume'].iloc[position-4,0]=np.nan;data['boundaries'].iloc[position-9,1]=True
    result=alpha101_snapshots(**data,registry=Registry(),identifiers=list(ADDITIONAL_SUPPORTED))
    assert not result['support']['alpha101_013'].at[day,'A']
    assert not result['support']['alpha101_040'].at[day,'B']
    assert not result['support']['alpha101_053'].at[day,'B']


def test_future_changes_and_truncation_preserve_all_selected_factors():
    data=inputs();registry=Registry();names=list(ADDITIONAL_SUPPORTED)
    expected=alpha101_snapshots(**data,registry=registry,identifiers=names);stop=data['decision_clocks'].index[1]
    changed=deepcopy(data)
    for value in changed['ohlc'].values():value.loc[value.index>stop]*=17
    changed['volume'].loc[changed['volume'].index>stop]*=29
    changed['decision_clocks']=changed['decision_clocks'].loc[:stop];changed['eligible']=changed['eligible'].loc[:stop]
    altered=alpha101_snapshots(**changed,registry=registry,identifiers=names)
    short={**changed,'ohlc':{k:v.loc[:stop]for k,v in data['ohlc'].items()},'volume':data['volume'].loc[:stop],'boundaries':data['boundaries'].loc[:stop]}
    truncated=alpha101_snapshots(**short,registry=registry,identifiers=names)
    for name in names:
        pd.testing.assert_frame_equal(expected['scores'][name].loc[:stop],altered['scores'][name],check_exact=True)
        pd.testing.assert_frame_equal(altered['scores'][name],truncated['scores'][name],check_exact=True)


@pytest.mark.parametrize('names',[[],['alpha101_013','alpha101_013'],['alpha101_999'],'alpha101_013'])
def test_unsupported_or_ambiguous_selection_rejected(names):
    with pytest.raises(ValueError):alpha101_snapshots(**inputs(),registry=Registry(),identifiers=names)
