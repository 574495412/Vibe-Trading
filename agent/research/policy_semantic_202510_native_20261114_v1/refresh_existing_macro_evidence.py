"""Read-only refresh of existing native FOMC/control accounts, not new runs."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'macro_news_native_20261112_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    target=HERE/'existing_macro_evidence_refresh.json';assert not target.exists()
    original=read(OLD/'results.json');assert original['actual_successful_native_accounts']==4
    db=(OLD/'runtime/accounts_v1/strategy_store.db').resolve()
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
    rows=[]
    for old in original['accounts']:
        run=Path(old['run_dir']);cfg=read(run/'config.json');nav=pd.read_csv(run/'artifacts/equity.csv')
        assert read(run/'state.json')['status']=='success'and old['complete']
        assert con.execute('SELECT status FROM artifacts WHERE id=?',(old['artifact_id'],)).fetchone()==('disabled',)
        benches=con.execute('SELECT bench_type,run_dir FROM bench_history WHERE artifact_id=?',(old['artifact_id'],)).fetchall()
        assert benches==[('initial',str(run))]
        assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03'and cfg['end_date']=='2026-09-30'
        cost=1 if old['cost']=='standard'else 2
        assert cfg['us_commission']==.003*cost and cfg['us_minimum_fee']==1*cost and cfg['slippage_us']==.001*cost
        assert cfg['leverage']==1 and cfg['us_whole_shares']and cfg['us_cash_account']
        assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
        days=(pd.Timestamp(cfg['end_date'])-pd.Timestamp(cfg['evaluation_start_date'])).days
        cagr=(float(nav.equity.iloc[-1])/cfg['initial_cash'])**(365.25/days)-1
        equity=np.r_[cfg['initial_cash'],nav.equity.to_numpy(float)]
        dd=float((equity/np.maximum.accumulate(equity)-1).min())
        assert abs(cagr-old['calendar_cagr'])<1e-12 and abs(dd-old['max_drawdown'])<1e-12
        rows.append(dict(policy=old['policy'],cost=old['cost'],run_dir=str(run),artifact_id=old['artifact_id'],actual_state='success',actual_initial_bench_rows=1,artifact_disabled=True,
            calendar_cagr=cagr,max_drawdown=dd,equity_rows=len(nav),meets_50_25=cagr>=.5 and dd>=-.25,
            observed_file_hashes={str(run/n):sha(run/n)for n in ['config.json','state.json','artifacts/equity.csv']}))
    con.close();assert len(rows)==4 and not any(r['meets_50_25']for r in rows)
    result=dict(refreshed_at=datetime.now(timezone.utc).isoformat(),source_study=str(OLD),original_results_sha256=sha(OLD/'results.json'),
        existing_actual_native_accounts_refreshed=4,existing_actual_initial_bench_rows=4,new_accounts=0,new_benches=0,source_results_unchanged=True,
        original_contract_matched=True,rows=rows,independent_OOS=False,news_input_validation_is_not_performance_improvement=True,goal_complete=False)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('EXISTING_MACRO_EVIDENCE_REFRESHED',[(r['policy'],r['cost'],r['calendar_cagr'],r['max_drawdown'])for r in rows],flush=True)

if __name__=='__main__':main()
