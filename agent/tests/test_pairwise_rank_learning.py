import inspect
import numpy as np
import pandas as pd
import pytest
from src.quantlib.pairwise_rank_learning import decile_grades,validate_queries,rank_training_queries,frozen_rank_scores

def panels():
    dates=pd.date_range('2020-01-31',periods=40,freq='ME')
    columns=[f'S{i}'for i in range(120)]
    baseline=pd.DataFrame(1.,index=dates,columns=columns)
    stock=baseline.copy();macro=baseline*20
    labels=pd.DataFrame(np.tile(np.arange(120)/1000,(40,1)),index=dates,columns=columns)
    ends=pd.Series(dates+pd.offsets.MonthEnd(1),index=dates)
    return dates,baseline,dict(stock=stock,macro=macro),labels,ends

def test_equal_outcomes_have_equal_grades():
    assert np.array_equal(decile_grades(np.arange(10)),np.arange(1,11))
    assert len(set(decile_grades(np.ones(20))))==1
    with pytest.raises(ValueError):decile_grades([1]*9)

@pytest.mark.parametrize('grades,groups',[(np.arange(20)%10,[10,10]),(np.ones(20),[19]),(np.ones(20),[10.,10.]),(np.ones(20),[1,19])])
def test_query_contract_rejects(grades,groups):
    with pytest.raises(ValueError):validate_queries(np.ones((20,2)),grades,groups)

def test_queries_are_contiguous_and_mature_and_common_macro_cannot_rescue_stock():
    d,b,f,y,e=panels();f['stock'].iloc[:,0]=np.nan
    got=rank_training_queries(f,b,y,e,d[-1],stock_feature_count=1)
    for role in ['train','valid']:
        q=got[role];assert set(q['groups'])=={119}
        assert all(r['symbol']!='S0'for r in q['rows'])
        offset=0
        for month,n in zip(q['months'],q['groups']):
            block=q['rows'][offset:offset+int(n)];offset+=int(n)
            assert {r['month']for r in block}=={month}
            assert max(pd.Timestamp(r['mature_at'])for r in block)<=d[-1]
    assert max(e.loc[pd.DatetimeIndex(got['train']['months'])])<=pd.Timestamp(got['valid']['months'][0])
    assert set(got['train']['months']).isdisjoint(got['valid']['months'])

def test_future_labels_and_feature_rows_do_not_change_initial_fit_arrays():
    d,b,f,y,e=panels();asof=d[30]
    first=rank_training_queries(f,b,y,e,asof,stock_feature_count=1)
    y.loc[e>asof]*=-999
    for frame in f.values():frame.loc[frame.index>=asof]*=99
    second=rank_training_queries(f,b,y,e,asof,stock_feature_count=1)
    assert first['record']==second['record']
    for role in ['train','valid']:
        for key in ['x','y','groups']:np.testing.assert_array_equal(first[role][key],second[role][key])

def test_live_inference_has_no_labels_and_no_macro_rescue():
    d,b,f,_,_=panels();f['stock'].iloc[:,0]=np.nan
    class Model:
        names=['stock','macro']
        def predict(self,x):return np.arange(len(x),dtype=float)
    got=frozen_rank_scores(Model(),f,b,d[-2:],stock_feature_count=1)
    assert got['scores'].S0.isna().all()
    assert got['scores'].iloc[:,1:].notna().all().all()
    assert 'labels'not in inspect.signature(frozen_rank_scores).parameters
