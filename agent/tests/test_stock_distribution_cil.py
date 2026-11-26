"""Parent-retaining due-bill stock rights through the owning cash engine."""
from dataclasses import replace
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position
from backtest.engines.stock_distribution_cil import stock_distribution_entitlement
DAY=pd.Timestamp('2025-08-28')

def event(**change):
 e=dict(symbol='A.US',child='B.US',kind='distribution',date='2025-08-28',legal_date='2025-08-27',record_date='2025-08-25',
  entitlement_close_date='2025-08-27',due_bill_start='2025-08-25',due_bill_end='2025-08-27',
  due_bill_notice_publication_date='2025-08-20',due_bill_notice_available_at='2025-08-21T04:59:59.999Z',
  due_bill_notice_availability_basis='publication_date_eod_plus_one_hour',due_bill_notice_sha256='a'*64,due_bill_source='primary-due-bill-fixture',
  parent_retained=True,entitlement_basis='prior_cum_distribution_close_with_due_bills',amount=0.,ratio=.7,stock_ratio_numerator=7,stock_ratio_denominator=10,
  us_stock_distribution_cil_contract=True,cash_fraction_source='primary-fraction-fixture',cash_fraction_policy='cash_in_lieu_unknown_unpaid',
  cash_entitlement_id='distribution-fixture',cash_currency='USD',pay_date=None,payment_status='unconfirmed',actual_cash_amount=None,fractional_proceeds_known=False,
  completion_confirmed=True,completion_availability_basis='sec_acceptance_exact',completion_sec_accession='0000000001-25-000001',
  completion_sec_accepted_at='2025-08-27T21:00:00Z',completion_published_at='2025-08-27T21:00:00Z',completion_available_at='2025-08-27T21:00:00Z',
  completion_clock_sha256='b'*64,source='primary-completion-fixture',
  completion_source='https://www.sec.gov/Archives/edgar/data/1/000000000125000001/source.htm',
  availability_source='https://www.sec.gov/Archives/edgar/data/1/000000000125000001/0000000001-25-000001-index.html',
  availability_model='Exact SEC acceptance;not broker receipt',stock_entitlement_source='primary-ratio-fixture',
  stock_delivery_model='effective_session_then_native_liquidation',broker_delivery_certified=False)
 e.update(change);return e

def make(e=None,scenario='zero',**change):
 cfg=dict(us_cash_account=True,us_whole_shares=True,interval='1D',us_settlement_dates=[d.date().isoformat() for d in pd.bdate_range('2025-08-01','2025-10-01')],
          us_unknown_cash_claim_value=scenario,us_corporate_actions=[event() if e is None else e],us_commission=0.,us_minimum_fee=0.,slippage_us=0.)
 return GlobalEquityEngine({**cfg,**change},market='us')

def holding(symbol,qty,price=50.):return Position(symbol,1,price,pd.Timestamp('2025-08-01'),qty)


def test_funded_state_protects_delivery_then_native_owner_sells_next_session():
 from src.quantlib.connors_allocation import connors_weights
 engine=make();engine.capital=500.;engine.positions={'A.US':holding('A.US',13),'B.US':holding('B.US',7,38.)}
 data=quotes();engine.before_rebalance_bar(DAY,data,[])
 extras=engine.funded_rebalance_state_extras(DAY)
 assert extras=={'modeled_pending_child_sales':{'B.US':{'date':'2025-08-28','size':9.}}}
 extras['modeled_pending_child_sales']['B.US']['size']=0
 assert engine._pending_child_sales['B.US']['size']==9
 state=dict(equity=500.+13*22+16*40,available_cash=500.,opens={'A.US':22.,'B.US':40.},
            positions={s:dict(size=p.size,direction=p.direction,leverage=p.leverage,entry_price=p.entry_price) for s,p in engine.positions.items()},
            **engine.funded_rebalance_state_extras(DAY))
 feature=dict(rsi2=80.,previous_rsi2=80.,entry_eligible=False,above_ma200=False)
 weights=connors_weights({'A.US':feature,'B.US':feature},state,policy='rsi30_control',execution='2025-08-28')
 assert weights=={'B.US':9*40/state['equity']}
 engine._bar_ts=DAY
 engine._execute_target_rebalance({'A.US':0.,'B.US':weights['B.US']},data,DAY,state['equity'],['A.US','B.US'])
 # The inherited native guard blocks the entire child on delivery day,
 # including pre-existing strategy shares; a smaller target is not a fill.
 assert engine.positions['B.US'].size==16
 assert not [f for f in engine.fill_records if f.symbol=='B.US']
 engine.before_rebalance_bar(pd.Timestamp('2025-08-29'),data,[])
 assert engine.positions['B.US'].size==7
 assert engine.fill_records[-1].reason=='modeled_delivered_share_sale'
 assert engine.funded_rebalance_state_extras(pd.Timestamp('2025-08-29'))=={}
