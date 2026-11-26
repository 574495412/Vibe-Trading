"""Read actual native fills/actions/claims/cash/NAV and SQLite,not a simulator."""
from pathlib import Path
from math import fsum
import json,hashlib,sqlite3
import numpy as np
import pandas as pd
from debug_native_failure import effective_owners

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'independent_verification.json').exists()
    owners=effective_owners();frozen=read(HERE/'implementation_freeze.json')
    for p,h in {**owners,**frozen['input_hashes']}.items():assert sha(p)==h,p
    assert '206 passed'in(HERE/'tests_final_corrected.log').read_text()
    cases=[];cash_rows=nav_rows=fill_count=retired_units=0;maximum_cash_error=maximum_nav_error=0.
    rows=read(HERE/'runtime/accounts.json')
    with sqlite3.connect((HERE/'runtime/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        for row in rows:
            run=Path(row['run_dir']);cfg=read(run/'config.json');receipt=read(run/'backtest_tool_receipt.json');state=read(run/'state.json')['status']
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
            benches=db.execute('SELECT bench_type,run_dir FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            if row['status']!='ok':
                assert row['source_strategy']and state=='failed'and not benches and receipt['bench_record']['status']=='skipped'
                assert 'UNKNOWN_TURTLE_HELD_SOURCE_INPUT'in receipt.get('stdout','')+receipt.get('stderr','')
                assert row['calendar_cagr']is None and row['max_drawdown']is None
                cases.append(dict(key=row['key'],state=state,bench_rows=0,CAGR=None,max_drawdown=None,return_evidence='UNKNOWN'));continue
            assert state=='success'and receipt['status']=='ok'and receipt['bench_record']['status']=='recorded'and benches==[('initial',str(run))]
            art=run/'artifacts'
            if row['technical_fixture']:
                fills=[json.loads(x)for x in(art/'fills.jsonl').read_text().splitlines()]
                journal=read(art/'cash_day_orders.json');actions=read(art/'corporate_action_journal.json');claims=read(art/'known_cash_merger_claims.json');receivables=read(art/'cash_receivables.json')
                retirement=[x for x in journal if x['event']=='unit_known_cash_merger_retirement'];assert len(retirement)==len(claims)==len(actions)==1
                r=retirement[0];claim=claims[0];action=actions[0];quantity=sum(u['quantity']for u in r['units'])
                assert quantity==8==claim['parent_quantity']==action['held_size'];assert claim==r['native_claim']==action['known_cash_entitlement']
                assert claim['principal_amount']==quantity*63.5==508. and claim['spendable_cash']==0. and not claim['payment_verified']and claim['payment_date']is None
                assert set(r['cancelled_order_ids'])=={'A-stale-add','A-stale-exit'}and r['actual_fill_count']==2
                assert [f['symbol']for f in fills]==['A.US','A.US','B.US','B.US']
                assert [f['action']for f in fills]==['open','increase','open','close']
                assert not any(f['symbol']=='A.US'and f['signed_quantity']<0 for f in fills)
                b=next(f for f in fills if f['symbol']=='B.US'and f['signed_quantity']>0)
                free=cfg['initial_cash']-fsum(f['signed_quantity']*f['execution_price']+f['fee']for f in fills[:2])
                admissible=[q for q in range(51)if q*b['execution_price']+(max(q*b['execution_price']*cfg['us_commission'],cfg['us_minimum_fee'])if q else 0)<=free+1e-9]
                assert b['signed_quantity']==max(admissible)==23
                frames={s:pd.read_csv(HERE/'runtime'/(s+'.csv'),index_col=0,parse_dates=True)for s in cfg['codes']}
                cash=read(art/'cash_account_journal.json');equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
                for record in cash:
                    day=record['date'];before_terminal=[f for f in fills if f['timestamp'][:10]<=day and f['reason']!='end_of_backtest']
                    held_claim=508. if day>='2025-08-28'else 0.
                    capital=cfg['initial_cash']+held_claim-fsum(f['signed_quantity']*f['execution_price']+f['fee']for f in before_terminal)
                    error=max(abs(capital-record['capital_including_claims']),abs(capital-held_claim-record['available_cash']),abs(held_claim-record['unavailable_claims']))
                    assert error<1e-9;maximum_cash_error=max(maximum_cash_error,error);cash_rows+=1
                    # The cash journal is taken before terminal liquidations;
                    # final NAV includes those actual fills and their fees.
                    actual=[f for f in fills if f['timestamp'][:10]<=day]
                    quantities={s:fsum(f['signed_quantity']for f in actual if f['symbol']==s)for s in cfg['codes']}
                    if held_claim:quantities['A.US']-=8
                    assert all(q>=0 and q.is_integer()for q in quantities.values())
                    capital_post=cfg['initial_cash']+held_claim-fsum(f['signed_quantity']*f['execution_price']+f['fee']for f in actual)
                    nav=capital_post+fsum(q*frames[s].loc[pd.Timestamp(day),'close']for s,q in quantities.items()if q)
                    error=abs(nav-float(equity.loc[pd.Timestamp(day),'equity']));assert error<1e-9;maximum_nav_error=max(maximum_nav_error,error);nav_rows+=1
                first=50.*(1+cfg['slippage_us']);second=(first+2.5)*(1+cfg['slippage_us'])
                expected_prices=[first,second,25.*(1+cfg['slippage_us']),25.*(1-cfg['slippage_us'])]
                for f,price in zip(fills,expected_prices,strict=True):
                    assert abs(f['execution_price']-price)<1e-12
                    assert abs(f['fee']-max(abs(f['signed_quantity'])*price*cfg['us_commission'],cfg['us_minimum_fee']))<1e-12
                    fill_count+=1
                principal=[x for x in receivables if x['kind']=='known_merger_cash'];assert len(principal)==1 and principal[0]['date']is None and principal[0]['amount']==508.
                sale=[x for x in receivables if x['kind']=='sale'];assert len(sale)==1 and sale[0]['date']=='2025-09-04'
                assert abs(sale[0]['amount']-(-fills[-1]['signed_quantity']*fills[-1]['execution_price']-fills[-1]['fee']))<1e-9
                retired_units+=len(r['units']);cases.append(dict(key=row['key'],actual_bench_rows=1,actual_fills=len(fills),cash_rows=len(cash),NAV_rows=len(equity),native_unpaid_principal=508.,actual_retired_share_quantity=8,source_return_evidence=False))
            else:
                assert not row['source_strategy'];prior=Path(row['prior_run']);files=row['exact_financial_files'];assert len(files)==7
                assert all(sha(art/f)==sha(prior/'artifacts'/f)for f in files)
                nav=pd.read_csv(art/'equity.csv',float_precision='round_trip').equity.to_numpy();cagr=float((nav[-1]/10000)**(365.25/(pd.Timestamp('2026-09-30')-pd.Timestamp('2023-04-03')).days)-1);dd=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min())
                assert abs(cagr-row['calendar_cagr'])<1e-12 and abs(dd-row['max_drawdown'])<1e-12
                cases.append(dict(key=row['key'],actual_bench_rows=1,exact_financial_files=files,calendar_CAGR=cagr,max_drawdown=dd))
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==6
    debug=read(HERE/'debug_result.json');ctx=read(Path(debug['debug_run'])/'failure_context.json')
    assert debug['timestamp']=='2024-01-10T00:00:00'and debug['active_symbol']=='SIVB.US'
    assert ctx['selected_bar']['turtle_known']==1. and ctx['selected_bar']['turtle_exit']==-.009
    retire=ctx['retirements'];assert len(retire)==1 and retire[0]['symbol']=='ATVI.US'and retire[0]['native_claim']['parent_quantity']==5
    assert 'ATVI.US'not in ctx['books']and 'ATVI.US'not in ctx['positions']
    claim=next(x for x in ctx['known_cash_claims']if x['symbol']=='ATVI.US');assert claim==retire[0]['native_claim']
    assert claim['principal_amount']==475. and claim['spendable_cash']==0.
    old=Path(read(HERE/'protocol.json')['source_study']);previous_debug=read(old/'native_debug_result.json');previous=read(Path(previous_debug['debug_run'])/'failure_context.json')
    assert len(previous['actual_fills'])==99 and ctx['actual_fills'][:99]==previous['actual_fills']
    source_frame=pd.read_csv(old/'runtime/inputs/SIVB.US.csv',index_col=0,parse_dates=True,float_precision='round_trip');window=source_frame.loc[:'2024-01-10'].tail(20)
    assert len(window)==20 and window.low.min()==.001 and abs(float(window.low.min()-.01)-ctx['selected_bar']['turtle_exit'])<1e-12
    for p,h in {**owners,**frozen['input_hashes']}.items():assert sha(p)==h,p
    output=dict(status='verified',actual_native_attempts=6,actual_complete_accounts=4,actual_initial_benches=4,disabled_artifacts=6,source_full_window_UNKNOWN=2,technical_cash_snapshot_rows=cash_rows,technical_NAV_rows=nav_rows,technical_actual_fills=fill_count,technical_retired_units=retired_units,maximum_cash_error=maximum_cash_error,maximum_NAV_error=maximum_nav_error,source_native_ATVI_claim_preserved=475.,source_prefix_99_fills_exact=True,source_subsequent_native_failure='2024Jan10SIVB:20sessionnominalminlow.001minusfrozenmodeltick.01=-.009',source_calendar_CAGR=None,source_max_drawdown=None,source_new_alpha_return_evidence=False,test_launch_timing_error_preserved=True,cases=cases,goal_complete=False)
    (HERE/'independent_verification.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n');print(json.dumps(output),flush=True)

if __name__=='__main__':main()
