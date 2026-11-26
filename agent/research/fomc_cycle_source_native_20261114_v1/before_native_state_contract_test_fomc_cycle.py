import copy
import numpy as np
import pandas as pd
import pytest
from src.quantlib.fomc_cycle import fomc_cycle_at,cycle_stock_targets

def table():
    return pd.DataFrame([dict(meeting_id='Jan',version_id='a',meeting_date='2024-01-31',published_at='2023-06-23T15:30:00Z',available_at='2023-06-23T16:30:00Z',source_url='https://example.org/schedule',content_sha256='a'*64),dict(meeting_id='March',version_id='b',meeting_date='2024-03-20',published_at='2023-06-23T15:30:00Z',available_at='2023-06-23T16:30:00Z',source_url='https://example.org/schedule',content_sha256='a'*64)])

@pytest.mark.parametrize('offset,week,even',[(-6,-1,False),(-2,-1,False),(-1,0,True),(0,0,True),(3,0,True),(4,1,False),(8,1,False),(9,2,True),(13,2,True),(14,3,False),(19,4,True),(23,4,True),(24,5,False),(29,6,True),(33,6,True)])
def test_source_boundaries(offset,week,even):
    x=table().iloc[:1];date=np.busday_offset(np.datetime64('2024-01-31'),offset)
    actual=fomc_cycle_at(x,as_of=str(date)+'T21:00:00Z')
    assert actual['known']and actual['cycle_day']==offset and actual['cycle_week']==week and actual['even']==even

def test_holiday_is_counted_not_compressed_to_exchange_sessions():
    x=table().iloc[:1].copy();x['meeting_date']='2024-06-12'
    # June19Juneteenth is a weekday; June20 is day6, not day5.
    assert fomc_cycle_at(x,as_of='2024-06-20T20:00:00Z')['cycle_day']==6

def test_next_known_meeting_resets_at_minus_six():
    x=table();before=fomc_cycle_at(x,as_of='2024-03-11T20:00:00Z');exact=fomc_cycle_at(x,as_of='2024-03-12T20:00:00Z')
    assert before['meeting_id']=='Jan'and before['cycle_day']==28
    assert exact['meeting_id']=='March'and exact['cycle_day']==-6

def test_unknown_before_availability_and_exact_boundary():
    x=table().iloc[:1].copy();x['published_at']='2024-01-23T15:30:00Z';x['available_at']='2024-01-23T16:30:00Z'
    assert not fomc_cycle_at(x,as_of='2024-01-23T16:29:59.999999999Z')['known']
    assert fomc_cycle_at(x,as_of='2024-01-23T16:30:00Z')['cycle_day']==-6

def test_tail_unknown_no_phase_extrapolation():
    x=table().iloc[:1];a=fomc_cycle_at(x,as_of='2024-03-19T20:00:00Z');assert not a['known']and a['even']is None

def test_real_future_revision_perturbation_and_truncation():
    x=table();revision=x.iloc[1].copy();revision['version_id']='c';revision['published_at']='2024-03-13T14:00:00Z';revision['available_at']='2024-03-13T15:00:00Z';revision['meeting_date']='2024-03-27'
    full=pd.concat([x,pd.DataFrame([revision])],ignore_index=True);cut='2024-03-12T20:00:00Z'
    assert fomc_cycle_at(full,as_of=cut)==fomc_cycle_at(x,as_of=cut)
    full.loc[2,'meeting_date']='2024-04-03';assert fomc_cycle_at(full,as_of=cut)==fomc_cycle_at(x,as_of=cut)

@pytest.mark.parametrize('field,value',[('available_at','2023-01-01T00:00:00Z'),('published_at','2023-01-01'),('meeting_date','2024-02-03'),('content_sha256','fake')])
def test_bad_contracts(field,value):
    x=table();x.loc[0,field]=value
    with pytest.raises(ValueError):fomc_cycle_at(x,as_of='2024-01-31T21:00:00Z')

def test_conflict_rejected():
    x=table();row=x.iloc[0].copy();row['meeting_date']='2024-02-01';x=pd.concat([x,pd.DataFrame([row])])
    with pytest.raises(ValueError,match='Conflicting'):fomc_cycle_at(x,as_of='2024-01-31T21:00:00Z')

def state():
    return dict(positions={'A':dict(size=2,direction=1),'B':dict(size=1,direction=1)},open_prices={'A':100.,'B':50.})

def test_actual_open_funded_proportions_and_no_mutation():
    x=state();old=copy.deepcopy(x);r=cycle_stock_targets({'C':1.},x,monthly=False,gross=.5,top_k=2)
    assert r=={'A':.4,'B':.1}and x==old

def test_monthly_keeps_dropout_and_uses_fresh_ranking():
    x=state();scores={'C':1.,'D':.9,'A':.8,'B':.7}
    assert cycle_stock_targets(scores,x,monthly=True,gross=1.,top_k=2)=={'A':.5,'C':.5}

def test_flat_reentry_latest_known_monthly_ranking():
    x=state();x['positions']={}
    assert cycle_stock_targets({'C':1.,'D':.9,'A':.8},x,monthly=False,gross=.5,top_k=2)=={'C':.25,'D':.25}
    assert cycle_stock_targets({},state(),monthly=False,gross=0.)=={}

def test_unknown_actual_quote_rejected():
    x=state();x['open_prices']['A']=float('nan')
    with pytest.raises(ValueError,match='Known native'):cycle_stock_targets({},x,monthly=False,gross=.5)
