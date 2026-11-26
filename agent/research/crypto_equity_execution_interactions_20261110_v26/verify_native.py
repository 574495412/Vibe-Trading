"""Reconcile actual native fills with frozen source marks/cash/NAV, never generate trades."""
from collections import defaultdict
import json
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from common import HERE,read,save,sha
from target_audit import audit_targets
from retry_audit import audit_retry
from campaign_audit import audit_campaign


def source_mark(event,day,quotes):
    """Independent direct source-clock arithmetic, not the native valuation function."""
    assert day>=event['date'] and event['announcement_date']<event['date']
    known=bool(event['pay_date'] and event['pay_notice_date']<day)
    fixed=event['declared_currency']=='HKD'; converted=event.get('conversion_known_date','9999')<day
    if fixed: gross=event['declared_amount']; phase='declared_hkd'
    elif converted: gross=event['final_hkd_amount']; phase='final_conversion'
    else:
        available=[q for q in quotes if q['currency']==event['declared_currency'] and q['known_date']<day]
        assert available,('no available FX',event['dividend_id'],day)
        q=max(available,key=lambda q:q['date']); assert (pd.Timestamp(day)-pd.Timestamp(q['date'])).days<=14
        gross=event['declared_amount']*q['hkd_per_unit']; phase='observed_fx_estimate'
    return gross*(1-event['withholding_rate']),bool(known and (fixed or converted) and day>event['pay_date']),phase


