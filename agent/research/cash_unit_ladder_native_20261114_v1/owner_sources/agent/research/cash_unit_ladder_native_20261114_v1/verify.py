"""Read actual state,bench rows and funded fills;no independent primary engine."""
from pathlib import Path
from math import fsum
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
from copy import deepcopy

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def verify_units(journal,fills,frames,cfg):
    """Reconstruct protection/identity from actual native fills,not helper calls."""
    orders={};books={};matched=set();added=sold=plans=0;maximum_error=0.
    for row in journal:
        if row['event']=='unit_plan':
            plans+=1;assert set(row['positions'])==set(books)
            for symbol,position in row['positions'].items():
                assert position['size']==sum(u['quantity']for u in books[symbol]['units'])
                assert position['campaign']['units']==books[symbol]['units']
            for order in row['orders']:
                assert order['observed_at'][:10]==row['date'];orders[order['id']]=order
        elif row['event']=='unit_add':
            index=row['fill_index'];assert index not in matched;matched.add(index);fill=fills[index]
            identifier=row['unit']['id'].rsplit(':',1)[0];order=orders[identifier]
            assert pd.Timestamp(order['observed_at']).date()<pd.Timestamp(fill['timestamp']).date()
            symbol=row['symbol'];bar=frames[symbol].loc[pd.Timestamp(fill['timestamp']).normalize()];book=books.get(symbol)
            trigger=book['last_fill']+order['step_distance']if book else order['price']
            assert bar.high>=trigger
            expected=max(bar.open,trigger)*(1+cfg['slippage_us'])
            error=abs(expected-fill['execution_price']);assert error<1e-12;maximum_error=max(maximum_error,error)
            assert fill['action']==('increase'if book else'open')and fill['signed_quantity']<=order['quantity']
            assert fill['symbol']==symbol and fill['signed_quantity']>0
            if book is None:book=dict(last_fill=expected,units=[]);books[symbol]=book
            for unit in book['units']:unit['stop']+=order['stop_raise_distance']
            unit=dict(id=row['unit']['id'],quantity=int(fill['signed_quantity']),entry_price=expected,entry_time=fill['timestamp'],stop=expected-order['protective_distance'])
            assert unit==row['unit'];book['units'].append(unit);book['last_fill']=expected
            assert book['units']==row['units_after'];added+=1
        elif row['event']=='unit_sell':
            assert row['fill_count']==1;index=row['first_fill_index'];assert index not in matched;matched.add(index);fill=fills[index]
            symbol=row['symbol'];book=books[symbol];byid={u['id']:u for u in book['units']}
            units=[byid[u['id']]for u in row['units']];assert units==row['units']
            assert -fill['signed_quantity']==sum(u['quantity']for u in units)
            bar=frames[symbol].loc[pd.Timestamp(fill['timestamp']).normalize()]
            for unit in units:
                assert bar.low<=unit['stop']
                # Opening gap only applies to a unit that existed before open.
                raw=min(bar.open,unit['stop'])if unit['entry_time'][:10]<fill['timestamp'][:10]and bar.open<=unit['stop']else unit['stop']
                assert abs(raw-row['raw_fill_price'])<1e-12
                assert abs(fill['execution_price']-raw*(1-cfg['slippage_us']))<1e-12
            closed={u['id']for u in units};book['units']=[u for u in book['units']if u['id']not in closed]
            if not book['units']:books.pop(symbol)
            sold+=len(units)
    assert not books and matched==set(range(len(fills)))and added==sold==6
    return dict(actual_units_added=added,actual_units_closed=sold,actual_fill_indices_reconciled=len(matched),detached_funded_plans_checked=plans,maximum_entry_price_error=maximum_error)