def quotes():
 days=pd.bdate_range('2025-08-20','2025-09-05')
 return {symbol:pd.DataFrame(dict(open=price,high=price,low=price,close=price,volume=1_000_000.),index=days) for symbol,price in [('A.US',22.),('B.US',40.)]}

@pytest.mark.parametrize('scenario,mark',[('zero',0.),('gross',4.)])
@pytest.mark.parametrize('existing',[False,True])
def test_parent_retained_existing_child_and_only_whole_delivery_sold(scenario,mark,existing):
 engine=make(scenario=scenario);engine.capital=0.;parent=holding('A.US',13)
 engine.positions={'A.US':parent}
 if existing:engine.positions['B.US']=replace(holding('B.US',7,38.),entry_commission=2.)
 engine.before_rebalance_bar(DAY,quotes(),[])
 assert engine.positions['A.US']==parent and 'A.US' not in engine._terminated
 assert engine.positions['B.US'].size==9+(7 if existing else 0)
 assert engine.positions['B.US'].entry_commission==(2. if existing else 0.)
 assert engine.capital==mark and engine.available_cash(DAY)==0
 (receipt,)=engine._stock_distribution_cil_entitlements
 assert receipt['parent_retained'] and receipt['parent_quantity_after']==13
 assert (receipt['fractional_numerator'],receipt['fractional_denominator'])==(1,10)
 assert receipt['cash_fraction_policy']=='cash_in_lieu_unknown_unpaid' and receipt['spendable_cash']==0
 assert not engine._stock_merger_cil_entitlements and not engine.fill_records
 engine.before_rebalance_bar(DAY,quotes(),[]);assert len(engine._stock_distribution_cil_entitlements)==1
 engine.before_rebalance_bar(pd.Timestamp('2025-08-29'),quotes(),[])
 (fill,)=engine.fill_records
 assert fill.signed_quantity==-9 and fill.reason=='modeled_delivered_share_sale'
 assert engine.trades[-1].exit_reason=='modeled_delivered_share_sale'
 assert engine.positions['A.US']==parent
 assert ('B.US' in engine.positions)==existing
 if existing:assert engine.positions['B.US'].size==7
 assert engine.available_cash(pd.Timestamp('2030-01-01'))==360. and engine.capital==360.+mark

@pytest.mark.parametrize('qty,whole,fraction',[(1,0,.7),(10,7,0.)])
def test_no_fractional_position_fill_or_synthetic_cash_payment(qty,whole,fraction):
 engine=make(scenario='gross');engine.capital=0.;engine.positions['A.US']=holding('A.US',qty)
 engine.before_rebalance_bar(DAY,quotes(),[])
 assert engine.positions['A.US'].size==qty and ('B.US' in engine.positions)==bool(whole)
 (receipt,)=engine._stock_distribution_cil_entitlements
 assert receipt['whole_child_quantity']==whole and receipt['fractional_share_equivalent']==fraction
 assert receipt['actual_cash_amount'] is receipt['payment_date'] is None
 assert engine.available_cash(pd.Timestamp('2030-01-01'))==0 and not engine.fill_records

@pytest.mark.parametrize('change',[
 dict(parent_retained=False),dict(kind='merger'),dict(child='A.US'),dict(child='B.HK'),
 dict(us_stock_distribution_cil_contract='true'),dict(us_stock_merger_cil_contract=True),dict(us_sourced_stock_successor_contract=True),
 dict(stock_ratio_denominator=0),dict(stock_ratio_numerator=True),dict(ratio=.71),
 dict(amount=4_000_000_000),dict(cash_currency='HKD'),dict(actual_cash_amount=3.),dict(pay_date='2025-09-01'),dict(payment_status='paid'),
 dict(fractional_proceeds_known=True),dict(completion_confirmed=False),dict(broker_delivery_certified=True),
 dict(completion_available_at='2025-08-27T21:00:01Z'),dict(completion_sec_accepted_at='2025-08-28T13:30:01Z',completion_published_at='2025-08-28T13:30:01Z',completion_available_at='2025-08-28T13:30:01Z'),
 dict(completion_availability_basis='publication_plus_one_hour'),dict(completion_sec_accession='wrong'),dict(completion_clock_sha256='bad'),
 dict(due_bill_start='2025-08-26'),dict(due_bill_end='2025-08-26'),dict(entitlement_basis='record_date_snapshot'),
 dict(due_bill_notice_sha256='bad'),dict(due_bill_notice_available_at='2025-08-21T05:00:00Z'),dict(date='2025-08-29'),
])
def test_invalid_rights_clocks_modes_and_rounded_terms_rejected(change):
 with pytest.raises(ValueError):make(event(**change))

@pytest.mark.parametrize('change',[dict(us_cash_account=False),dict(us_whole_shares=False),dict(interval='1m'),dict(us_corporate_actions=[event(),event()])])
def test_contract_requires_unique_daily_us_whole_share_mode(change):
 with pytest.raises(ValueError):make(**change)