def audit(row,case,db):
    run=Path(row['run_dir']); cfg=read(run/'config.json'); a=run/'artifacts'; receipt=read(run/'backtest_tool_receipt.json')
    history=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchall()
    assert db.execute('select status from artifacts where id=?',[row['artifact_id']]).fetchone()['status']=='disabled'
    provenance=read(run/'research_provenance.json')
    for file,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]: assert sha(run/file)==provenance[key]
    for file,d in provenance['input_hashes'].items(): assert sha(file)==d,file
    if row['status']!='ok':
        assert read(run/'state.json')['status'] in ['failed','failure'] and not history and receipt['bench_record']['status']=='skipped'
        text=receipt.get('stdout','')+receipt.get('stderr',''); errors=[line for line in text.splitlines() if line.startswith(('ValueError:','RuntimeError:'))]
        return {**row,'complete':False,'return_evidence':'UNKNOWN','failure_reason':errors[-1] if errors else text[-1200:]}
    assert read(run/'state.json')['status']=='success' and receipt['bench_record']['status']=='recorded' and len(history)==1
    assert history[0]['run_dir']==str(run) and history[0]['bench_type']=='initial' and row['bench_rows']==row['detail_bench_rows']==1
    nav=pd.read_csv(a/'equity.csv',index_col=0,parse_dates=True); targets=pd.read_csv(a/'target_positions.csv',index_col=0,parse_dates=True)
    metrics=pd.read_csv(a/'metrics.csv').iloc[0]; data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in case['bridge']['sources']}
    target=audit_targets(row,run,cfg,data,targets)
    retry=audit_retry({**row,'retry_mode':'settlement'},run,cfg,read(a/'cash_rebalance_retry.json'),{})
    fills=[json.loads(line) for line in (a/'fills.jsonl').read_text().splitlines()]; by_day=defaultdict(list)
    for fill in fills: by_day[fill['timestamp'][:10]].append(fill)
    actual_marks={(r['dividend_id'],r['date']):r for r in read(a/'timed_dividend_journal.json')}
    assert len(actual_marks)==len(read(a/'timed_dividend_journal.json'))
    actions=defaultdict(list)
    for action in read(a/'corporate_action_journal.json'): actions[action['processed_session']].append(action)
    cash_journal={r['date']:r for r in read(a/'cash_account_journal.json')}
    events=sorted(cfg['hk_corporate_actions'],key=lambda e:(e['date'],e['symbol'])); cursor=0
    quotes=cfg['hk_dividend_fx_observations']; settlement=pd.to_datetime(cfg['hk_settlement_dates'])
    held=defaultdict(float); cash=float(cfg['initial_cash']); claims={}; sales=[]; observed_marks=set(); nav_errors=[]; cash_errors=[]; fees=0.; mark_count=0; action_count=0; expected_entitlements={}; daily=[]
    def locked(day): return sum(c['value'] for c in claims.values() if not c['released'])+sum(amount for pay,amount in sales if day<=pay)
    def update(identity,day):
        nonlocal cash,mark_count
        claim=claims[identity]; e=claim['event']; unit,released,phase=source_mark(e,day,quotes)
        amount=claim['quantity']*unit; delta=amount-claim['value']; native=actual_marks[identity,day]
        assert native['quantity']==claim['quantity'] and native['released']==released and native['phase']==phase
        assert abs(native['net_hkd_per_share']-unit)<1e-10 and abs(native['amount_hkd']-amount)<1e-7 and abs(native['capital_delta_hkd']-delta)<1e-7
        if phase=='observed_fx_estimate': assert native['fx_known_date']<day
        if phase=='final_conversion': assert native['conversion_known_date']<day
        observed_marks.add((identity,day)); mark_count+=1; cash+=delta; claim.update(value=amount,released=released)
    for stamp,snapshot in nav.iterrows():
        day=str(stamp.date())
        for identity,c in list(claims.items()):
            if not c['released']: update(identity,day)
        due=[]
        while cursor<len(events) and events[cursor]['date']<=day:
            e=events[cursor]; cursor+=1; quantity=held[e['symbol']]
            if quantity<=1e-9: continue
            assert e['kind']=='dividend',('unresolved held action escaped native failure',e)
            identity=e['dividend_id']; assert identity not in claims
            expected_entitlements[identity]=quantity; claims[identity]={'event':e,'quantity':quantity,'value':0.,'released':False}
            update(identity,day); due.append(identity)
        native_action_ids=[]
        for action in actions[day]:
            assert action['kind']=='dividend' and action['held_size']==held[action['symbol']] and action['dividend_entitled_size']==held[action['symbol']]
            native_action_ids.append(action['dividend_id']); action_count+=1
        assert sorted(due)==sorted(native_action_ids)
        used=defaultdict(float); terminal_seen=False
        for fill in by_day[day]:
            symbol,q=fill['symbol'],fill['signed_quantity']; terminal=fill['reason']=='end_of_backtest'
            if terminal and not terminal_seen:
                cash_errors += [abs(cash-cash_journal[day]['capital_including_claims']),abs(cash-locked(day)-cash_journal[day]['available_cash'])]; terminal_seen=True
            lot=cfg['hk_lot_sizes'][symbol]; assert abs(q/lot-round(q/lot))<1e-8
            raw=data[symbol]; i=raw.index.get_loc(stamp); assert i>0
            reference=float(raw.loc[stamp,'close' if terminal else 'open']); price=reference*(1+np.sign(q)*cfg['slippage_hk'])
            fee=max(abs(q)*price*cfg['hk_all_in_fee_bps']/10000,cfg['hk_minimum_fee'])
            assert abs(price-fill['execution_price'])<1e-8 and abs(fee-fill['fee'])<1e-7 and abs(abs(q)*price-fill['notional'])<1e-6
            used[symbol]+=abs(q); assert used[symbol]<=raw.iloc[i-1].volume*.001+1e-7
            if q>0: assert cash-locked(day)+1e-6>=q*price+fee
            else:
                assert held[symbol]+q>=-1e-8
                pay=str(settlement[settlement>stamp][1].date()); sales.append((pay,-q*price-fee))
            cash-=q*price+fee; held[symbol]+=q; fees+=fee
        marked=sum(q*float(data[s].loc[stamp,'close']) for s,q in held.items() if q>1e-8)
        nav_errors.append(abs(cash+marked-snapshot.equity))
        if not terminal_seen: cash_errors += [abs(cash-cash_journal[day]['capital_including_claims']),abs(cash-locked(day)-cash_journal[day]['available_cash'])]
        daily.append({'date':day,'native_equity':snapshot.equity,'actual_fill_source_reconciled_equity':cash+marked,'capital_including_claims':cash,'locked_dividends':sum(c['value'] for c in claims.values() if not c['released']),'locked_sales':sum(v for d,v in sales if day<=d)})
    assert observed_marks==set(actual_marks) and max(nav_errors)<1e-5 and max(cash_errors)<1e-5
    assert all(abs(q)<1e-8 for q in held.values())
    native_claims=read(a/'timed_dividend_claims.json')
    assert {c['dividend_id']:c['quantity'] for c in native_claims}==expected_entitlements
    path=np.r_[cfg['initial_cash'],nav.equity.to_numpy()]; returns=path[1:]/path[:-1]-1
    total=path[-1]/path[0]-1; dd=float((path/np.maximum.accumulate(path)-1).min()); sharpe=float(returns.mean()/(returns.std(ddof=1)+1e-10)*np.sqrt(252)); annual=(1+total)**(252/len(nav))-1
    for name,value in {'final_value':path[-1],'total_return':total,'max_drawdown':dd,'annual_return':annual,'sharpe':sharpe}.items():
        assert abs(metrics[name]-value)<2e-6,(row['key'],name,metrics[name],value)
        if name in history[0].keys(): assert abs(history[0][name]-value)<2e-6
    trades=pd.read_csv(a/'trades.csv'); closed=trades.loc[trades.event.eq('exit')]
    assert len(closed)==metrics.trade_count and abs(closed.commission.sum()-fees)<1e-6
    assert abs(closed.net_pnl.sum()-metrics.net_closed_trade_pnl)<1e-7 and abs(closed.net_pnl.gt(0).mean()-metrics.net_win_rate)<1e-10
    months=[]
    for month,group in nav.groupby(nav.index.to_period('M')):
        earlier=nav.loc[nav.index<group.index[0]]; seed=earlier.equity.iloc[-1] if len(earlier) else cfg['initial_cash']
        months.append({'month':str(month),'return':float(group.equity.iloc[-1]/seed-1)})
    result={**row,'complete':True,'final_value':float(path[-1]),'absolute_profit':float(path[-1]-path[0]),'total_return':float(total),
        'calendar_cagr':float((1+total)**(365.25/(nav.index[-1]-nav.index[0]).days)-1),'max_drawdown':dd,'sharpe':sharpe,
        'equity_rows':len(nav),'actual_fills':len(fills),'fees':fees,'held_dividend_events':action_count,'source_reconciled_marks':mark_count,
        'max_NAV_error':max(nav_errors),'max_cash_error':max(cash_errors),'target_audit':target,'retry_audit':retry,
        'monthly_nav_win':{'months':months,'winning_months':sum(m['return']>0 for m in months),'all_months':len(months),'win_rate':sum(m['return']>0 for m in months)/len(months)}}
    result['campaign_audit']=audit_campaign(row,result)
    assert result['campaign_audit']['independent_check']=='PASS'
    dividends=sum(c['value'] for c in claims.values()); assert abs(result['absolute_profit']-metrics.net_closed_trade_pnl-dividends)<1e-6
    result.update(dividend_cash_and_claim_value=dividends,dividend_attribution_scope='Included in NAV; excluded from native trading campaign win rate')
    save(run/'source_cash_reconciliation.json',{'summary':{k:result[k] for k in ['key','equity_rows','actual_fills','source_reconciled_marks','max_NAV_error','max_cash_error','dividend_cash_and_claim_value']},'native_engine_owns_every_trade':True,'not_an_independent_strategy_simulator':True,'daily_rows':daily})
    return result


