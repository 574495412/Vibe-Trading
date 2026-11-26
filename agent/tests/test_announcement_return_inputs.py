import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.announcement_return_inputs import announcement_return_inputs
from src.factors.registry import Registry


def event(day='2023-03-10T13:00:00Z',accession='0000000001-23-000001',**changes):
    result=dict(form='8-K',items='2.02,9.01',accessionNumber=accession,
        acceptanceDateTime=day,reportDate='2023-03-09')
    result.update(changes)
    return result


def inputs():
    dates=xcals.get_calendar('XNYS').sessions_in_range('2023-01-03','2023-11-30')
    close=pd.DataFrame(100.,index=dates,columns=['A.US'])
    close.loc[pd.to_datetime(['2023-03-07','2023-03-08','2023-03-09','2023-03-10','2023-03-13']),'A.US']=[100,110,99,99,108.9]
    market=pd.Series(.01,index=dates)
    records={'A.US':dict(issuer_cik='0000000001',rows=[event()])}
    return close,market,records


def run(close,market,records,days=('2023-03-31',),units=()):
    return announcement_return_inputs(close,market,records,pd.to_datetime(list(days)),list(units))


def test_exact_four_arithmetic_returns_including_announcement_reaction():
    close,market,records=inputs();result=run(close,market,records);proof=result['ledger'][0]
    assert proof['source_return_dates']==['2023-03-08','2023-03-09','2023-03-10','2023-03-13']
    assert proof['source_price_dates'][0]=='2023-03-07' and len(proof['source_price_dates'])==5
    assert proof['known_at']=='2023-03-10T14:00:00+00:00'
    assert proof['legacy_report_date']=='2023-03-09'
    assert proof['stock_return_sum']==pytest.approx(.10)
    assert proof['market_return_sum']==pytest.approx(.04)
    panel=dict(close=pd.DataFrame(100.,index=pd.to_datetime(['2023-03-31']),columns=['A.US']),**result['panel'])
    raw=Registry().compute('core_announcement_return_sum',panel)
    assert raw.iloc[0,0]==pytest.approx(.06)
    assert raw.iloc[0,0]!=pytest.approx(.089-(1.01**4-1))


def test_six_calendar_month_carry_expires_without_future_tail_eligibility():
    result=run(*inputs(),days=('2023-09-29','2023-10-31'))
    assert result['ledger'][0]['calendar_month_lag']==6
    assert result['ledger'][0]['status']=='known'
    assert result['ledger'][1]['status']=='unknown'
    assert pd.isna(result['panel']['announcement_stock_return_sum'].iloc[1,0])


def test_weekend_acceptance_maps_to_next_actual_exchange_session():
    close,market,records=inputs();records['A.US']['rows']=[event('2023-03-11T13:00:00Z')]
    proof=run(close,market,records)['ledger'][0]
    assert proof['anchor']=='2023-03-13'
    assert proof['source_return_dates'][-1]=='2023-03-14'


def test_latest_completed_missing_price_invalidates_older_event():
    close,market,records=inputs();records['A.US']['rows'].append(event('2023-03-20T13:00:00Z','0000000001-23-000002'))
    close.loc['2023-03-20','A.US']=np.nan
    result=run(close,market,records)
    assert result['ledger'][0]['accession']=='0000000001-23-000002'
    assert result['ledger'][0]['reason']=='missing_or_invalid_event_price'
    assert pd.isna(result['panel']['announcement_stock_return_sum'].iloc[0,0])


def test_uncompleted_event_does_not_replace_previous_completed_month_signal():
    close,market,records=inputs();records['A.US']['rows'].append(event('2023-03-31T13:00:00Z','0000000001-23-000002'))
    assert run(close,market,records)['ledger'][0]['accession']=='0000000001-23-000001'


@pytest.mark.parametrize('field,value', [('form','10-Q'),('items','8.01'),('items','12.02')])
def test_non_earnings_category_not_an_event(field,value):
    close,market,records=inputs();records['A.US']['rows']=[event(**{field:value})]
    assert run(close,market,records)['ledger'][0]['status']=='unknown'


@pytest.mark.parametrize('changes', [dict(acceptanceDateTime='2023-03-10'),dict(acceptanceDateTime=None),dict(accessionNumber='bad')])
def test_ambiguous_identity_or_clock_rejected(changes):
    close,market,records=inputs();records['A.US']['rows']=[event(**changes)]
    with pytest.raises(ValueError):run(close,market,records)


def test_conflicting_same_accession_clocks_rejected():
    close,market,records=inputs();records['A.US']['rows'].append(event('2023-03-10T14:00:00Z'))
    with pytest.raises(ValueError,match='Conflicting'):run(close,market,records)


@pytest.mark.parametrize('day,reason', [('2023-03-07','crossed_known_unit_event'),('2023-03-13','crossed_known_unit_event'),('2023-03-14',None)])
def test_unit_boundary_covers_all_five_price_points(day,reason):
    result=run(*inputs(),units=[dict(symbol='A.US',date=day)])
    assert result['ledger'][0]['reason']==reason


@pytest.mark.parametrize('value',[np.nan,np.inf,-1.])
def test_invalid_market_return_unknown_without_zero_or_older_rescue(value):
    close,market,records=inputs();market.loc['2023-03-10']=value
    assert run(close,market,records)['ledger'][0]['reason']=='missing_or_invalid_market_return'


@pytest.mark.parametrize('days',[('2023-03-30',),('2023-03-31','2023-03-31'),('2023-04-28','2023-03-31')])
def test_exact_ordered_month_end_decisions(days):
    with pytest.raises(ValueError):run(*inputs(),days=days)


def test_missing_price_session_is_not_compressed():
    close,market,records=inputs();close=close.drop(index='2023-03-08');market=market.reindex(close.index)
    with pytest.raises(ValueError,match='Complete XNYS'):run(close,market,records)


def test_future_mutation_and_real_truncation_preserve_past_raw_scores():
    close,market,records=inputs();records['A.US']['rows'].append(event('2023-04-10T13:00:00Z','0000000001-23-000002'))
    both=run(close,market,records,days=('2023-03-31','2023-04-28'))
    changed=close.copy();changed.loc[changed.index>'2023-03-31']*=13
    altered_market=market.copy();altered_market.loc[altered_market.index>'2023-03-31']=.3
    future=run(changed,altered_market,records)
    prefix_records={'A.US':dict(issuer_cik='0000000001',rows=[event()])}
    truncated=run(close.loc[:'2023-03-31'],market.loc[:'2023-03-31'],prefix_records)
    for key,frame in both['panel'].items():
        pd.testing.assert_frame_equal(frame.iloc[:1],future['panel'][key],check_exact=True)
        pd.testing.assert_frame_equal(frame.iloc[:1],truncated['panel'][key],check_exact=True)
