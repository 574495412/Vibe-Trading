import copy
from decimal import Decimal
import pytest
from research.cross_market_promotion_20261104.paper_ledger import Ledger
from research.cross_market_promotion_20261104.paper_store import Store
from research.cross_market_promotion_20261104.validation_accounts import build_plan,settlement,affordable_buys,fee
from research.cross_market_promotion_20261104.market_inputs import joint_step,valid_bar,schedule
from research.cross_market_promotion_20261104.test_paper_ledger import POLICY

ACCOUNT={**POLICY,'market':'US','slippage_bps':'10','fee_bps':'30'}


def bundle(day='2026-11-03',known='2026-11-04T15:00:00Z',hash='a'):
    bar={'open':'2','high':'3','low':'1','close':'2','volume':'1000000'}
    return {'market':'US','path':'synthetic-fixture-not-a-market-capture','source_sha256':hash*64,
            'known_at':known,'day':day,'close_at':day+'T21:00:00Z',
            'bars':{'A':{d:dict(bar) for d in ['2026-11-03','2026-11-04','2026-11-05']}},
            'actions':{},'weights':{'A':'0.8'},'eligible':{'A':True},'execute_at':'2026-11-05T14:30:00Z',
            'expires_at':'2026-11-05T21:00:00Z','monthend':False,'forecast_sealed':True,'rules':None}


def test_actual_recording_precedes_future_open_and_completed_bar_later_fills():
    ledger=Ledger(ACCOUNT)
    events,status=build_plan(ledger,bundle(),ACCOUNT,'2026-11-04T16:00:00Z')
    for e in events:ledger.apply(e)
    assert len(ledger.book.open_orders())==1 and not ledger.fills
    new=bundle('2026-11-05','2026-11-05T21:05:00Z','b');new['bars']['A']['2026-11-05']['close']='2.1'
    plan,status=build_plan(ledger,new,ACCOUNT,'2026-11-05T21:06:00Z')
    for e in plan:ledger.apply(e)
    assert len(ledger.fills)==1 and ledger.positions['A']==Decimal('400')
    assert ledger.cash==Decimal('196.7976')
    assert ledger.fills[0]['execution_at']=='2026-11-05T14:30:00+00:00'
    assert ledger.equity()==Decimal('1036.7976')
    assert build_plan(ledger,new,ACCOUNT,'2026-11-05T21:07:00Z')[0]==[]


def test_missing_held_bar_blocks_whole_batch_without_partial_state():
    ledger=Ledger(ACCOUNT)
    for e in build_plan(ledger,bundle(),ACCOUNT,'2026-11-04T16:00:00Z')[0]:ledger.apply(e)
    before=ledger.snapshot();new=bundle('2026-11-05','2026-11-05T21:05:00Z','b')
    del new['bars']['A']['2026-11-05']
    with pytest.raises(ValueError,match='Missing/invalid'):build_plan(ledger,new,ACCOUNT,'2026-11-05T21:06:00Z')
    assert ledger.snapshot()==before


def test_atomic_multi_event_publication_and_restore(tmp_path):
    with Store(tmp_path,ACCOUNT) as store:
        events,_=build_plan(store.ledger,bundle(),ACCOUNT,'2026-11-04T16:00:00Z')
        expected=store.apply_many(events)
        assert len(events)==2 and len(list((tmp_path/'events').glob('*.json')))==1
    with Store(tmp_path) as store:assert store.ledger.snapshot()==expected


def test_overdue_decision_is_not_retroactively_entered():
    with pytest.raises(ValueError,match='Missed prospective'):
        build_plan(Ledger(ACCOUNT),bundle(),ACCOUNT,'2026-11-06T00:00:00Z')


def test_calendar_settlement_and_nonmultiplicative_lot_steps():
    assert settlement('US','2026-11-10').startswith('2026-11-12')
    assert settlement('HK','2026-11-06').startswith('2026-11-10')
    assert joint_step(['0.002','0.003','0'])==Decimal('.006')
    assert not valid_bar({'open':2,'high':1,'low':0.5,'close':2,'volume':100})


def test_non_monthend_hk_observation_does_not_create_order():
    account={**ACCOUNT,'market':'HK'};b=bundle();b.update(market='HK',forecast_sealed=True,monthend=False)
    plan,_=build_plan(Ledger(account),b,account,'2026-11-04T16:00:00Z')
    assert all(e['kind']!='target' for e in plan)


def test_empty_crypto_calendar_cannot_create_a_future_daily_mark():
    assert schedule('CRYPTO','2026-11-04','2026-11-04').empty
    account={**ACCOUNT,'market':'CRYPTO'};b=bundle();b.update(market='CRYPTO',forecast_sealed=False)
    plan,_=build_plan(Ledger(account),b,account,'2026-11-04T16:00:00Z')
    assert [e['kind'] for e in plan]==['source_checkpoint']


def test_cash_allocation_does_not_double_reserve_minimum_and_proportional_fee():
    policy={**ACCOUNT,'fee_bps':'50','minimum_fee':'15'}
    candidate=(None,Decimal('7900'),Decimal('10.01'),Decimal('10000'),Decimal('100'),{'min_qty':'100'})
    result=affordable_buys([candidate],Decimal('19120'),policy)
    quantity=result[0][1]
    assert quantity==Decimal('1900')
    assert quantity*candidate[2]+fee(quantity,candidate[2],policy)==Decimal('19114.095')
    assert Decimal('2000')*candidate[2]+fee(Decimal('2000'),candidate[2],policy)>Decimal('19120')


def test_minimum_fee_joint_scaling_and_nonexecuted_small_orders():
    policy={**ACCOUNT,'fee_bps':'50','minimum_fee':'15'}
    candidate=(None,Decimal('100'),Decimal('1'),Decimal('1000'),Decimal('10'),{'min_qty':'10'})
    result=affordable_buys([candidate,candidate],Decimal('100'),policy)
    assert [q for _,q in result]==[Decimal('30'),Decimal('30')]
    assert sum(q*c[2]+fee(q,c[2],policy) for c,q in result)==Decimal('90')
    assert affordable_buys([candidate],Decimal('25'),policy)[0][1]==Decimal('10')
    assert affordable_buys([candidate],Decimal('24.99'),policy)[0][1]==0