def main():
    p=read(HERE/'protocol.json'); rows=read(HERE/'results.json')['accounts']; cases={c['key']:c for c in p['cases']}
    assert len(rows)==len(cases)==p['expected_native_runs']==26
    db=sqlite3.connect(HERE/'runtime/accounts_v1/strategy_store.db'); db.row_factory=sqlite3.Row
    results=[]
    for row in rows:
        result=audit(row,cases[row['key']],db); results.append(result)
        save(HERE/'verified_accounts.json',results)
        print('VERIFIED',row['key'],result['complete'],result.get('calendar_cagr'),flush=True)
    by={r['key']:r for r in results}; parity=[]
    for row in results:
        if 'control_for' not in row: continue
        base=by.get(row['control_for']) or next(r for r in p['corrected_parent_accounts'] if r['key']==row['control_for'])
        if row['complete'] and base['complete']:
            matched={file:sha(Path(row['run_dir'])/'artifacts'/file)==sha(Path(base['run_dir'])/'artifacts'/file) for file in p['financial_parity_files']}
            assert all(matched.values()); parity.append({'key':row['key'],'control_for':row['control_for'],'identical_financial_files':matched})
    for file,d in {**p['source_hashes'],**p['input_hashes'],**p['protected_hashes']}.items(): assert sha(file)==d,file
    save(HERE/'native_validation.json',{'attempts':len(rows),'successes':sum(r['complete'] for r in results),'unknown':sum(not r['complete'] for r in results),
        'SQLite_bench_rows':db.execute('select count(*) from bench_history').fetchone()[0],'all_artifacts_disabled':db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0,
        'NAV_rows':sum(r.get('equity_rows',0) for r in results),'actual_fills':sum(r.get('actual_fills',0) for r in results),
        'source_clock_marks':sum(r.get('source_reconciled_marks',0) for r in results),'max_NAV_error':max(r.get('max_NAV_error',0) for r in results),
        'max_cash_error':max(r.get('max_cash_error',0) for r in results),'financial_replication_controls':parity,'new_independent_return_validation':False})
    print('VALIDATED',len(results),'native attempts',flush=True)

if __name__=='__main__': main()
