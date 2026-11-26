"""Original-release facts and causal macro clocks, not strategy validation."""
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.bls_releases import parse_bls_release,macro_release_snapshots


def fixture(name):return (Path(__file__).parent/'fixtures'/name).read_text()


def test_original_cpi_table_annual_values_not_monthly_or_reader_metadata():
    text=fixture('bls_cpi_01122022.htm.txt')
    rows=parse_bls_release(text,'cpi','https://www.bls.gov/news.release/archives/cpi_01122022.htm','a'*64)
    assert {r['series_id']:r['value'] for r in rows}=={'CPI_YOY':7.,'CORE_CPI_YOY':5.5}
    assert rows[0]['reference_period']=='2021-12'
    assert rows[0]['published_at']=='2022-01-12T08:30:00-05:00'
    assert rows[0]['available_at']=='2022-01-12T09:30:00-05:00'


def test_original_employment_narrative_and_url_clock():
    text=fixture('bls_empsit_01072022.htm.txt')
    row=parse_bls_release(text,'empsit','https://www.bls.gov/news.release/archives/empsit_01072022.htm','b'*64)[0]
    assert row['value']==3.9 and row['series_id']=='UNRATE' and row['reference_period']=='2021-12'
    with pytest.raises(ValueError,match='inconsistent'):
        parse_bls_release(text,'empsit','https://www.bls.gov/news.release/archives/empsit_02072022.htm','b'*64)


def test_percentage_point_change_is_not_unemployment_level():
    text=fixture('bls_empsit_06022023.htm.txt')
    row=parse_bls_release(text,'empsit','https://www.bls.gov/news.release/archives/empsit_06022023.htm','c'*64)[0]
    assert row['value']==3.7 and row['reference_period']=='2023-05'


def test_labor_narrative_requires_independent_national_table_level():
    text=fixture('bls_empsit_06022023.htm.txt')
    with pytest.raises(ValueError,match='crosscheck'):
        parse_bls_release(text.split('Table A-1.')[0],'empsit','https://www.bls.gov/news.release/archives/empsit_06022023.htm','c'*64)


def test_missing_embargo_or_table_is_not_filled_from_current_data():
    text=fixture('bls_cpi_01122022.htm.txt')
    with pytest.raises(ValueError,match='clock'):parse_bls_release(text.replace('8:30 a.m. (ET)','no clock'),'cpi','https://www.bls.gov/news.release/archives/cpi_01122022.htm','a'*64)
    with pytest.raises(ValueError,match='Table A'):parse_bls_release(text.split('Table A.')[0],'cpi','https://www.bls.gov/news.release/archives/cpi_01122022.htm','a'*64)


def test_cpi_table_cell_cannot_override_conflicting_original_narrative():
    text=fixture('bls_cpi_01122022.htm.txt').replace('rose 5.5 percent','rose 4.5 percent')
    with pytest.raises(ValueError,match='crosscheck'):parse_bls_release(text,'cpi','https://www.bls.gov/news.release/archives/cpi_01122022.htm','a'*64)


def test_annual_narrative_optional_also_preserves_numeric_meaning():
    original=fixture('bls_cpi_01122022.htm.txt');assert 'index rose 5.5 percent' in original
    text=original.replace('index rose 5.5 percent','index also rose 5.5 percent')
    rows=parse_bls_release(text,'cpi','https://www.bls.gov/news.release/archives/cpi_01122022.htm','a'*64)
    assert rows[1]['value']==5.5


def releases():
    rows=[]
    for i,p in enumerate(pd.period_range('2022-01','2023-06',freq='M')):
        stamp=pd.Timestamp(p.end_time.date())+pd.Timedelta(days=10,hours=8,minutes=30);stamp=stamp.tz_localize('America/New_York')
        rows.append(dict(series_id='U',reference_period=str(p),value=3+i*.1,published_at=stamp.isoformat(),available_at=(stamp+pd.Timedelta(hours=1)).isoformat(),version_id='v1',source_url='https://example.org/original',content_sha256='a'*64))
    return pd.DataFrame(rows)


def snap(frame,dates,**kwargs):return macro_release_snapshots(frame,pd.DatetimeIndex(dates),series_ids=['U'],**kwargs).set_index('decision')


def test_exact_calendar_lag_and_latest_published_period():
    result=snap(releases(),['2023-04-03']).iloc[0]
    assert result.status=='known' and result.reference_period=='2023-02'
    assert result.value==pytest.approx(4.3) and result.lag_value==pytest.approx(4.) and result.delta==pytest.approx(.3)


def test_missing_comparison_month_does_not_compress_history():
    frame=releases();frame=frame[~frame.reference_period.eq('2022-11')]
    result=snap(frame,['2023-04-03']).iloc[0]
    assert result.status=='unknown_missing_exact_lag' and np.isnan(result.delta)


def test_future_values_and_unavailable_release_do_not_change_prefix():
    frame=releases();dates=['2023-03-31','2023-04-03'];changed=frame.copy()
    changed.loc[pd.to_datetime(changed.available_at,utc=True)>pd.Timestamp('2023-04-03T20:00Z'),'value']*=10
    pd.testing.assert_frame_equal(snap(frame,dates),snap(changed,dates),check_exact=True)


def test_revision_applies_after_availability_and_older_period_stays_older():
    frame=releases();revision=frame[frame.reference_period.eq('2022-11')].copy();revision['available_at']='2023-04-04T10:00:00-04:00';revision['version_id']='v2';revision['value']=1.
    combined=pd.concat([frame,revision],ignore_index=True);result=snap(combined,['2023-04-03','2023-04-05'])
    assert result.delta.iloc[0]==pytest.approx(.3) and result.delta.iloc[1]==pytest.approx(3.3)
    assert result.reference_period.eq('2023-02').all()


def test_reissued_old_period_cannot_refresh_economic_age():
    frame=releases().iloc[:4].copy();frame.loc[frame.index[-1],'available_at']='2023-04-03T10:00:00-04:00'
    result=snap(frame,['2023-04-03']).iloc[0]
    assert result.status=='unknown_stale_reference'


def test_release_after_early_close_waits_for_next_session():
    frame=releases().iloc[:4].copy();frame['reference_period']=['2023-05','2023-06','2023-07','2023-08']
    frame['published_at']=['2023-06-10T08:30:00-04:00','2023-07-10T08:30:00-04:00','2023-08-10T08:30:00-04:00','2023-11-24T13:30:00-05:00']
    frame['available_at']=frame.published_at
    result=snap(frame,['2023-11-24','2023-11-27'])
    assert result.reference_period.tolist()==['2023-07','2023-08']


def test_naive_or_future_economic_period_rejected():
    frame=releases();frame.loc[0,'available_at']='2022-02-10T09:30:00'
    with pytest.raises(ValueError,match='timezone'):snap(frame,['2023-04-03'])
    frame=releases();frame.loc[0,'reference_period']='2024-12'
    with pytest.raises(ValueError,match='Economic period'):snap(frame,['2023-04-03'])
