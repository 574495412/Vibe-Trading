import copy
import json
import pytest
from research.cross_market_promotion_20261104.paper_ledger import Ledger

POLICY={'mode':'research_validation_paper','orders_enabled':False,'symbols':['A'],
        'currency':'HKD','initial_cash':'1000','max_target_gross':'0.8','fee_bps':'50',
        'minimum_fee':'1','created_at':'2026-11-04T10:00:00Z'}


def event(id,kind,day='04',**fields):
    return {'id':id,'kind':kind,'known_at':f'2026-11-{day}T12:00:00Z',
            'source_sha256':'a'*64,**fields}


def target(id='signal',day='04',execute_day='05',weight='0.8'):
    return event(id,'target',day,signal_at=f'2026-11-{day}T11:00:00Z',
                 execute_at=f'2026-11-{execute_day}T09:30:00Z',expires_at=f'2026-11-{execute_day}T16:00:00Z',
                 marks={'A':'2'},weights={'A':weight},rules={'A':{
                 'known_at':'2026-11-04T10:00:00Z','valid_from':'2026-11-04T10:00:00Z',
                 'valid_until':'2026-12-01T00:00:00Z','step':'100','min_notional':'1'}})


def fill(id='buy',order='signal:A',day='05',quantity='400',settles_day='05'):
    return event(id,'fill',day,order_id=order,execution_at=f'2026-11-{day}T10:00:00Z',
                 settles_at=f'2026-11-{settles_day}T10:00:00Z',quantity=quantity,price='2',observed_capacity='400')


def funded():
    ledger=Ledger(POLICY);ledger.apply(target());ledger.apply(fill());return ledger


def test_native_lots_costs_idempotence_and_frozen_restore():
    ledger=funded();s=ledger.snapshot()
    assert s['cash']=='196' and s['positions']=={'A':'400'} and s['equity']=='996'
    assert s['orders']['signal:A']['status']=='filled'
    assert ledger.apply(fill())==s
    restored=Ledger.restore(POLICY,json.loads(json.dumps(ledger.events)),json.loads(json.dumps(s)))
    assert restored.snapshot()==s
    bad=copy.deepcopy(s);bad['cash']='197'
    with pytest.raises(ValueError,match='Checkpoint'):Ledger.restore(POLICY,ledger.events,bad)


def test_partial_fill_late_fill_and_overfill_are_transactional():
    ledger=Ledger(POLICY);ledger.apply(target());ledger.apply(fill(quantity='100'))
    before=ledger.snapshot();assert before['orders']['signal:A']['status']=='held'
    for bad in [fill(id='too_many',quantity='400'),fill(id='wrong_lot',quantity='150'),fill(id='late',day='06')]:
        with pytest.raises(ValueError):ledger.apply(bad)
        assert ledger.snapshot()==before


def test_sale_settlement_cannot_finance_immediate_repurchase():
    ledger=funded();ledger.apply(target('sell_signal','05','06','0'))
    ledger.apply(fill('sell','sell_signal:A','06',settles_day='08'))
    assert ledger.snapshot()['cash']=='192'
    assert ledger.snapshot()['receivables']['sell']['amount']=='800'
    ledger.apply(target('rebuy','06','07'))
    before=ledger.snapshot()
    with pytest.raises(ValueError,match='settled cash'):
        ledger.apply(fill('buy_again','rebuy:A','07',quantity='300'))
    assert ledger.snapshot()==before
    ledger.apply(event('end','close_session','07',known_at='2026-11-07T16:00:00Z'))
    ledger.apply(event('settlement_day','mark','08',marks={'A':'2'}))
    assert ledger.snapshot()['cash']=='992' and not ledger.snapshot()['receivables']


def test_missing_held_mark_is_unknown_and_blocks_targets():
    ledger=funded();s=ledger.apply(event('missing','mark','05',marks={'A':None}))
    assert s['equity'] is None
    bad=target('next','05','06');bad['marks']={'A':None}
    with pytest.raises(ValueError,match='Missing held'):ledger.apply(bad)


def test_backdated_signal_and_duplicate_event_mutation_rejected():
    ledger=Ledger(POLICY);bad=target();bad['execute_at']='2026-11-04T11:30:00Z'
    with pytest.raises(ValueError,match='future execution'):ledger.apply(bad)
    ledger.apply(target());bad=target();bad['weights']={'A':'0'}
    with pytest.raises(ValueError,match='different content'):ledger.apply(bad)


def test_dividend_is_not_spendable_until_matching_payment():
    ledger=funded()
    e=event('exdiv','dividend_entitlement','06',symbol='A',entitlement_at='2026-11-06T00:00:00Z',
            eligible_quantity='400',net_per_share='0.1')
    ledger.apply(e);assert ledger.snapshot()['cash']=='196'
    assert ledger.snapshot()['receivables']['exdiv']['amount']=='40.0'
    with pytest.raises(ValueError,match='Duplicate'):
        ledger.apply({**e,'id':'same_distribution_new_capture'})
    ledger.apply(event('payment','dividend_payment','07',entitlement_id='exdiv',amount='40'))
    assert ledger.snapshot()['cash']=='236.0'


def test_late_quote_receipt_cannot_spend_later_settlement_at_earlier_fill():
    ledger=funded();ledger.apply(target('sell_signal','05','06','0'))
    ledger.apply(fill('sell','sell_signal:A','06',settles_day='08'))
    ledger.apply(target('rebuy','06','07'))
    late=fill('late_received_buy','rebuy:A','07',quantity='300')
    late['known_at']='2026-11-09T12:00:00Z'
    before=ledger.snapshot()
    with pytest.raises(ValueError,match='settled cash'):ledger.apply(late)
    assert ledger.snapshot()==before
