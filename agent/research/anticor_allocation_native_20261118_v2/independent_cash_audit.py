"""Reconcile actual native monthly-account fills, cash, claims and close marks.

No strategy/allocator is imported, no desired targets are recomputed and no
hypothetical portfolio is run. This audits only transactions in native output.
Adapted from the mature local OLMAR/HRP/Kelly financial reconciliation, with
selection/target auditing deliberately delegated to its separate owner.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import json
import math
import sqlite3
import traceback

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


REPORT = HERE/'independent_cash_audit.json'
TOL = 2e-6


def close(actual, expected, context):
    assert math.isfinite(float(actual)) and math.isfinite(float(expected)), context
    error = abs(float(actual)-float(expected))
    assert error <= TOL, (context, actual, expected)
    return error


def dump_report(value):
    REPORT.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,
        default=lambda item: item.item() if isinstance(item,np.generic) else str(item))+'\n')


def audit_account(row, protocol, db):
    run = __import__('pathlib').Path(row['run_dir']); art = run/'artifacts'
    cfg = read(run/'config.json')
    state = read(run/'state.json')['status']
    response = read(run/'backtest_tool_receipt.json')
    benches = [dict(b) for b in db.execute('SELECT * FROM bench_history WHERE artifact_id=?',
                                           (row['artifact_id'],)).fetchall()]
    assert benches == read(run/'bench_readback.json')
    if not row.get('complete'):
        assert state in {'failure','failed'} and response['status'] != 'ok' and not benches
        assert row.get('calendar_cagr') is None and row.get('max_drawdown') is None
        return dict(case=row['key'],complete=False,return_evidence='UNKNOWN',
                    native_state=state,actual_initial_benches=0,
                    error=response.get('error'),run_dir=str(run))
    assert state == 'success' and response['status'] == 'ok'
    assert response['bench_record']['status'] == 'recorded'
    assert len(benches) == 1 and benches[0]['run_dir'] == str(run)
    assert benches[0]['bench_type'] == 'initial'
    assert cfg['us_cash_account'] and cfg['us_whole_shares'] and cfg['leverage'] == 1
    assert cfg['position_adjustment'] == 'rebalance' and not cfg.get('us_cash_day_orders',False)
    assert not cfg.get('cash_rebalance_retry_sessions',0)
    assert cfg['initial_cash'] == protocol['account']['capital_USD']
    scale = 1 if row['cost'] == 'standard' else 2
    for field, expected in [('us_commission',.003*scale),('us_minimum_fee',1.*scale),('slippage_us',.001*scale)]:
        close(cfg[field],expected,'unchanged frozen '+field)
    assert set(cfg['rebalance_mask']) == set(protocol['budget_by_execution'])
    assert not any(e['kind'] in {'dividend','cash_dividend'} for e in cfg['us_corporate_actions'])
    equity = pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    positions = pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    assert len(equity) == protocol['account']['NAV_sessions'] == 877
    assert str(equity.index[0].date()) == protocol['account']['start']
    assert str(equity.index[-1].date()) == protocol['account']['end']
    assert positions.index.equals(equity.index)
    assert np.isfinite(positions.to_numpy()).all() and (positions.to_numpy()>=-1e-12).all()
    fills = [json.loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
    by_day, actions = defaultdict(list), defaultdict(list)
    for fill in fills: by_day[fill['timestamp'][:10]].append(fill)
    for action in read(art/'corporate_action_journal.json'):
        actions[action['processed_session']].append(action)
    cash_journal = {r['date']:r for r in read(art/'cash_account_journal.json')}
    assert list(cash_journal) == list(equity.index.strftime('%Y-%m-%d'))
    receivables = read(art/'cash_receivables.json')
    settlement = pd.DatetimeIndex(cfg['us_settlement_dates'])
    held, pending_children = defaultdict(float), {}
    cash = float(cfg['initial_cash']); claims = []; receivable_cursor = 0
    quotes = {}; metrics = Counter(); max_errors = defaultdict(float)
    fees = slippage = notional = 0.; gross = []; held_events = []

    def quote(symbol, day, field):
        if symbol not in quotes:
            quotes[symbol] = pd.read_csv(art/('ohlcv_'+symbol+'.csv'),index_col=0,
                parse_dates=True,float_precision='round_trip')
        value = float(quotes[symbol].at[pd.Timestamp(day),field])
        assert math.isfinite(value) and value>0, (day,symbol,field,'actual native quote')
        return value

    def check(key, actual, expected):
        max_errors[key] = max(max_errors[key],close(actual,expected,(row['key'],day,key)))

    def due(day):
        lag = 2 if day<'2024-05-28' else 1
        return str(settlement[settlement>pd.Timestamp(day)][lag-1].date())

    def unavailable(day):
        return sum(amount for pay,amount in claims if pay is None or day<=pay)

    def claim(amount, pay, symbol, kind, *, legacy_mark=False, **identity):
        nonlocal cash, receivable_cursor
        if legacy_mark and pay is None and cfg['us_unknown_cash_claim_value']=='zero':
            amount=0.
        actual = receivables[receivable_cursor]; receivable_cursor += 1
        assert actual['date']==pay and actual['symbol']==symbol and actual['kind']==kind
        for key,value in identity.items(): assert actual[key]==value,(key,actual,value)
        check('receivable_amount',actual['amount'],amount)
        assert amount>=-TOL
        claims.append((pay,float(amount))); cash += amount
        metrics['receivable_'+kind] += 1

    def apply_action(action):
        nonlocal fees
        symbol=action['symbol']; quantity=held[symbol]
        check('action_custody',action['held_size'],quantity)
        if not quantity:
            return
        assert action['kind']!='unsupported', 'A completed native account cannot hold an unsupported action'
        held_events.append(dict(date=day,symbol=symbol,kind=action['kind'],quantity=quantity))
        if action['kind']=='split':
            exact=Fraction(int(quantity))*Fraction(str(action['ratio']))
            whole=exact.numerator//exact.denominator; fraction=float(exact-whole)
            held[symbol]=float(whole)
            if fraction>1e-8:
                check('fractional_split_size',action['fractional_size'],fraction)
                price=quote(symbol,day,'open')*(1-cfg['slippage_us'])
                fee=max(fraction*price*cfg['us_commission'],cfg['us_minimum_fee'])
                check('fractional_split_price',action['modeled_fractional_price'],price)
                check('fractional_split_fee',action['modeled_fractional_fee'],fee)
                claim(fraction*price-fee,due(day),symbol,'modeled_fractional_cash')
                fees+=fee
            metrics['held_split']+=1
            return
        if action.get('us_known_cash_merger_contract') or action.get('us_known_mixed_merger_cash_contract'):
            assert action['kind']=='merger';held[symbol]=0.
            principal=quantity*action['amount'];receipt=action['known_cash_entitlement']
            check('known_merger_quantity',receipt['parent_quantity'],quantity)
            check('known_merger_principal',receipt['principal_amount'],principal)
            assert receipt['payment_date'] is None and receipt['spendable_cash']==0
            assert receipt['payment_verified'] is False
            identity=action['cash_entitlement_id']
            mixed=bool(action.get('us_known_mixed_merger_cash_contract'))
            if mixed:
                child=action['child'];child_qty=quantity*action['ratio']
                assert float(child_qty).is_integer()
                held[child]+=child_qty;pending_children[child]=dict(date=day,quantity=child_qty)
                check('mixed_merger_child_quantity',receipt['modeled_child_quantity'],child_qty)
                assert receipt['child']==child
            claim(principal,None,symbol,'known_mixed_merger_cash' if mixed else 'known_merger_cash',cash_entitlement_id=identity)
            metrics['held_known_cash_merger']+=1
            return
        if action.get('us_contingent_merger_contract'):
            assert action['kind']=='merger';held[symbol]=0.
            receipt=action['contingent_entitlement']
            principal=quantity*action['amount'];units=quantity*action['right_units_per_share']
            right_value=units*action['right_scenario_mark']
            check('contingent_cash',receipt['cash_entitlement'],principal)
            check('contingent_right_units',receipt['right_quantity'],units)
            check('contingent_right_mark',receipt['right_scenario_value'],right_value)
            claim(principal,None,symbol,'known_merger_cash',rights_id=receipt['rights_id'])
            claim(right_value,None,symbol,'nontransferable_contingent_right',rights_id=receipt['rights_id'])
            metrics['held_contingent_merger']+=1
            return
        distribution=bool(action.get('us_stock_distribution_cil_contract'))
        stock_cil=distribution or bool(action.get('us_stock_merger_cil_contract'))
        if stock_cil:
            exact=Fraction(int(quantity)*action['stock_ratio_numerator'],action['stock_ratio_denominator'])
            whole=exact.numerator//exact.denominator;fraction=exact-whole
            child=action['child'];opening=quote(child,day,'open')
            receipt=action['stock_distribution_entitlement' if distribution else 'stock_merger_entitlement']
            if distribution:
                assert receipt['parent_retained'] and receipt['parent_quantity_after']==quantity
            else:
                assert action['kind']=='merger';held[symbol]=0.
            check('stock_cil_whole_child',receipt['whole_child_quantity'],whole)
            check('stock_cil_fraction',receipt['fractional_share_equivalent'],float(fraction))
            check('stock_cil_proxy_open',receipt['proxy_open_price'],opening)
            mark=float(fraction)*opening if cfg['us_unknown_cash_claim_value']=='gross' else 0.
            check('stock_cil_scenario_mark',receipt['scenario_mark'],mark)
            assert receipt['payment_date'] is None and receipt['actual_cash_amount'] is None and receipt['spendable_cash']==0
            if whole:
                held[child]+=whole;pending_children[child]=dict(date=day,quantity=whole)
            if fraction:
                claim(mark,None,symbol,'stock_distribution_cil_unknown' if distribution else 'stock_merger_cil_unknown',cash_entitlement_id=action['cash_entitlement_id'])
            metrics['held_stock_distribution' if distribution else 'held_stock_merger_cil']+=1
            return
        assert action['kind'] in {'merger','distribution'}, 'Unexpected held action type'
        if action['kind']=='merger': held[symbol]=0.
        if action.get('child'):
            child=action['child'];quantity_child=quantity*float(action['ratio'])
            assert float(quantity_child).is_integer()
            held[child]+=quantity_child;pending_children[child]=dict(date=day,quantity=quantity_child)
            if action.get('us_sourced_stock_successor_contract'):
                receipt=action['stock_successor_entitlement']
                assert receipt['spendable_cash']==0. and receipt['parent_quantity']==quantity
        if float(action.get('amount',0.)):
            claim(quantity*float(action['amount']),action.get('pay_date'),symbol,action['kind'],legacy_mark=True)
        metrics['held_other_supported_action']+=1

    def transact(fill, terminal=False):
        nonlocal cash, fees, slippage, notional
        symbol=fill['symbol'];qty=float(fill['signed_quantity'])
        assert qty!=0 and qty.is_integer(), (day,symbol,'whole shares')
        action_fill=fill['reason']=='modeled_delivered_share_sale'
        delivery=pending_children.get(symbol)
        if delivery and day>delivery['date'] and qty<0 and abs(qty)<=delivery['quantity']+1e-8:
            action_fill=True;delivery['quantity']-=abs(qty)
        if not terminal and not action_fill:
            assert day in cfg['rebalance_mask'],(day,symbol,'outside declared monthly execution')
            assert protocol['budget_by_execution'][day][0]<day
        if action_fill:
            assert delivery and day>delivery['date']
            metrics['delivered_share_sale_fills']+=1
        if terminal: assert pd.Timestamp(day)==equity.index[-1]
        raw=quote(symbol,day,'close' if terminal else 'open')
        price=raw*(1+math.copysign(cfg['slippage_us'],qty))
        value=qty*fill['execution_price'];fee=max(abs(value)*cfg['us_commission'],cfg['us_minimum_fee'])
        check('fill_price',fill['execution_price'],price)
        check('fill_fee',fill['fee'],fee)
        check('fill_notional',fill['notional'],abs(value))
        check('fill_unlevered_margin',fill['margin'],abs(value))
        if qty>0:
            assert cash-unavailable(day)+TOL>=value+fee,(day,symbol,'native settled cash overspend')
            cash-=value+fee
        else:
            assert held[symbol]+qty>=-TOL,(day,symbol,'short/oversold actual custody')
            claim(-value-fee,due(day),symbol,'sale')
            metrics['T_plus_2' if day<'2024-05-28' else 'T_plus_1']+=1
        held[symbol]+=qty;assert held[symbol]>=-TOL
        fees+=fee;slippage+=abs(qty)*abs(fill['execution_price']-raw);notional+=abs(value)
        metrics['fill_'+fill['action']]+=1

    for timestamp, nav in equity.iterrows():
        day=str(timestamp.date())
        for action in actions[day]:
            if action.get('successor_processing_phase')!='close': apply_action(action)
        intraday=[f for f in by_day[day] if f['reason']!='end_of_backtest']
        terminal=[f for f in by_day[day] if f['reason']=='end_of_backtest']
        for fill in intraday: transact(fill)
        for action in actions[day]:
            if action.get('successor_processing_phase')=='close': apply_action(action)
        # The native cash journal is written before terminal liquidation.
        journal=cash_journal[day]
        check('cash_capital',journal['capital_including_claims'],cash)
        check('unavailable_claims',journal['unavailable_claims'],unavailable(day))
        check('settled_cash',journal['available_cash'],cash-unavailable(day))
        assert journal['available_cash']>=-TOL
        for fill in terminal: transact(fill,terminal=True)
        marks={symbol:qty*quote(symbol,day,'close') for symbol,qty in held.items() if qty>1e-8}
        check('native_NAV',cash+sum(marks.values()),nav.equity)
        observed=positions.loc[timestamp]
        expected=np.array([marks.get(s,0.)/nav.equity for s in positions.columns])
        max_errors['position_weights']=max(max_errors['position_weights'],float(np.max(abs(observed.to_numpy()-expected))))
        assert max_errors['position_weights']<1e-10
        exposure=sum(marks.values())/nav.equity;gross.append(exposure)
        assert exposure<=1.+1e-9
    assert all(abs(qty)<1e-7 for qty in held.values())
    assert receivable_cursor==len(receivables), 'Every native receivable must reconcile to an actual fill/action'
    values=np.r_[cfg['initial_cash'],equity.equity.to_numpy()]
    metrics_native=pd.read_csv(art/'metrics.csv').iloc[0]
    cagr=(values[-1]/values[0])**(365.25/(equity.index[-1]-equity.index[0]).days)-1
    dd=float((values/np.maximum.accumulate(values)-1).min())
    close(cagr,row['calendar_cagr'],'native calendar CAGR readback')
    close(dd,row['max_drawdown'],'native drawdown readback')
    close(metrics_native.final_value,values[-1],'native final value')
    close(metrics_native.total_return,values[-1]/values[0]-1,'native total return')
    close(benches[0]['max_drawdown'],dd,'actual SQLite drawdown')
    return dict(case=row['key'],run_dir=str(run),complete=True,native_state=state,
        actual_initial_benches=1,equity_rows=len(equity),cash_journal_rows=len(cash_journal),
        actual_fill_count=len(fills),native_sale_and_claim_receivables_checked=len(receivables),
        actual_fees=fees,actual_same_fills_modeled_slippage=slippage,actual_two_sided_notional=notional,
        final_native_equity=float(values[-1]),calendar_cagr=float(cagr),max_drawdown=dd,
        maximum_native_gross_exposure=max(gross),average_native_gross_exposure=float(np.mean(gross)),
        max_errors=dict(max_errors),actual_event_counts=dict(metrics),actual_held_actions=held_events,
        unsettled_or_unpaid_terminal_claims=unavailable(str(equity.index[-1].date())),
        rights_or_unknown_realization_retained=bool(metrics['held_contingent_merger'] or metrics['held_stock_merger_cil'] or metrics['held_stock_distribution']),
        no_desired_target_or_strategy_import=True,no_alternative_account_or_returns=True,
        actual_artifact_sha256={name:sha(art/name) for name in ['equity.csv','positions.csv','fills.jsonl','cash_account_journal.json','cash_receivables.json','corporate_action_journal.json']})


def main():
    previous=read(REPORT) if REPORT.exists() else {}
    attempts=list(previous.get('attempts',[]));audits=[]
    attempt=dict(started_at=datetime.now(timezone.utc).isoformat(),script_sha256=sha(__file__))
    try:
        result=read(HERE/'native_results.json');protocol=read(HERE/'protocol.json')
        assert result['status']=='four_attempts_terminal' and result['attempts']==4
        rows=result['accounts'];assert len(rows)==4
        assert {r['key'] for r in rows}=={p+'_'+c for p in protocol['policies'] for c in protocol['costs']}
        frozen=read(HERE/'implementation_freeze.json')
        for path,digest in frozen['owners'].items(): assert sha(path)==digest,path
        dbpath=HERE/'runtime/accounts/strategy_store.db'
        with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            for row in rows: audits.append(audit_account(row,protocol,db))
        for path,digest in frozen['owners'].items(): assert sha(path)==digest,path
        attempt.update(status='passed',finished_at=datetime.now(timezone.utc).isoformat())
        attempts.append(attempt)
        output=dict(status='passed' if all(a['complete'] for a in audits) else 'audited_with_UNKNOWN_accounts',
            actual_accounts_audited=len(audits),complete_accounts=sum(a['complete'] for a in audits),
            actual_initial_benches=sum(a['actual_initial_benches'] for a in audits),
            total_native_NAV_rows_checked=sum(a.get('equity_rows',0) for a in audits),
            audits=audits,attempts=attempts,no_strategy_or_owner_or_config_or_input_mutation=True,
            method='Actual native fills/actions/receivables/marks reconciliation only;selector targets audited separately')
        dump_report(output)
        print('ANTICOR_INDEPENDENT_CASH_AUDIT_PASS',output['complete_accounts'],'complete accounts',output['total_native_NAV_rows_checked'],'native NAV rows')
    except Exception:
        attempt.update(status='failed',finished_at=datetime.now(timezone.utc).isoformat(),traceback=traceback.format_exc())
        attempts.append(attempt)
        dump_report(dict(status='failed',attempts=attempts,partial_completed_audits=audits,
                         no_strategy_or_owner_or_config_or_input_mutation=True))
        raise


if __name__=='__main__':
    main()