def main():
    assert not(HERE/'independent_verification.json').exists()
    result=read(HERE/'native_results.json');frozen=read(HERE/'implementation_freeze.json')
    assert result['status']=='complete'and len(result['cases'])==4
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    cases=[];daily_rows=fills_checked=0
    with sqlite3.connect(HERE/'runtime/strategy_store.db')as db:
        for row in result['cases']:
            run=Path(row['run_dir']);cfg=read(run/'config.json');art=run/'artifacts'
            assert read(run/'state.json')['status']=='success'
            receipt=read(run/'backtest_tool_receipt.json');assert receipt['status']=='ok'and receipt['bench_record']['status']=='recorded'
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
            benches=db.execute('SELECT bench_type,run_dir FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            assert benches==[('initial',str(run))]
            card=read(run/'run_card.json')['backtest']
            for key in ['codes','source','start_date','end_date','initial_cash','interval']:assert card[key]==cfg[key]
            fills=[json.loads(x)for x in (art/'fills.jsonl').read_text().splitlines()]
            equity=pd.read_csv(art/'equity.csv',float_precision='round_trip');equity.timestamp=pd.to_datetime(equity.timestamp)
            if row['technical_fixture']:
                frames={s:pd.read_csv(HERE/'runtime'/(s+'.csv'),index_col=0,parse_dates=True)for s in cfg['codes']}
                cash=read(art/'cash_account_journal.json');max_error=0.
                for line in cash:
                    day=pd.Timestamp(line['date']);prior=[f for f in fills if pd.Timestamp(f['timestamp']).date()<=day.date()]
                    capital=cfg['initial_cash']-fsum(f['signed_quantity']*f['execution_price']+f['fee']for f in prior)
                    assert abs(capital-line['capital_including_claims'])<1e-9
                    assert line['available_cash']>=0 and abs(line['available_cash']+line['unavailable_claims']-capital)<1e-9
                    quantities={s:fsum(f['signed_quantity']for f in prior if f['symbol']==s)for s in cfg['codes']}
                    assert all(q>=0 and float(q).is_integer()for q in quantities.values())
                    nav=capital+fsum(q*frames[s].loc[day,'close']for s,q in quantities.items())
                    actual=float(equity[equity.timestamp.dt.date==day.date()].equity.iloc[0]);error=abs(nav-actual)
                    assert error<1e-9;max_error=max(max_error,error);daily_rows+=1
                unit_evidence=verify_units(read(art/'cash_day_orders.json'),fills,frames,cfg)
                for f in fills:
                    fee=max(abs(f['signed_quantity'])*f['execution_price']*cfg['us_commission'],cfg['us_minimum_fee'])
                    assert abs(f['fee']-fee)<1e-12;fills_checked+=1
                cases.append(dict(key=row['key'],daily_funded_rows=len(cash),actual_fills=len(fills),maximum_cash_NAV_error=max_error,source_strategy_economics=False,unit_evidence=unit_evidence))
            else:
                assert not cfg.get('us_cash_day_orders',False)and not(art/'cash_day_orders.json').exists()
                prior=Path(row['prior_run']);exact={f:sha(art/f)for f in row['exact_original_financial_files']}
                assert all(sha(prior/'artifacts'/f)==h for f,h in exact.items())
                begin=pd.Timestamp(cfg.get('evaluation_start_date',cfg['start_date']));end=pd.Timestamp(cfg['end_date'])
                cagr=float((equity.equity.iloc[-1]/cfg['initial_cash'])**(365.25/(end-begin).days)-1)
                values=equity.equity.to_numpy();peak=np.maximum.accumulate(np.r_[cfg['initial_cash'],values])[1:];dd=float(np.min(values/peak-1))
                assert abs(cagr-row['original_calendar_cagr'])<1e-12 and abs(dd-row['original_max_drawdown'])<1e-12
                cases.append(dict(key=row['key'],exact_original_files=exact,calendar_cagr=cagr,max_drawdown=dd,day_mode_absent=True))
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    output=dict(actual_completed_runs=4,actual_initial_bench_rows=4,synthetic_funded_rows_checked=daily_rows,synthetic_fills_independently_checked=fills_checked,source_Turtle_strategy_accounts=0,new_accepted_factors=0,new_alpha_return_evidence=False,cases=cases,goal_complete=False)
    (HERE/'independent_verification.json').write_text(json.dumps(output,indent=2)+'\n')
    print('INDEPENDENT_UNIT_LADDER_VERIFIED',daily_rows,fills_checked,4,flush=True)

if __name__=='__main__':main()
