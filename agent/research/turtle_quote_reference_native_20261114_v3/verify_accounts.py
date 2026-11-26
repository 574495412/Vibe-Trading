"""Independent reconciliation of actual native money and funded unit journals."""
from pathlib import Path
from collections import defaultdict,Counter
from decimal import Decimal
from bisect import bisect_right
from copy import deepcopy
from math import floor,isfinite,fsum
import gzip,hashlib,json,sqlite3
import numpy as np
import pandas as pd
import yaml

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def near(a,b,tol=1e-7):
    assert isfinite(float(a))and isfinite(float(b))and abs(float(a)-float(b))<tol,(a,b)

def array_records(path):
    """Bounded-memory traversal of the owning native gzip JSON array."""
    opener=gzip.open if path.suffix=='.gz'else open
    with opener(path,'rt',encoding='utf-8')as stream:
        decoder=json.JSONDecoder();buffer='';position=0;started=False;eof=False
        while True:
            while position<len(buffer)and buffer[position]in' \r\n\t,':position+=1
            if position==len(buffer):
                chunk=stream.read(1024*1024)
                if not chunk:raise AssertionError('Truncated native journal')
                buffer=chunk;position=0;continue
            if not started:
                assert buffer[position]=='[';position+=1;started=True;continue
            if buffer[position]==']':return
            try:value,end=decoder.raw_decode(buffer,position)
            except json.JSONDecodeError:
                chunk=stream.read(1024*1024);assert chunk,'Truncated native record'
                buffer=buffer[position:]+chunk;position=0;assert len(buffer)<32*1024*1024;continue
            position=end;yield value
            if position>1024*1024:buffer=buffer[position:];position=0

def money_audit(run,cfg,frames):
    art=run/'artifacts';fills=[json.loads(x)for x in(art/'fills.jsonl').read_text().splitlines()];actions=read(art/'corporate_action_journal.json');cash_rows=read(art/'cash_account_journal.json');equity=panel(art/'equity.csv')
    byday=defaultdict(list);events=defaultdict(list)
    for i,f in enumerate(fills):byday[f['timestamp'][:10]].append((i,f))
    for e in actions:events[e['processed_session']].append(e)
    calendar=cfg['us_settlement_dates'];cash=float(cfg['initial_cash']);held=defaultdict(float);claims=[];cash_errors=[];nav_errors=[];available_before={};ids=set();max_gross=0.
    cash_map={r['date']:r for r in cash_rows}
    def locked(day):return fsum(r['amount']for r in claims if r['date']is None or r['date']>=day)
    def apply_fill(index,f,day):
        nonlocal cash
        quantity=f['signed_quantity'];price=f['execution_price'];fee=f['fee'];assert quantity!=0 and abs(quantity).is_integer()and price>0
        near(fee,max(abs(quantity)*price*cfg['us_commission'],cfg['us_minimum_fee']),1e-9)
        available_before[index]=cash-locked(day)
        if quantity>0:assert quantity*price+fee<=available_before[index]+1e-7
        else:assert -quantity<=held[f['symbol']]+1e-8
        cash-=quantity*price+fee;held[f['symbol']]+=quantity
        assert held[f['symbol']]>=0
        if quantity<0:
            lag=2 if day<'2024-05-28'else 1;due=calendar[bisect_right(calendar,day)+lag-1]
            claims.append(dict(date=due,amount=-quantity*price-fee,symbol=f['symbol'],kind='sale'))
    for stamp,row in equity.iterrows():
        day=str(stamp.date())
        for e in events[day]:
            assert e['kind']=='merger'and e.get('us_known_cash_merger_contract')is True
            configured=next(r for r in cfg['us_corporate_actions']if r.get('cash_entitlement_id')==e['cash_entitlement_id'])
            for k,value in configured.items():assert e[k]==value
            claim=e['known_cash_entitlement'];quantity=held[e['symbol']]
            assert quantity==e['held_size']==claim['parent_quantity']and quantity>0
            assert claim['cash_entitlement_id']not in ids;ids.add(claim['cash_entitlement_id'])
            amount=quantity*e['amount'];near(amount,claim['principal_amount']);assert claim['spendable_cash']==0. and not claim['payment_verified']and claim['payment_date']is None
            held[e['symbol']]=0.;cash+=amount;claims.append(dict(date=None,amount=amount,symbol=e['symbol'],kind='known_merger_cash',cash_entitlement_id=e['cash_entitlement_id']))
        ordinary=[x for x in byday[day]if x[1]['reason']!='end_of_backtest'];terminal=[x for x in byday[day]if x[1]['reason']=='end_of_backtest']
        for index,f in ordinary:apply_fill(index,f,day)
        recorded=cash_map[day];differences=[abs(cash-recorded['capital_including_claims']),abs(cash-locked(day)-recorded['available_cash']),abs(locked(day)-recorded['unavailable_claims'])]
        assert max(differences)<1e-7;cash_errors+=differences
        for index,f in terminal:
            assert day==cfg['end_date'];apply_fill(index,f,day)
        gross=fsum(q*float(frames[s].loc[stamp,'close'])for s,q in held.items()if q)
        expected=cash+gross;near(expected,row['equity']);nav_errors.append(abs(expected-row['equity']));assert expected>0
        max_gross=max(max_gross,gross/expected);assert gross/expected<=1+1e-9
    assert all(q==0 for q in held.values())
    actual_claims=read(art/'cash_receivables.json');assert len(actual_claims)==len(claims)
    for a,b in zip(actual_claims,claims,strict=True):
        for k in ['date','symbol','kind']:assert a[k]==b[k]
        near(a['amount'],b['amount'])
    return dict(cash_rows=len(cash_rows),NAV_rows=len(equity),actual_fills=len(fills),native_action_rows=len(actions),maximum_cash_error=max(cash_errors),maximum_NAV_error=max(nav_errors),maximum_close_gross_exposure=max_gross,total_actual_fill_fees=fsum(f['fee']for f in fills)),fills,available_before

