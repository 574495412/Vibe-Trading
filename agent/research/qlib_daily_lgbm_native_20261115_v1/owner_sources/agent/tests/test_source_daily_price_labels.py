import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.source_daily_price_labels import source_daily_price_labels

def inputs():
    c=xcals.get_calendar('XNYS',start='2023-03-01',end='2023-04-30');idx=c.sessions_in_range('2023-03-30','2023-04-12')
    p=pd.DataFrame({'A':np.arange(len(idx),dtype=float)+100},index=idx);m=pd.DataFrame(False,index=idx,columns=p.columns)
    return p,m

def test_source_lags_weekend_holiday_and_missing_future():
    p,m=inputs();r=source_daily_price_labels(p,event_mask=m);day=pd.Timestamp('2023-04-05')
    assert r['label_start'].loc[day]==pd.Timestamp('2023-04-06')
    assert r['label_end'].loc[day]==pd.Timestamp('2023-04-10')
    assert r['labels'].loc[day,'A']==pytest.approx(p.loc['2023-04-10','A']/p.loc['2023-04-06','A']-1)
    assert r['labels'].iloc[-2:].isna().all().all()

@pytest.mark.parametrize('bad',['missing','zero','event'])
def test_unknowns_and_events_are_not_filled(bad):
    p,m=inputs();day=p.index[3]
    if bad=='missing':p.loc[day,'A']=np.nan
    if bad=='zero':p.loc[day,'A']=0
    if bad=='event':m.loc[day,'A']=True
    r=source_daily_price_labels(p,event_mask=m)['labels']
    assert r.iloc[1:3].isna().all().all()

def test_price_only_no_dividend_addback_and_matured_prefix():
    p,m=inputs();p.iloc[2,0]=98;p.iloc[1,0]=100
    full=source_daily_price_labels(p,event_mask=m)
    assert full['labels'].iloc[0,0]==pytest.approx(-.02)
    cut=p.index[4];part=source_daily_price_labels(p.loc[:cut],event_mask=m.loc[:cut])
    known=full['label_end'].le(cut)
    pd.testing.assert_frame_equal(full['labels'].loc[known],part['labels'].loc[known.loc[:cut]],check_exact=True)

def test_missing_session_rejected():
    p,m=inputs()
    with pytest.raises(ValueError,match='grid'):source_daily_price_labels(p.drop(p.index[3]),event_mask=m.drop(m.index[3]))
