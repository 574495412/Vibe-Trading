"""Mixed-merger principal, modeled child disposal and buying-power boundaries."""
from copy import deepcopy
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def event(**overrides):
    value=dict(symbol='A.US',kind='merger',date='2025-08-28',legal_date='2025-08-27',last_trade_date='2025-08-27',
        amount=5.,child='B.US',ratio=1.,source='completed-terms-fixture',completion_source='completion-fixture',
        cash_amount_source='cash-terms-fixture',stock_entitlement_source='stock-terms-fixture',
        us_known_mixed_merger_cash_contract=True,cash_entitlement_id='mixed-A-20250828',cash_currency='USD',
        completion_confirmed=True,pay_date=None,payment_status='unconfirmed',completion_available_at='2025-08-28T12:00:00Z',
        availability_source='published-clock-fixture',availability_model='fixture, not historical certification',
        stock_delivery_model='effective_session_then_native_liquidation',broker_delivery_certified=False)
    value.update(overrides)
    return value


def make(e,claim='zero',**kwargs):
    cfg=dict(us_cash_account=True,us_whole_shares=True,interval='1D',us_settlement_dates=[str(d.date()) for d in pd.bdate_range('2025-08-01','2025-10-01')],us_unknown_cash_claim_value=claim,us_corporate_actions=[e],us_commission=0.,us_minimum_fee=0.,slippage_us=0.)
    cfg.update(kwargs);return GlobalEquityEngine(cfg,market='us')


def quotes():
    days=pd.bdate_range('2025-08-28','2025-09-05')
    return {'B.US':pd.DataFrame(dict(open=40.,high=40.,low=40.,close=40.,volume=1000000.),index=days)}


@pytest.mark.parametrize('valuation',['gross','zero'])
def test_fixed_cash_remains_locked_as_child_is_delivered_and_sold(valuation):
    e=make(event(),valuation);e.capital=0.;e.positions['A.US']=Position('A.US',1,50.,pd.Timestamp('2025-08-01'),20.)
    d=pd.Timestamp('2025-08-28');data=quotes();e.before_rebalance_bar(d,data,[])
    assert 'A.US' not in e.positions and e.positions['B.US'].size==20 and e.capital==100
    assert e.available_cash(d)==0 and not e.fill_records
    (claim,)=e._known_mixed_merger_cash_claims;assert claim['principal_amount']==100 and claim['modeled_child_quantity']==20 and claim['payment_date'] is None and not claim['payment_verified']
    for value in [e,deepcopy(e)]:
        value.before_rebalance_bar(d,data,[]);assert len(value._known_mixed_merger_cash_claims)==1 and value.capital==100
    e.before_rebalance_bar(pd.Timestamp('2025-08-29'),data,[])
    assert not e.positions and e.capital==900 and e.fill_records[-1].reason=='modeled_delivered_share_sale'
    assert e.available_cash(pd.Timestamp('2030-01-01'))==800
    assert sum(r['amount'] for r in e._cash_receivables if r['date'] is None)==100


def test_delivered_sleeve_does_not_sell_preexisting_child_holdings():
    e=make(event());e.capital=0.;e.positions['A.US']=Position('A.US',1,50.,pd.Timestamp('2025-08-01'),20.);e.positions['B.US']=Position('B.US',1,38.,pd.Timestamp('2025-08-01'),7.)
    data=quotes();e.before_rebalance_bar(pd.Timestamp('2025-08-28'),data,[]);assert e.positions['B.US'].size==27
    e.before_rebalance_bar(pd.Timestamp('2025-08-29'),data,[]);assert e.positions['B.US'].size==7 and e.fill_records[-1].signed_quantity==-20 and e.capital==900


@pytest.mark.parametrize('bad_quote',['absent','zero','bad_high'])
def test_missing_or_invalid_child_price_cannot_credit_principal_or_remove_parent(bad_quote):
    e=make(event());e.capital=50.;e.positions['A.US']=Position('A.US',1,50.,pd.Timestamp('2025-08-01'),20.);data=quotes()
    if bad_quote=='absent':data={}
    elif bad_quote=='zero':data['B.US'].loc['2025-08-28','close']=0
    else:data['B.US'].loc['2025-08-28','high']=39
    with pytest.raises(ValueError,match='mixed-merger child quote'):e.before_rebalance_bar(pd.Timestamp('2025-08-28'),data,[])
    assert e.capital==50 and 'A.US' in e.positions and not e._known_mixed_merger_cash_claims and not e._cash_receivables