def units_audit(run,cfg,frames,fills,available):
    art=run/'artifacts';path=art/'cash_day_orders.json.gz';path=path if path.exists()else art/'cash_day_orders.json'
    books={};changed={};orders={};exits={};matched=set();counts=Counter();limits=cfg.get('us_cash_unit_limits')
    def group_limits():
        if not limits:return
        assert sum(len(b['units'])for b in books.values())<=limits['direction']
        close=Counter();loose=Counter()
        for s,b in books.items():
            n=len(b['units']);assert n<=limits['market'];close[limits['groups'][s]['close']]+=n;loose[limits['groups'][s]['loose']]+=n
        assert max(close.values(),default=0)<=limits['close']and max(loose.values(),default=0)<=limits['loose']
    for r in array_records(path):
        event=r['event'];day=r['date'];counts[event]+=1
        if event=='unit_plan':
            assert set(r['positions'])==set(books)
            for s,p in r['positions'].items():assert p['campaign']['units']==books[s]['units']
            orders={o['id']:o for o in r['orders']};exits={o['symbol']:o for o in r['orders']if o['kind']=='unit_exit'}
            if not r['bootstrap']:
                expected=float(panel(art/'equity.csv').loc[pd.Timestamp(day),'equity'])
                near(r['equity'],expected)
            if cfg.get('research_quote_profile'):
                ranked=[]
                for o in r['orders']:
                    assert o['observed_at'][:10]==day
                    bar=frames[o['symbol']].loc[pd.Timestamp(day)]
                    if o['kind']=='unit_exit':near(o['price'],bar['turtle_exit'],1e-10);continue
                    n=o['metadata']['weekly_N'];near(n,bar['turtle_weekly_N'],1e-10)
                    assert o['quantity']==floor(.01*o['metadata']['notional']/n)
                    near(o['step_distance'],.5*n,1e-10);near(o['protective_distance'],2*n,1e-10);near(o['stop_raise_distance'],.5*n,1e-10)
                    expected=books[o['symbol']]['last_fill']+.5*n if o['symbol']in books else bar['turtle_entry'];near(o['price'],expected,1e-10)
                    ranked.append((float(bar['turtle_strength']),o['symbol']))
                assert ranked==sorted(ranked,key=lambda x:(-x[0],x[1]))
        elif event=='unit_add':
            index=r['fill_index'];assert index not in matched;matched.add(index);f=fills[index];symbol=r['symbol'];unit=r['unit'];identifier=unit['id'].rsplit(':',1)[0];o=orders[identifier]
            assert o['observed_at'][:10]<day and f['symbol']==symbol and f['signed_quantity']>0
            bar=frames[symbol].loc[pd.Timestamp(day)];book=books.get(symbol);trigger=book['last_fill']+o['step_distance']if book else o['price']
            assert bar.high>=trigger;expected=max(float(bar.open),trigger)*(1+cfg['slippage_us']);near(f['execution_price'],expected)
            quantity=f['signed_quantity'];assert 0<quantity<=o['quantity']
            price=f['execution_price'];maximum=max(0,min(o['quantity'],floor(available[index]/(price*(1+cfg['us_commission']))+1e-10),floor((available[index]-cfg['us_minimum_fee'])/price+1e-10)))
            assert quantity==maximum,(symbol,day,quantity,maximum)
            if book is None:book=dict(units=[],last_fill=price,added=0);books[symbol]=book
            for old in book['units']:old['stop']+=o['stop_raise_distance'];changed[old['id']]=day
            book['added']+=1;assert unit['id']==identifier+':'+str(book['added'])
            expected_unit=dict(id=unit['id'],quantity=int(quantity),entry_price=price,entry_time=f['timestamp'],stop=price-o['protective_distance'])
            assert expected_unit==unit;book['units'].append(expected_unit);changed[unit['id']]=day;book['last_fill']=price
            assert book['units']==r['units_after'];group_limits()
        elif event=='unit_sell':
            assert r['fill_count']==1;index=r['first_fill_index'];assert index not in matched;matched.add(index);f=fills[index];symbol=r['symbol'];book=books[symbol];byid={u['id']:u for u in book['units']};units=[byid[u['id']]for u in r['units']]
            assert units==r['units']and -f['signed_quantity']==sum(u['quantity']for u in units)
            bar=frames[symbol].loc[pd.Timestamp(day)];channel=exits.get(symbol,{}).get('price',0.)
            for u in units:
                level=max(u['stop'],channel);assert bar.low<=level
                raw=float(bar.open)if changed[u['id']]<day and bar.open<=level else level
                near(raw,r['raw_fill_price']);near(f['execution_price'],raw*(1-cfg['slippage_us']))
            closed={u['id']for u in units};book['units']=[u for u in book['units']if u['id']not in closed]
            if not book['units']:books.pop(symbol)
        elif event=='unit_known_cash_merger_retirement':
            book=books.pop(r['symbol']);assert book['units']==r['units']
            claim=r['native_claim'];assert sum(u['quantity']for u in book['units'])==claim['parent_quantity']
            assert claim['spendable_cash']==0. and not claim['payment_verified']
        elif event=='unit_native_close':
            index=r['fill_count']-1;assert index not in matched;matched.add(index);f=fills[index];book=books.pop(r['symbol'])
            assert r['reason']=='end_of_backtest'and f['reason']=='end_of_backtest'and book['units']==r['units']
            assert -f['signed_quantity']==sum(u['quantity']for u in book['units'])
            near(f['execution_price'],float(frames[r['symbol']].loc[pd.Timestamp(day),'close'])*(1-cfg['slippage_us']))
        elif event not in ('unit_resolve','unit_cancel'):raise AssertionError(('Uncovered observed unit event',event))
    assert not books and matched==set(range(len(fills)))
    return dict(actual_fills_matched=len(matched),actual_journal_events=dict(counts),risk_limits_checked_on_every_funded_add=True)

