import hashlib
import pandas as pd
import numpy as np
import pytest
import exchange_calendars as xcals
from backtest.loaders.cboe_term_structure import vix_term_structure_at_open

def source(name,dates,values):
    frame=pd.DataFrame({'DATE':dates.strftime('%m/%d/%Y'),'OPEN':values,'HIGH':np.asarray(values)+1,'LOW':np.asarray(values)-1,'CLOSE':values})
    body=frame.to_csv(index=False).encode()
    return dict(index_id=name,body=body,source_url=f'https://cdn.cboe.com/api/global/us_indices/daily_prices/{name}_History.csv',source_sha256=hashlib.sha256(body).hexdigest())

def inputs():
    cal=xcals.get_calendar('XNYS',start='2023-03-01',end='2023-03-31');dates=cal.sessions_in_range('2023-03-08','2023-03-17')
    return dates,source('VIX',dates,[20.]*len(dates)),source('VIX3M',dates,[22.,20.,18.,22.,22.,22.,22.,22.])

def test_exact_prior_source_strict_threshold_and_dst_availability():
    dates,a,b=inputs();execs=dates[1:];r=vix_term_structure_at_open(a,b,execs)['data']
    assert r.risk_on.iloc[:3].tolist()==[True,False,False]
    assert r.loc['2023-03-13','source_session']==pd.Timestamp('2023-03-10')
    assert r.loc['2023-03-13','available_at']==pd.Timestamp('2023-03-10 22:15:00Z')
    assert r.loc['2023-03-13','execution_at']==pd.Timestamp('2023-03-13 13:30:00Z')
    assert (r.available_at<=r.execution_at).all()

def test_missing_yesterday_does_not_fall_back_or_become_false():
    dates,a,b=inputs();b=source('VIX3M',dates.delete(2),[22.]*7)
    r=vix_term_structure_at_open(a,b,dates[1:])['data']
    assert not r.loc[dates[3],'known']and pd.isna(r.loc[dates[3],'risk_on'])and pd.isna(r.loc[dates[3],'ratio'])
    assert r.loc[dates[2],'known']

def test_bad_ohlc_remains_unknown():
    dates,a,b=inputs();body=b['body'].decode().splitlines();parts=body[3].split(',');parts[-1]='999';body[3]=','.join(parts)
    b['body']=('\n'.join(body)+'\n').encode();b['source_sha256']=hashlib.sha256(b['body']).hexdigest()
    r=vix_term_structure_at_open(a,b,dates[1:])['data'];assert not r.loc[dates[3],'known']

def test_future_and_current_day_data_unused_at_open():
    dates,a,b=inputs();execs=dates[1:];full=vix_term_structure_at_open(a,b,execs)['data'];cut=execs[3]
    changed=source('VIX3M',dates,[22. if d<cut else 222. for d in dates]);original=source('VIX3M',dates,[22.]*len(dates))
    base=vix_term_structure_at_open(a,original,execs)['data'];later=vix_term_structure_at_open(a,changed,execs[execs<=cut])['data']
    pd.testing.assert_frame_equal(base.loc[:cut],later,check_exact=True)

@pytest.mark.parametrize('field,value',[('index_id','VXV'),('source_url','https://example.com/VIX3M_History.csv'),('source_sha256','0'*64)])
def test_source_identity_and_hash_rejected(field,value):
    dates,a,b=inputs();b[field]=value
    with pytest.raises(ValueError):vix_term_structure_at_open(a,b,dates[1:])
