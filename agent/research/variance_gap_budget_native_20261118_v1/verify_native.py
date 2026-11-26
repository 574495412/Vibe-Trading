"""Real native status, account NAV, artifact hashes and actual SQLite readback."""
from datetime import datetime,timezone
from pathlib import Path
import math,sqlite3
import numpy as np
import pandas as pd
from common import HERE,read,save,sha


def main():
    assert not (HERE/'native_verification.json').exists()
    r=read(HERE/'native_results.json');p=read(HERE/'protocol.json')
    assert r['attempts']==r['completed_accounts']==6
    assert read(HERE/'process_receipts.json')['native_accounts']['actual_exit_code']==0
    f=read(HERE/'execution_freeze.json')
    for group in ['owners','stock_inputs']:
        for path,digest in f[group].items():assert sha(path)==digest,path
    for spec in f['signal_inputs'].values():assert sha(spec['path'])==spec['sha256']
    for path,digest in p['original14financial_files_exact'].items():assert sha(path)==digest
    out=HERE/'runtime/accounts';snapshot=HERE/'strategy_store_closed.sqlite';assert not snapshot.exists()
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as original:
        assert original.execute('pragma integrity_check').fetchone()[0]=='ok'
        with sqlite3.connect(snapshot) as target:original.backup(target)
    db=sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    artifacts={row['id']:dict(row) for row in db.execute('SELECT * FROM artifacts')}
    benches=[dict(row) for row in db.execute('SELECT * FROM bench_history')]
    hypotheses={h['hypothesis_id']:h for h in read(out/'hypotheses.json')}
    assert len(artifacts)==len(benches)==len(hypotheses)==6
    checked=[]
    for row in r['accounts']:
        run=Path(row['run_dir']);artifact=artifacts[row['artifact_id']];hyp=hypotheses[row['hypothesis_id']]
        assert artifact['status']=='disabled' and hyp['status']=='rejected'
        assert len(hyp['run_cards'])==1 and hyp['run_cards'][0]['backtest_run_dir']==str(run)
        assert read(run/'state.json')['status']=='success'
        receipt=read(run/'backtest_tool_receipt.json')
        assert receipt['status']=='ok' and receipt['bench_record']['status']=='recorded'
        actual=[b for b in benches if b['artifact_id']==row['artifact_id']]
        assert len(actual)==1 and actual[0]['bench_type']=='initial' and actual[0]['run_dir']==str(run)
        bench=actual[0];assert read(run/'bench_readback.json')[0]==bench
        card=read(run/'run_card.json')
        for item in card['artifacts']:
            file=run/item['path'];assert file.stat().st_size==item['size_bytes']
            assert sha(file)==item['sha256'],str(file)
        eq=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
        assert len(eq)==877 and eq.index.is_unique and eq.index.is_monotonic_increasing
        assert str(eq.index[0].date())=='2023-04-03' and str(eq.index[-1].date())=='2026-09-30'
        assert np.isfinite(eq.equity).all() and (eq.equity>0).all()
        nav=np.r_[10000.,eq.equity.to_numpy()]
        cagr=float((nav[-1]/10000.)**(365.25/(eq.index[-1]-eq.index[0]).days)-1)
        dd=float((nav/np.maximum.accumulate(nav)-1).min())
        assert cagr==row['calendar_cagr'] and dd==row['max_drawdown']
        assert math.isclose(dd,bench['max_drawdown'],abs_tol=1e-14)
        assert bench['annual_return']==card['metrics']['annual_return']
        if row['policy']=='baseline':
            for name,digest in p['original_financial_hashes'][row['cost']].items():assert sha(run/name)==digest
        checked.append(dict(key=row['key'],full_NAV_rows=len(eq),checked_artifact_hashes=len(card['artifacts']),
            actual_SQLite_initial_bench_id=bench['id'],calendar_cagr=cagr,max_drawdown=dd,
            native_252_bar_annual_return=bench['annual_return'],final_equity=float(nav[-1]),
            native_warnings=card['warnings']))
    db.close()
    by_key={row['key']:row for row in r['accounts']}
    comparisons={cost:dict(gap_minus_full_cagr=by_key['variance_gap_'+cost]['calendar_cagr']-by_key['full_'+cost]['calendar_cagr'],
        gap_minus_original_cagr=by_key['variance_gap_'+cost]['calendar_cagr']-by_key['baseline_'+cost]['calendar_cagr'])
        for cost in p['costs']}
    save(HERE/'native_verification.json',dict(status='verified_six_actual_native_accounts_and_benches',
        verified_at=datetime.now(timezone.utc).isoformat(),accounts=checked,comparisons=comparisons,
        actual_attempts=6,completed_accounts=6,actual_initial_benches=6,NAV_rows=5262,
        snapshot_sha256=sha(snapshot),original_financial_files_exact=14,rejected_hypotheses=6,disabled_artifacts=6,
        calendar_CAGR_derived_only_from_native_NAV=True,native_252_bar_metric_retained_separately=True,
        independent_OOS=False,goal_complete=False))
    print('VERIFIED_NATIVE_VARIANCE_GAP',len(checked),5262,flush=True)


if __name__=='__main__':main()
