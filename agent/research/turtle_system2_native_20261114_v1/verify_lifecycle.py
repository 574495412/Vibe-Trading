"""Actual native status/bench and matched baseline audit;no return simulator."""
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'independent_lifecycle_verification.json').exists()
    frozen=read(HERE/'execution_freeze_v2.json');hashes={**frozen['owner_hashes'],**frozen['input_hashes']}
    for p,h in hashes.items():assert sha(p)==h,p
    for item in read(HERE/'runtime/inputs/prepared.json').values():
        for p,h in item['input_hashes'].items():assert sha(p)==h,p
        assert sha(item['bridge'])==item['bridge_sha256']
    cases=[]
    with sqlite3.connect((HERE/'runtime/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        for row in read(HERE/'runtime/accounts.json'):
            run=Path(row['run_dir']);cfg=read(run/'config.json');receipt=read(run/'backtest_tool_receipt.json');state=read(run/'state.json')['status']
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()[0]=='disabled'
            benches=db.execute('SELECT bench_type,run_dir FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03'and cfg['end_date']=='2026-09-30'
            scale=2 if row['key'].endswith('stress')else 1
            assert cfg['us_commission']==.003*scale and cfg['slippage_us']==.001*scale and cfg['us_minimum_fee']==scale
            assert cfg['leverage']==1 and cfg['us_whole_shares']and cfg['us_cash_account']
            if row['source_strategy']:
                assert state=='failed'and receipt['status']=='error'and receipt['bench_record']['status']=='skipped'and benches==[]
                assert 'UNKNOWN_NATIVE_UNIT_ACTION_REBASE'in receipt.get('stderr','')+receipt.get('stdout','')
                assert row['calendar_cagr']is None and row['max_drawdown']is None
                assert not list((run/'artifacts').glob('*'))
                cases.append(dict(key=row['key'],state=state,actual_bench_rows=0,complete_window_return='UNKNOWN',account_CAGR=None,account_max_drawdown=None))
            else:
                assert state=='success'and receipt['status']=='ok'and receipt['bench_record']['status']=='recorded'and benches==[('initial',str(run))]
                prior=Path(row['prior_run']);files=row['exact_baseline_financial_files'];assert len(files)==7
                assert all(sha(run/'artifacts'/f)==sha(prior/'artifacts'/f)for f in files)
                nav=pd.read_csv(run/'artifacts/equity.csv',float_precision='round_trip').equity.to_numpy()
                cagr=float((nav[-1]/10000)**(365.25/(pd.Timestamp('2026-09-30')-pd.Timestamp('2023-04-03')).days)-1)
                dd=float((nav/np.maximum.accumulate(np.r_[10000,nav])[1:]-1).min())
                assert abs(cagr-row['calendar_cagr'])<1e-12 and abs(dd-row['max_drawdown'])<1e-12
                cases.append(dict(key=row['key'],state=state,actual_bench_rows=1,byte_exact_financial_files=files,calendar_CAGR=cagr,max_drawdown=dd))
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==2
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==5
    debug=read(HERE/'native_debug_result.json');context=read(Path(debug['debug_run'])/'failure_context.json')
    assert context['timestamp']=='2023-10-13T00:00:00'and context['active_symbol']=='ATVI.US'
    assert 'ATVI.US'in context['books']and 'ATVI.US'not in context['positions']
    assert sum(u['quantity']for u in context['books']['ATVI.US']['units'])==5
    assert any(e.get('us_known_cash_merger_contract')and e['symbol']=='ATVI.US'for e in context['current_actions'])
    debug_receipt=read(HERE/'diagnostic_tool_receipts.json');diag=Path(next(r['result']['run_dir']for r in debug_receipt if r['tool']=='generate_backtest_config'))
    d=read(diag/'backtest_tool_receipt.json');assert d['status']=='error'and 'Executable top-level statement Assign is not allowed'in d.get('stdout','')
    assert read(diag/'bench_readback.json')==[]
    output=dict(status='verified',predeclared_native_attempts=4,native_successful_full_accounts=2,native_source_UNKNOWN=2,actual_initial_benches=2,disabled_artifacts=5,extra_diagnostic_validation_rejection=1,extra_auxiliary_native_debug_replay=1,debug_prefix_fills=99,source_return_evidence=False,source_cash_merger_units=5,unsupported_link='Known cash merger retired native position but not native unit book;no new action data required',input_feature_verification=read(HERE/'independent_input_verification.json')['status'],cases=cases,goal_complete=False)
    (HERE/'independent_lifecycle_verification.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n');print(json.dumps(output),flush=True)

if __name__=='__main__':main()