def main():
    assert not(HERE/'independent_account_verification.json').exists()
    frozen=read(HERE/'execution_freeze_v2.json');hashes={**frozen['owner_hashes'],**read(HERE/'runtime/execution_input_hashes.json')}
    for p,h in hashes.items():assert sha(p)==h,p
    rows=read(HERE/'runtime/accounts.json');output=[]
    with sqlite3.connect((HERE/'runtime/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        for r in rows:
            run=Path(r['run_dir']);cfg=read(run/'config.json');receipt=read(run/'backtest_tool_receipt.json');state=read(run/'state.json')['status']
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(r['artifact_id'],)).fetchone()[0]=='disabled'
            benches=db.execute('SELECT bench_type,run_dir FROM bench_history WHERE artifact_id=?',(r['artifact_id'],)).fetchall()
            if r['status']!='ok':
                assert r['source_strategy']and state=='failed'and not benches and receipt['bench_record']['status']=='skipped'
                assert 'UNKNOWN_NATIVE_UNIT_CASH_MERGER_ACTION:WBA.US:2025-08-28'in receipt.get('stderr','')+receipt.get('stdout','')
                output.append(dict(key=r['key'],state='failed',actual_benches=0,CAGR=None,max_drawdown=None,return_evidence='UNKNOWN'));continue
            assert state=='success'and receipt['bench_record']['status']=='recorded'and benches==[('initial',str(run))]
            if r['technical_fixture']or r['source_strategy']:
                sources=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources'];frames={s['symbol']:panel(s['path'])for s in sources}
                money,fills,available=money_audit(run,cfg,frames);units=units_audit(run,cfg,frames,fills,available)
                item=dict(key=r['key'],state=state,actual_benches=1,money=money,units=units,source_target_eligible=False)
            else:
                art=run/'artifacts';prior=Path(r['prior_run']);assert all(sha(art/f)==sha(prior/'artifacts'/f)for f in r['exact_financial_files']);item=dict(key=r['key'],state=state,actual_benches=1,byte_exact_financial_files=r['exact_financial_files'])
            if not r['technical_fixture']:
                nav=panel(run/'artifacts/equity.csv').equity.to_numpy();cagr=float((nav[-1]/10000)**(365.25/(pd.Timestamp('2026-09-30')-pd.Timestamp('2023-04-03')).days)-1);dd=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min());near(cagr,r['calendar_cagr'],1e-12);near(dd,r['max_drawdown'],1e-12);item.update(calendar_CAGR=cagr,max_drawdown=dd)
            output.append(item);print('AUDITED',r['key'],flush=True)
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==5
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==6
    for p,h in hashes.items():assert sha(p)==h,p
    result=dict(status='verified',actual_predeclared_attempts=6,actual_complete_native_accounts=5,actual_initial_benches=5,source_standard_model_rejected=True,source_stress_return='UNKNOWN',conditional_source_target_eligible=False,cases=output,goal_complete=False)
    (HERE/'independent_account_verification.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print('ALL_ACTUAL_ACCOUNTS_VERIFIED',flush=True)

if __name__=='__main__':main()
