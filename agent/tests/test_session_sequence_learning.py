import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.quantlib.session_sequence_learning import SessionSequences,source_rank_labels,sequence_model_scores


def inputs():
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-08-01')
    idx=cal.sessions_in_range('2020-01-02','2023-06-30');codes=pd.Index(['A','B','C'])
    rng=np.random.RandomState(6);x=rng.normal(size=(len(idx),3,2)).astype('float32')
    e=pd.DataFrame(True,index=idx,columns=codes);y=pd.DataFrame(rng.normal(size=(len(idx),3)),index=idx,columns=codes)
    ends=pd.Series(cal.sessions[cal.sessions.get_indexer(idx)+2],index=idx)
    return idx,codes,x,e,y,ends


def test_sequence_stays_with_stock_and_observed_past_without_copying_bank():
    x=np.arange(40*3*2,dtype=float).reshape(40,3,2);x[12,1,1]=np.nan
    rows=np.array([[20,1],[35,2]])
    s=SessionSequences(x,rows,20)
    assert s.bank is x
    np.testing.assert_array_equal(s.batch([0,1]),np.stack([x[1:21,1],x[16:36,2]]))
    changed=x.copy();changed[21:,1]*=-99
    np.testing.assert_array_equal(s.batch([0]),SessionSequences(changed,rows,20).batch([0]))
    assert np.isnan(s.batch([0])[0,11,1])
    with pytest.raises(ValueError,match='full-length'):SessionSequences(x,np.array([[18,1]]),20)
    with pytest.raises(ValueError,match='matured'):SessionSequences(x,rows,20,np.array([1.,np.nan]))


def test_rank_labels_ties_and_unknown_are_not_zero_targets():
    y=pd.DataFrame([[2.,2.,5.,np.nan],[1.,2.,3.,4.]])
    eligible=pd.DataFrame(True,index=y.index,columns=y.columns);eligible.iloc[1,3]=False
    result=source_rank_labels(y,eligible)
    np.testing.assert_allclose(result.iloc[0,:3],[0,0,1.73])
    np.testing.assert_allclose(result.iloc[1,:3],[(1/3-.5)*3.46,(2/3-.5)*3.46,1.73])
    assert result.iloc[:,3].isna().all()


def test_native_sequence_clock_training_processor_and_daily_future_invariance():
    idx,c,x,e,y,ends=inputs();dates=idx[(idx>='2023-03-31')&(idx<='2023-04-28')]
    refits=pd.DatetimeIndex(['2023-03-31','2023-04-28']);seen=[]
    class Model:
        def __init__(self,value):self.value=value
        def predict(self,s):return s.batch(np.arange(len(s)))[:,-1,0]+self.value
    def fit(t,v,n):
        assert t.coordinates[:,0].max()<v.coordinates[:,0].min()
        assert ends.iloc[t.coordinates[:,0]].max()<=idx[v.coordinates[:,0].min()]
        seen.append((t.coordinates.copy(),t.targets.copy(),v.targets.copy(),n.copy()))
        return Model(float(t.targets.mean()+n.mean()))
    kwargs=dict(evaluation_dates=dates,refit_dates=refits,minimum_rows=10)
    original=sequence_model_scores(x,idx,c,['F1','F2'],e,y,ends,fit,**kwargs)
    assert len(seen)==2 and len(original['daily_records'])==len(dates)
    assert original['daily_records'][-2]['model_decision']=='2023-03-31'
    cutoff=dates[7];xx=x.copy();xx[idx>cutoff]*=47;yy=y.copy();yy.loc[ends>cutoff]*=-33
    short=dict(evaluation_dates=dates[dates<=cutoff],refit_dates=refits[refits<=cutoff],minimum_rows=10)
    altered=sequence_model_scores(xx,idx,c,['F1','F2'],e,yy,ends,fit,**short)
    select=idx<=cutoff
    truncated=sequence_model_scores(x[select],idx[select],c,['F1','F2'],e.loc[:cutoff],yy.loc[:cutoff],ends.loc[:cutoff],fit,**short)
    pd.testing.assert_frame_equal(original['scores'].loc[:cutoff],altered['scores'],check_exact=True)
    pd.testing.assert_frame_equal(altered['scores'],truncated['scores'],check_exact=True)
    for a,b in zip(seen[0],seen[2]):np.testing.assert_array_equal(a,b)


def test_no_fallback_and_no_sequence_across_missing_history():
    idx,c,x,e,y,ends=inputs();dates=pd.DatetimeIndex(['2023-03-31'])
    class Constant:
        def predict(self,s):return np.zeros(len(s))
    with pytest.raises(ValueError,match='Degenerate'):
        sequence_model_scores(x,idx,c,['F1','F2'],e,y,ends,lambda*a:Constant(),evaluation_dates=dates,refit_dates=dates,minimum_rows=10)
    def fail(*a):raise RuntimeError('fit failed')
    with pytest.raises(RuntimeError,match='fit failed'):
        sequence_model_scores(x,idx,c,['F1','F2'],e,y,ends,fail,evaluation_dates=dates,refit_dates=dates,minimum_rows=10)
