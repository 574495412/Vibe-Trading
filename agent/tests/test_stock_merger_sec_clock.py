"""Explicit SEC acceptance admission;legacy publication buffer stays strict."""
import pytest
from .test_stock_merger_cil import event,make,holding,quotes,DAY

ACC='0000950103-25-001234'
BASE='https://www.sec.gov/Archives/edgar/data/34088/'+ACC.replace('-','')+'/'
def sec_event(**changes):
 result=event(completion_availability_basis='sec_acceptance_exact',completion_sec_accession=ACC,
              completion_sec_accepted_at='2025-08-28T13:00:00Z',completion_published_at='2025-08-28T13:00:00Z',
              completion_available_at='2025-08-28T13:00:00Z',completion_source=BASE+'completed.htm',
              availability_source=BASE+ACC+'-index.html',completion_clock_sha256='a'*64,
              availability_model='Exact SEC acceptance;no additional modeled delay or historical feed certification')
 result.update(changes);return result

@pytest.mark.parametrize('scenario,mark',[('gross',4.),('zero',0.)])
def test_explicit_sec_clock_delivers_whole_stock_and_preserves_unpaid_fraction(scenario,mark):
 engine=make(sec_event(),scenario);engine.capital=0.;engine.positions={'A.US':holding('A.US',13),'B.US':holding('B.US',7,38.)}
 data=quotes();engine.before_rebalance_bar(DAY,data,[])
 assert engine.positions['B.US'].size==16 and engine.available_cash(DAY)==0 and engine.capital==mark
 row,=engine._stock_merger_cil_entitlements
 assert row['completion_availability_basis']=='sec_acceptance_exact' and row['completion_sec_accession']==ACC
 assert row['whole_child_quantity']==9 and row['actual_cash_amount'] is row['payment_date'] is None
 assert not row['historical_source_vintage_certified'] and not row['broker_delivery_certified']
 import pandas as pd
 engine.before_rebalance_bar(pd.Timestamp('2025-08-29'),data,[])
 assert engine.positions['B.US'].size==7 and engine.fill_records[0].signed_quantity==-9
 assert engine.available_cash(pd.Timestamp('2030-01-01'))==360

@pytest.mark.parametrize('change',[
 dict(completion_availability_basis='other'),dict(completion_availability_basis=True),
 dict(completion_sec_accession='0000950103-25-001235'),dict(completion_sec_accession=None),
 dict(completion_source='https://example.com/completed.htm'),
 dict(availability_source='https://example.com/index.html'),
 dict(completion_clock_sha256='missing'),dict(completion_clock_sha256=None),
 dict(completion_sec_accepted_at='2025-08-28T13:00:01Z'),
 dict(completion_published_at='2025-08-28T12:00:00Z'),
 dict(completion_sec_accepted_at='2025-08-28T13:30:01Z',completion_published_at='2025-08-28T13:30:01Z',completion_available_at='2025-08-28T13:30:01Z'),
])
def test_conflicting_sec_identity_clock_or_late_completion_rejects(change):
 with pytest.raises(ValueError):make(sec_event(**change))

def test_exact_sec_clock_is_opt_in_and_does_not_silently_remove_default_buffer():
 action=sec_event();del action['completion_availability_basis']
 with pytest.raises(ValueError,match='one-hour'):make(action)
