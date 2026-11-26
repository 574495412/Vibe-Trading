"""Native whole-share stock merger and unavailable agent-sale rights."""
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position

DAY = pd.Timestamp('2025-08-28')


def event(**overrides):
    result = dict(symbol='A.US', child='B.US', kind='merger', date='2025-08-28',
                  legal_date='2025-08-28', last_trade_date='2025-08-27',
                  amount=0., ratio=.7, stock_ratio_numerator=7, stock_ratio_denominator=10,
                  us_stock_merger_cil_contract=True, cash_fraction_source='agent-terms-fixture',
                  cash_fraction_policy='agent_sale_unknown_unpaid', actual_cash_amount=None,
                  fractional_proceeds_known=False, completion_published_at='2025-08-28T12:30:00Z',
                  completion_available_at='2025-08-28T13:30:00Z', source='completion-fixture',
                  completion_source='completion-fixture', stock_entitlement_source='terms-fixture',
                  cash_entitlement_id='CIL-fixture', cash_currency='USD', pay_date=None,
                  payment_status='unconfirmed', availability_source='wire-fixture',
                  availability_model='published time plus one hour', completion_confirmed=True,
                  broker_delivery_certified=False, stock_delivery_model='effective_session_then_native_liquidation')
    result.update(overrides)
    return result


def make(action, scenario='zero', **overrides):
    config = dict(us_cash_account=True, us_whole_shares=True, interval='1D',
                  us_settlement_dates=[d.date().isoformat() for d in pd.bdate_range('2025-08-01','2025-10-01')],
                  us_unknown_cash_claim_value=scenario, us_corporate_actions=[action],
                  us_commission=0., us_minimum_fee=0., slippage_us=0.)
    return GlobalEquityEngine({**config, **overrides}, market='us')


def quotes():
    return {'B.US': pd.DataFrame(dict(open=40., high=40., low=40., close=40., volume=1_000_000.),
                                 index=pd.bdate_range(DAY,'2025-09-05'))}


def holding(symbol, count, price=50.):
    return Position(symbol, 1, price, pd.Timestamp('2025-08-01'), count)


@pytest.mark.parametrize('scenario,mark',[('gross',4.),('zero',0.)])
def test_only_whole_delivery_sells_and_settles(scenario,mark):
    engine=make(event(),scenario)
    engine.capital=0.
    engine.positions={'A.US':holding('A.US',13),'B.US':holding('B.US',7,38.)}
    data=quotes()
    engine.before_rebalance_bar(DAY,data,[])
    assert set(engine.positions)=={'B.US'} and engine.positions['B.US'].size==16
    assert engine.positions['B.US'].entry_price==pytest.approx((7*38+650*9/9.1)/16)
    assert engine.available_cash(DAY)==0 and engine.capital==mark and not engine.fill_records
    (claim,)=engine._stock_merger_cil_entitlements
    assert claim['whole_child_quantity']==9 and (claim['fractional_numerator'],claim['fractional_denominator'])==(1,10)
    assert claim['actual_cash_amount'] is claim['payment_date'] is None
    assert not claim['payment_verified'] and claim['scenario_mark']==mark
    engine.before_rebalance_bar(DAY,data,[])
    assert len(engine._stock_merger_cil_entitlements)==1
    next_day=pd.Timestamp('2025-08-29')
    engine.before_rebalance_bar(next_day,data,[])
    (fill,)=engine.fill_records
    assert fill.signed_quantity==-9 and fill.action=='reduce'
    assert engine.positions['B.US'].size==7 and engine.available_cash(next_day)==0
    assert engine.available_cash(pd.Timestamp('2030-01-01'))==360 and engine.capital==360+mark


@pytest.mark.parametrize('quantity,whole,fraction',[(1,0,.7),(10,7,0.)])
def test_zero_whole_or_zero_fraction(quantity,whole,fraction):
    engine=make(event(),'gross')
    engine.capital=0.
    engine.positions['A.US']=holding('A.US',quantity)
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert ('B.US' in engine.positions)==bool(whole)
    assert ('B.US' in engine._pending_child_sales)==bool(whole)
    (receipt,)=engine._stock_merger_cil_entitlements
    assert receipt['whole_child_quantity']==whole and receipt['fractional_share_equivalent']==fraction
    assert bool(engine._cash_receivables)==bool(fraction)


