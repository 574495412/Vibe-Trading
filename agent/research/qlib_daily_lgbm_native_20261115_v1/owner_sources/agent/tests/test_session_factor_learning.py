import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.quantlib.session_factor_learning import matured_session_split,session_model_scores

def inputs():
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2023-08-01');idx=cal.sessions_in_range('2020-01-02','2023-06-30')
    rng=np.random.RandomState(9);x=rng.normal(size=(len(idx),3,2)).astype('float32');codes=pd.Index(list('ABC'))
    eligible=pd.DataFrame(True,index=idx,columns=codes);labels=pd.DataFrame(rng.normal(size=(len(idx),3)),index=idx,columns=codes)
    ends=pd.Series(cal.sessions[cal.sessions.get_indexer(idx)+2],index=idx)
    return idx,x,codes,eligible,labels,ends

def test_daily_partition_maturity_full_months_and_boundary_purge():
    idx,x,c,e,y,ends=inputs();s=matured_session_split(idx,ends,'2023-03-31')
    assert s.train[0]==pd.Timestamp('2021-03-01')and s.valid[0]==pd.Timestamp('2022-09-01')
    assert s.valid[-1]==pd.Timestamp('2023-02-28')and s.train[-1]<s.valid[0]
    assert ends.reindex(s.train).max()<=s.valid[0]and ends.reindex(s.valid).max()<=s.decision
    assert len(s.purged)>0 and not(s.train.to_period('M')==pd.Period('2023-03')).any()

def test_monthly_refits_daily_predictions_and_future_prefix():
    idx,x,c,e,y,ends=inputs();dates=idx[(idx>='2023-03-31')&(idx<='2023-04-28')];refits=pd.DatetimeIndex(['2023-03-31','2023-04-28']);calls=[]
    class Model:
        def __init__(self,value):self.value=value
        def predict(self,a):return a[:,0]+self.value
    def fit(a,b,v,z):calls.append((a.copy(),b.copy(),v.copy(),z.copy()));return Model(float(np.mean(b)))
    kwargs=dict(evaluation_dates=dates,refit_dates=refits)
    original=session_model_scores(x,idx,c,['F1','F2'],e,y,ends,fit,**kwargs)
    assert len(calls)==2 and len(original['daily_records'])==len(dates)
    assert original['daily_records'][-2]['model_decision']=='2023-03-31'
    cutoff=dates[8];xx=x.copy();xx[idx>cutoff]*=-17;yy=y.copy();yy.loc[ends>cutoff]*=-11
    short_dates=dates[dates<=cutoff];short_refits=refits[refits<=cutoff]
    later=session_model_scores(xx,idx,c,['F1','F2'],e,yy,ends,fit,evaluation_dates=short_dates,refit_dates=short_refits)
    pd.testing.assert_frame_equal(original['scores'].loc[:cutoff],later['scores'],check_exact=True)
    select=idx<=cutoff
    truncated=session_model_scores(x[select],idx[select],c,['F1','F2'],e.loc[:cutoff],yy.loc[:cutoff],ends.loc[:cutoff],fit,evaluation_dates=short_dates,refit_dates=short_refits)
    pd.testing.assert_frame_equal(original['scores'].loc[:cutoff],truncated['scores'],check_exact=True)

def test_unmatured_targets_and_bad_endpoint_axes_reject():
    idx,x,c,e,y,ends=inputs();bad=ends.copy();bad.iloc[20]=idx[20]
    with pytest.raises(ValueError,match='later'):matured_session_split(idx,bad,'2023-03-31')
    assert matured_session_split(idx,ends,'2020-03-31')is None

def test_failed_or_degenerate_fit_cannot_fall_back():
    idx,x,c,e,y,ends=inputs();dates=pd.DatetimeIndex(['2023-03-31'])
    class Constant:
        def predict(self,a):return np.zeros(len(a))
    with pytest.raises(ValueError,match='Degenerate'):
        session_model_scores(x,idx,c,['F1','F2'],e,y,ends,lambda*a:Constant(),evaluation_dates=dates,refit_dates=dates)
    def fail(*a):raise RuntimeError('fit failed')
    with pytest.raises(RuntimeError,match='fit failed'):
        session_model_scores(x,idx,c,['F1','F2'],e,y,ends,fail,evaluation_dates=dates,refit_dates=dates)