@pytest.mark.parametrize('problem',['missing_quote','invalid_quote','fractional_parent','overlapping_delivery'])
def test_preflight_failure_does_not_credit_rights_remove_parent_or_create_child(problem):
 engine=make(scenario='gross');engine.capital=10.;engine.positions['A.US']=holding('A.US',1.5 if problem=='fractional_parent' else 13)
 before=engine.positions.copy();data=quotes()
 if problem=='missing_quote':data={}
 if problem=='invalid_quote':data['B.US'].loc[DAY,'high']=39.
 if problem=='overlapping_delivery':engine._pending_child_sales['B.US']={'date':DAY-pd.Timedelta(days=1),'size':1}
 with pytest.raises(ValueError):engine.before_rebalance_bar(DAY,data,[])
 assert engine.capital==10. and engine.positions==before
 assert not engine._stock_distribution_cil_entitlements and not engine._cash_receivables


def test_same_restored_entitlement_is_not_credited_twice():
 engine=make(scenario='gross');engine.capital=0.;engine.positions['A.US']=holding('A.US',13)
 engine.before_rebalance_bar(DAY,quotes(),[]);engine._event_cursor=0
 with pytest.raises(ValueError,match='already credited'):engine.before_rebalance_bar(DAY,quotes(),[])
 assert engine.capital==4. and engine.positions['A.US'].size==13 and engine.positions['B.US'].size==9
 assert len(engine._stock_distribution_cil_entitlements)==1

@pytest.mark.parametrize('flag',[{},dict(us_stock_distribution_cil_contract=False)])
def test_legacy_distribution_contract_unchanged(flag):
 legacy=dict(symbol='A.US',child='B.US',kind='distribution',date='2025-08-28',amount=0.,ratio=.7,source='legacy',**flag)
 engine=make(legacy);engine.capital=0.;engine.positions['A.US']=holding('A.US',13)
 engine.before_rebalance_bar(DAY,quotes(),[])
 assert engine.positions['A.US'].size==13 and engine.positions['B.US'].size==pytest.approx(9.1)
 assert not engine._stock_distribution_cil_entitlements

@pytest.mark.parametrize('scenario,expected',[('zero',646.),('gross',650.)])
def test_full_native_NAV_parent_ex_price_and_child_settlement_no_fractional_buying_power(scenario,expected):
 days=pd.bdate_range('2025-08-20','2025-09-05');parent_price=pd.Series([50. if d<DAY else 22. for d in days],index=days)
 parent=pd.DataFrame({k:parent_price for k in ['open','high','low','close']});parent['volume']=1_000_000.
 data={'A.US':parent,'B.US':quotes()['B.US']}
 targets=pd.DataFrame({'A.US':1.,'B.US':0.},index=days)
 engine=make(scenario=scenario,initial_cash=650.,position_adjustment='rebalance',rebalance_mask=[str(days[0].date())])
 engine._execute_bars(days,data,pd.DataFrame({s:f.close for s,f in data.items()}),targets,list(data))
 assert not engine.positions and engine.equity_snapshots[-1].equity==pytest.approx(expected)
 assert engine.available_cash(pd.Timestamp('2030-01-01'))==646.
 fills=[f for f in engine.fill_records if f.reason=='modeled_delivered_share_sale']
 assert len(fills)==1 and fills[0].signed_quantity==-9 and fills[0].timestamp==pd.Timestamp('2025-08-29')
 assert all(float(f.signed_quantity).is_integer() for f in engine.fill_records)

@pytest.mark.parametrize('case,expected_entitlement',[('post_record_buy',True),('pre_ex_sell',False),('ex_date_buy',False)])
def test_due_bill_transfer_uses_cum_close_holdings_not_record_snapshot(case,expected_entitlement):
 days=pd.bdate_range('2025-08-20','2025-09-05');p=pd.Series([50. if d<DAY else 22. for d in days],index=days)
 parent=pd.DataFrame({k:p for k in ['open','high','low','close']});parent['volume']=1_000_000.
 if case=='post_record_buy':weights=(days>=pd.Timestamp('2025-08-26')).astype(float);rebalance=['2025-08-26']
 elif case=='pre_ex_sell':weights=(days<pd.Timestamp('2025-08-26')).astype(float);rebalance=['2025-08-20','2025-08-26']
 else:weights=(days>=DAY).astype(float);rebalance=['2025-08-28']
 data={'A.US':parent,'B.US':quotes()['B.US']};targets=pd.DataFrame({'A.US':weights,'B.US':0.},index=days)
 engine=make(initial_cash=650.,position_adjustment='rebalance',rebalance_mask=rebalance)
 engine._execute_bars(days,data,pd.DataFrame({s:f.close for s,f in data.items()}),targets,list(data))
 assert bool(engine._stock_distribution_cil_entitlements)==expected_entitlement
 if expected_entitlement:
  (receipt,)=engine._stock_distribution_cil_entitlements
  assert receipt['parent_quantity']==13 and receipt['whole_child_quantity']==9