@pytest.mark.parametrize('change',[
    dict(us_stock_merger_cil_contract='true'),dict(stock_ratio_denominator=0),dict(stock_ratio_numerator=True),
    dict(ratio=.71),dict(child='A.US'),dict(legal_date='2025-08-29'),dict(completion_confirmed=False),
    dict(us_known_mixed_merger_cash_contract=True),dict(actual_cash_amount=3.),dict(payment_status='paid'),
    dict(fractional_proceeds_known=True),dict(pay_date='2025-09-01'),dict(amount=5.),
    dict(completion_available_at='2025-08-28T13:29:00Z'),
    dict(completion_published_at='2025-08-28T12:30:01Z',completion_available_at='2025-08-28T13:30:01Z'),
])
def test_conflicting_terms_or_late_publication_rejected(change):
    with pytest.raises(ValueError):
        make(event(**change))


def test_contract_requires_unique_daily_us_whole_share_account():
    for change in [dict(us_cash_account=False),dict(us_whole_shares=False),dict(interval='1m'),
                   dict(us_corporate_actions=[event(),event(symbol='D.US')])]:
        with pytest.raises(ValueError):
            make(event(),**change)


@pytest.mark.parametrize('problem',['missing','invalid','fractional_parent'])
def test_invalid_entitlement_cannot_remove_parent_or_credit_cash(problem):
    engine=make(event(),'gross')
    engine.capital=10.
    engine.positions['A.US']=holding('A.US',1.5 if problem=='fractional_parent' else 13)
    data=quotes() if problem!='missing' else {}
    if problem=='invalid':
        data['B.US'].loc[DAY,'high']=39.
    with pytest.raises(ValueError):
        engine.before_rebalance_bar(DAY,data,[])
    assert engine.capital==10. and set(engine.positions)=={'A.US'}
    assert not engine._stock_merger_cil_entitlements and not engine._cash_receivables


def test_inconsistent_restored_parent_cannot_credit_twice():
    engine=make(event(),'gross')
    engine.capital=0.
    parent=holding('A.US',13)
    engine.positions['A.US']=parent
    engine.before_rebalance_bar(DAY,quotes(),[])
    engine.positions['A.US']=parent
    engine._event_cursor=0
    with pytest.raises(ValueError,match='already credited'):
        engine.before_rebalance_bar(DAY,quotes(),[])
    assert engine.capital==4 and len(engine._stock_merger_cil_entitlements)==1


@pytest.mark.parametrize('flag',[{},dict(us_stock_merger_cil_contract=False)])
def test_legacy_stock_merger_unchanged(flag):
    legacy=dict(symbol='A.US',kind='merger',date='2025-08-28',amount=0.,child='B.US',ratio=.7,source='legacy')
    engine=make({**legacy,**flag},'gross')
    engine.positions['A.US']=holding('A.US',13)
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert engine.positions['B.US'].size==pytest.approx(9.1)
    assert not engine._stock_merger_cil_entitlements


@pytest.mark.parametrize('scenario,mark',[('gross',4.),('zero',0.)])
def test_fraction_cannot_fund_another_purchase_through_terminal_liquidation(scenario,mark):
    days=pd.bdate_range('2025-08-20','2025-09-05')
    parent=pd.DataFrame(dict(open=50.,high=50.,low=50.,close=50.,volume=1_000_000.),
                        index=days[days<DAY])
    other=pd.DataFrame(dict(open=26.,high=26.,low=26.,close=26.,volume=1_000_000.),index=days)
    data={'A.US':parent,'B.US':quotes()['B.US'],'C.US':other}
    targets=pd.DataFrame({'A.US':(days<DAY).astype(float),'B.US':0.,'C.US':(days>=DAY).astype(float)},index=days)
    engine=make(event(),scenario,initial_cash=650.,position_adjustment='rebalance',
                rebalance_mask=[d.date().isoformat() for d in days])
    engine._execute_bars(days,data,pd.DataFrame({s:frame.close for s,frame in data.items()}),targets,list(data))
    buys=[f for f in engine.fill_records if f.symbol=='C.US' and f.signed_quantity>0]
    assert buys and sum(f.signed_quantity for f in buys)==13
    assert all(f.timestamp>=pd.Timestamp('2025-09-01') for f in buys)
    delivered=[f for f in engine.fill_records if f.symbol=='B.US']
    assert len(delivered)==1 and delivered[0].signed_quantity==-9
    assert engine.equity_snapshots[-1].equity==pytest.approx(360.+mark)
    assert engine.available_cash(pd.Timestamp('2025-09-30'))==pytest.approx(360.)
    assert not engine.positions
