"""Behavioral checks for the isolated historical merger/settlement model."""
import copy

import pytest

from .historical_merger_ledger import MergerLedger
from .historical_execution import settlement
from .historical_execution_audit import reconstruct


def held_account():
    policy = {'mode':'research_validation_paper','orders_enabled':False,'symbols':['EXAS','OTHER'],
              'initial_cash':'1000','max_target_gross':'0.8','fee_bps':'0','minimum_fee':'0',
              'created_at':'2026-03-19T21:05:00+00:00',
              'cash_merger_contract':{'symbol':'EXAS','gross_per_share':'105',
                  'recognized_at':'2026-03-23T14:00:16+00:00','completion_source_sha256':'a'*64}}
    ledger = MergerLedger(policy)
    common = {'source_sha256':'a'*64}
    ledger.apply({**common,'id':'target','kind':'target','known_at':'2026-03-19T21:06:00+00:00',
        'signal_at':'2026-03-19T20:00:00+00:00','execute_at':'2026-03-20T13:30:00+00:00',
        'expires_at':'2026-03-20T20:00:00+00:00','weights':{'EXAS':'0.8','OTHER':'0'},
        'marks':{'EXAS':'100','OTHER':'1'},'rules':{s:{'known_at':'2026-03-19T21:05:00+00:00',
            'valid_from':'2026-03-19T21:05:00+00:00','valid_until':'2026-03-21T00:00:00+00:00',
            'step':'1'} for s in policy['symbols']}})
    ledger.apply({**common,'id':'buy','kind':'fill','known_at':'2026-03-20T20:05:00+00:00',
        'execution_at':'2026-03-20T13:30:00+00:00','settles_at':'2026-03-23T20:00:00+00:00',
        'order_id':'target:EXAS','quantity':'8','price':'100','observed_capacity':'100'})
    event = {**common,'id':'merger','kind':'cash_merger_entitlement','symbol':'EXAS',
             'known_at':'2026-03-23T14:00:16+00:00','recognized_at':'2026-03-23T14:00:16+00:00',
             'eligible_quantity':'8','gross_per_share':'105'}
    return ledger,event


def test_gross_right_replaces_stock_without_creating_spendable_cash():
    ledger,event=held_account();ledger.apply(event)
    assert ledger.cash==200 and ledger.positions['EXAS']==0 and ledger.equity()==1040
    assert ledger.receivables['merger']['amount']==840
    assert ledger.receivables['merger']['due_at'] is None
    ledger.apply({'id':'late','kind':'mark','known_at':'2026-09-30T20:05:00+00:00',
                  'valuation_at':'2026-09-30T20:00:00+00:00','marks':{'OTHER':'1'},'source_sha256':'a'*64})
    assert ledger.cash==200 and ledger.equity()==1040
    assert 'EXAS' not in ledger.marks
    audit=reconstruct(ledger.policy,ledger.events,ledger.snapshot(),verify_sources=False)
    assert audit['arithmetic_audit']=='PASS'


def test_merger_idempotence_and_full_event_restore():
    ledger,event=held_account();ledger.apply(event);before=ledger.snapshot()
    ledger.apply(event)
    assert ledger.snapshot()==before
    assert MergerLedger.restore(ledger.policy,ledger.events,before).snapshot()==before
    with pytest.raises(ValueError,match='already recognized'):
        ledger.apply({**event,'id':'duplicate-economic-right'})
    assert ledger.snapshot()==before


@pytest.mark.parametrize('field,value',[
    ('eligible_quantity','9'),('gross_per_share','106'),('source_sha256','b'*64),
    ('recognized_at','2026-03-23T13:30:00+00:00'),('known_at','2026-03-23T13:00:00+00:00')])
def test_invalid_entitlement_is_transactional(field,value):
    ledger,event=held_account();before=copy.deepcopy(ledger.snapshot())
    with pytest.raises(ValueError):ledger.apply({**event,field:value})
    assert ledger.snapshot()==before


def test_merger_claim_cannot_fund_other_purchase_or_be_paid_as_dividend():
    ledger,event=held_account();ledger.apply(event)
    ledger.apply({'id':'new','kind':'target','source_sha256':'a'*64,'known_at':'2026-03-23T20:05:00+00:00',
        'signal_at':'2026-03-23T20:00:00+00:00','execute_at':'2026-03-24T13:30:00+00:00',
        'expires_at':'2026-03-24T20:00:00+00:00','weights':{'EXAS':'0','OTHER':'0.8'},
        'marks':{'OTHER':'1'},'rules':{s:{'known_at':'2026-03-23T20:05:00+00:00',
          'valid_from':'2026-03-23T20:05:00+00:00','valid_until':'2026-03-25T00:00:00+00:00','step':'1'}
          for s in ledger.positions}})
    before=ledger.snapshot()
    with pytest.raises(ValueError,match='Insufficient settled cash'):
        ledger.apply({'id':'overspend','kind':'fill','source_sha256':'a'*64,'known_at':'2026-03-24T20:05:00+00:00',
            'execution_at':'2026-03-24T13:30:00+00:00','settles_at':'2026-03-25T20:00:00+00:00',
            'order_id':'new:OTHER','quantity':'832','price':'1','observed_capacity':'1000'})
    assert ledger.snapshot()==before
    with pytest.raises(ValueError,match='dividend payment'):
        ledger.apply({'id':'wrong-pay','kind':'dividend_payment','source_sha256':'a'*64,
            'known_at':'2026-03-24T20:05:00+00:00','entitlement_id':'merger','amount':'840'})
    assert ledger.snapshot()==before


def test_delisted_security_cannot_be_rebought():
    ledger,event=held_account();ledger.apply(event)
    with pytest.raises(ValueError,match='Retired security'):
        ledger.apply({'id':'rebuy','kind':'target','source_sha256':'a'*64,
                      'known_at':'2026-03-23T20:05:00+00:00','weights':{'EXAS':'0.1','OTHER':'0'}})


@pytest.mark.parametrize('day,expected',[
    ('2023-01-03','2023-01-05'),('2024-05-23','2024-05-28'),
    ('2024-05-24','2024-05-29'),('2024-05-28','2024-05-29'),
    ('2026-11-10','2026-11-12')])
def test_historical_settlement_transition_and_bank_holiday(day,expected):
    assert settlement('US',day)[:10]==expected