@pytest.mark.parametrize('change',[
    dict(child='A.US'),dict(child='B.HK'),dict(child=None),dict(ratio=0),dict(ratio=True),dict(ratio=float('nan')),dict(ratio=float('inf')),
    dict(stock_entitlement_source=''),dict(stock_delivery_model='actual_broker'),dict(broker_delivery_certified=True),
    dict(us_known_cash_merger_contract=True),dict(us_known_mixed_merger_cash_contract='true'),dict(amount=0),dict(amount=True),
    dict(cash_currency='HKD'),dict(payment_status='paid'),dict(pay_date='2025-08-29'),dict(completion_confirmed=False),
    dict(completion_available_at='2025-08-28'),dict(completion_available_at='2025-08-28T14:00:00Z'),dict(availability_source='')])
def test_incomplete_or_conflicting_mixed_terms_reject(change):
    with pytest.raises(ValueError):make(event(**change))


def test_wrong_mode_and_duplicate_identity_reject():
    with pytest.raises(ValueError):make(event(),us_cash_account=False)
    with pytest.raises(ValueError):make(event(),interval='1m')
    with pytest.raises(ValueError):make(event(),us_corporate_actions=[event(),event(symbol='D.US')])


def test_partial_restored_parent_cannot_double_credit():
    e=make(event());e.capital=0.;p=Position('A.US',1,50.,pd.Timestamp('2025-08-01'),20.);e.positions['A.US']=p;e.before_rebalance_bar(pd.Timestamp('2025-08-28'),quotes(),[]);e._event_cursor=0;e.positions['A.US']=p
    with pytest.raises(ValueError,match='already credited'):e.before_rebalance_bar(pd.Timestamp('2025-08-28'),quotes(),[])
    assert e.capital==100 and len(e._known_mixed_merger_cash_claims)==1


@pytest.mark.parametrize('valuation,expected',[('gross',100.),('zero',0.)])
def test_absent_and_false_contract_preserve_legacy_cash_semantics(valuation,expected):
    for flag in [None,False]:
        ev=dict(symbol='A.US',kind='merger',date='2025-08-28',amount=5.,child='B.US',ratio=1.,source='legacy-fixture')
        if flag is not None:ev['us_known_mixed_merger_cash_contract']=flag
        e=make(ev,valuation);e.capital=0.;e.positions['A.US']=Position('A.US',1,50.,pd.Timestamp('2025-08-01'),20.);e.before_rebalance_bar(pd.Timestamp('2025-08-28'),quotes(),[])
        assert e.capital==expected and e.available_cash(pd.Timestamp('2025-08-28'))==0 and not e._known_mixed_merger_cash_claims and e.positions['B.US'].size==20


@pytest.mark.parametrize('valuation',['gross','zero'])
def test_native_account_cannot_reinvest_or_release_unpaid_mixed_principal(valuation):
    dates=pd.bdate_range('2025-08-20','2025-09-05');parent=pd.DataFrame(dict(open=50.,high=50.,low=50.,close=50.,volume=1000000.),index=dates[dates<'2025-08-28']);other=pd.DataFrame(dict(open=25.,high=25.,low=25.,close=25.,volume=1000000.),index=dates);data={'A.US':parent,'B.US':quotes()['B.US'],'C.US':other}
    targets=pd.DataFrame({'A.US':(dates<'2025-08-28').astype(float),'B.US':0.,'C.US':(dates>='2025-08-28').astype(float)},index=dates)
    e=make(event(),valuation,initial_cash=1000.,position_adjustment='rebalance',rebalance_mask=[str(d.date()) for d in dates]);e._execute_bars(dates,data,pd.DataFrame({k:v.close for k,v in data.items()}),targets,list(data))
    buys=[f for f in e.fill_records if f.symbol=='C.US' and f.signed_quantity>0];assert buys and sum(f.notional for f in buys)<=800 and min(f.timestamp for f in buys)>=pd.Timestamp('2025-09-02')
    # Terminal C proceeds are also unsettled at the last bar. Later they can
    # fund800, while the separate100 known merger principal remains locked.
    assert e.capital==pytest.approx(900.) and e.available_cash(dates[-1])==pytest.approx(0.) and not e.positions
    assert e.available_cash(pd.Timestamp('2025-09-30'))==pytest.approx(800.)
    assert e.equity_snapshots[-1].equity==pytest.approx(900.) and e._known_mixed_merger_cash_claims[0]['payment_date'] is None
