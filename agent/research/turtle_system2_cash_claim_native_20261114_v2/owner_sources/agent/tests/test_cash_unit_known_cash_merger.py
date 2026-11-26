"""Native claim custody,unit retirement,stale intents and unavailable principal."""
from copy import deepcopy
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from tests.test_cash_unit_orders import wide,ladder,once,unit_run,snapshot
from tests.test_known_cash_merger import event

def contract():
    return event(date='2021-03-03',legal_date='2021-03-03',last_trade_date='2021-03-02',amount=95.,
        completion_available_at='2021-03-03T13:00:00+00:00',cash_entitlement_id='A-20210303-cash')

def run_claim(**changes):
    d,f=wide();f['A.US'].loc[d[1],['open','high','low','close']]=[120.,125.,110.,120.]
    b=f['A.US'].copy();b[['open','high','low','close']]=[25.,26.,24.,25.];f['B.US']=b
    f['A.US']=f['A.US'].loc[f['A.US'].index<d[2]]
    def plan(bars,state,day):
        if state['bootstrap']:return[ladder()]
        if day==d[1]:
            p=state['positions']['A.US'];return[
                dict(id='A-stale-exit',kind='unit_exit',symbol='A.US',campaign_id=p['campaign']['id'],mode='stop',price=100.),
                ladder(id='A-stale-add',campaign_id=p['campaign']['id'],price=p['campaign']['last_fill']+5.),
                ladder(id='B-new',symbol='B.US',quantity=100,price=25.,max_units=1)]
        return[]
    kwargs=dict(initial_cash=1000.,us_corporate_actions=[contract()],us_cash_unit_known_cash_merger_retirement=True)
    kwargs.update(changes);return unit_run(plan,f,**kwargs)

def retired(e):return next(r for r in e._day_journal if r['event']=='unit_known_cash_merger_retirement')

def test_claim_owner_retains_all_money_and_retirement_creates_no_sale():
    e=run_claim();r=retired(e)
    assert sum(u['quantity']for u in r['units'])==8 and r['native_claim']['principal_amount']==760.
    assert r['cancelled_order_ids']==['A-stale-exit','A-stale-add']
    assert r['no_new_cash_or_fills']and r['actual_fill_count']==4
    assert len([f for f in e.fill_records if f.symbol=='A.US'])==4
    assert all(f.action in ('open','increase')for f in e.fill_records if f.symbol=='A.US')
    assert e._known_cash_merger_claims[0]['spendable_cash']==0.
    assert 'A.US'not in e._day_units.books and 'A.US'not in e.positions

def test_unpaid_principal_cannot_finance_simultaneous_other_market_entry():
    e=run_claim();fill=next(f for f in e.fill_records if f.symbol=='B.US'and f.action=='open')
    assert fill.signed_quantity==4 and fill.execution_price==25.
    assert min(r['available_cash']for r in e._cash_journal)==0.
    assert any(r['unavailable_claims']>=760. for r in e._cash_journal if r['date']>='2021-03-03')

def test_claim_retirement_works_with_original_split_option_and_no_quote():
    e=run_claim(us_cash_unit_split_rebase=True);assert retired(e)['symbol']=='A.US'

def test_default_off_preserves_old_unsupported_unit_state():
    with pytest.raises(ValueError,match='UNKNOWN_NATIVE_UNIT_POSITION_SET'):
        run_claim(us_cash_unit_known_cash_merger_retirement=False)

def restore_units(e):
    e=deepcopy(e);book=snapshot(e,pd.Timestamp('2021-03-01'))['positions']['A.US']['campaign']
    e._day_units.books['A.US']=deepcopy(book);e._day_units.retired_cash_claim_ids.clear();return e

@pytest.mark.parametrize('corrupt',[
    'quantity','principal','receipt_date','receipt_amount','duplicate_claim','missing_id','action_quantity',
    'claim_clock','wrong_symbol','missing_action','fractional_unit','unverified_changed',
])
def test_custody_conflicts_never_retire_or_credit(corrupt):
    e=restore_units(run_claim());u=e._day_units
    if corrupt=='quantity':e._known_cash_merger_claims[0]['parent_quantity']+=1
    if corrupt=='principal':e._known_cash_merger_claims[0]['principal_amount']=float('nan')
    if corrupt=='receipt_date':e._cash_receivables[0]['date']='2021-03-04'
    if corrupt=='receipt_amount':e._cash_receivables[0]['amount']+=1
    if corrupt=='duplicate_claim':e._known_cash_merger_claims.append(deepcopy(e._known_cash_merger_claims[0]))
    if corrupt=='missing_id':e._known_cash_merger_ids.clear()
    if corrupt=='action_quantity':e._action_journal[0]['held_size']+=1
    if corrupt=='claim_clock':e._known_cash_merger_claims[0]['processing_date']='2021-03-04'
    if corrupt=='wrong_symbol':e._known_cash_merger_claims[0]['symbol']='B.US'
    if corrupt=='missing_action':e._action_journal.clear()
    if corrupt=='fractional_unit':u.books['A.US']['units'][0]['quantity']=2.
    if corrupt=='unverified_changed':e._known_cash_merger_claims[0]['payment_verified']=True
    money=e.capital;fills=len(e.fill_records);journal=len(e._day_journal)
    with pytest.raises(ValueError,match='UNKNOWN_NATIVE_UNIT_CASH_MERGER'):u._retire_known_cash_mergers(pd.Timestamp('2021-03-03'))
    assert e.capital==money and len(e.fill_records)==fills and len(e._day_journal)==journal
    assert 'A.US'in u.books and not u.retired_cash_claim_ids

def test_repeated_retirement_is_idempotent_but_inconsistent_restore_rejects():
    e=run_claim();money=e.capital;fills=len(e.fill_records)
    e._day_units._retire_known_cash_mergers(pd.Timestamp('2021-03-03'))
    assert e.capital==money and len(e.fill_records)==fills
    book=snapshot(e,pd.Timestamp('2021-03-01'))['positions']['A.US']['campaign'];e._day_units.books['A.US']=deepcopy(book)
    with pytest.raises(ValueError,match='IDENTITY'):e._day_units._retire_known_cash_mergers(pd.Timestamp('2021-03-03'))

@pytest.mark.parametrize('cfg',[
    {'us_cash_unit_known_cash_merger_retirement':'true'},
    {'us_cash_day_orders':True,'us_cash_unit_known_cash_merger_retirement':True},
])
def test_retirement_opt_in_is_boolean_and_requires_native_unit_mode(cfg):
    config=dict(us_cash_account=True,us_whole_shares=True,position_adjustment='hold');config.update(cfg)
    with pytest.raises(ValueError,match='Known cash merger unit retirement'):GlobalEquityEngine(config)
