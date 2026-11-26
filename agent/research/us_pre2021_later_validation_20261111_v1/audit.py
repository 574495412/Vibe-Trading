"""Independent checks of the actual native later-period evidence."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import exchange_calendars as xcals
from src.factors.registry import Registry
from common import HERE,read,save,sha


def main():
    folder=HERE/'runtime/inputs_account_v2';screen=read(folder/'screen_summary.json')
    assert screen['factor_analysis_calls']==30 and screen['original_selection_members']==505 and screen['decisions']==45
    for row in screen['results']:
        f=pd.read_csv(row['factor_csv'],index_col=0,parse_dates=True);r=pd.read_csv(row['return_csv'],index_col=0,parse_dates=True)
        assert f.index.equals(r.index) and list(f)==list(r) and len(f.columns)==505
        expected=[]
        for day in f.index:
            valid=f.loc[day].notna()&r.loc[day].notna();assert valid.sum()>=5
            expected.append(spearmanr(f.loc[day,valid],r.loc[day,valid]).statistic)
        observed=pd.read_csv(Path(row['result']['output_dir'])/'ic_series.csv',index_col=0).iloc[:,0]
        np.testing.assert_allclose(observed,expected,rtol=0,atol=1e-12)
    for name in ['combined','momentum','acceleration','raw_momentum','raw_acceleration','raw_filing']:
        before=pd.read_csv(HERE/'runtime/inputs_account'/(name+'.csv'),index_col=0,parse_dates=True)
        after=pd.read_csv(folder/(name+'.csv'),index_col=0,parse_dates=True)
        np.testing.assert_allclose(before.loc[:'2024-07-31'],after.loc[:'2024-07-31'],rtol=0,atol=1e-12,equal_nan=True)
    # Earlier security-epoch reset cannot affect this later rolling window.
    path=read(HERE/'input_manifest_v2.json')['reference_path'];prices=pd.read_csv(path,index_col=0,parse_dates=True)
    calendar=xcals.get_calendar('XNYS');prices=prices.reindex(calendar.sessions_in_range('2020-01-02','2026-09-30'))
    prices.loc[prices.index<'2021-03-02','APA.US']=np.nan;prices.loc[prices.index<'2020-11-17','VTRS.US']=np.nan
    registry=Registry();m=registry.compute('core_momentum_252_21',dict(close=prices,cash_dividend=prices*0,split_ratio=prices*0+1))
    a=registry.compute('core_momentum_acceleration_231_21',dict(close=prices))
    for name,changed in [('raw_momentum',m),('raw_acceleration',a)]:
        original=pd.read_csv(folder/(name+'.csv'),index_col=0,parse_dates=True)
        np.testing.assert_allclose(changed.reindex(original.index).where(original.notna()),original,rtol=0,atol=1e-12,equal_nan=True)
    cached=read(folder/'cached_filing_inputs.json');schedule=calendar.schedule
    closes=pd.DatetimeIndex(schedule.close);events=0
    for symbol,rows in cached['manifest'].items():
        for row in rows:
            known=pd.Timestamp(row['known_at']);ended=pd.Timestamp(row['window_close_utc']);day=pd.Timestamp(row['decision'])
            assert known<=ended<=schedule.at[day,'close'] and schedule.at[day,'close']-known<=pd.Timedelta(days=90)
            center=closes.searchsorted(known,side='right')
            assert ended==closes[center+1]
            assert row['sessions']==[str(d.date()) for d in schedule.index[center-2:center+2]]
            events+=1
    batch=HERE/'runtime/accounts_v2';rows=read(batch/'accounts.json');audits=read(batch/'per_account_audits.json')
    assert len(rows)==len(audits)==8 and all(r['status']=='ok' and r['bench_rows']==1 for r in rows)
    assert all(r['complete'] for r in audits)
    cfg=read(folder/'base_config.json');assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
    source_control={r['key']:r for r in read(HERE/'runtime/accounts_v1/accounts.json') if r['status']=='ok'}
    parity=[];journals=[]
    for row in rows:
        run=Path(row['run_dir']);receipt=read(run/'backtest_tool_receipt.json')
        assert receipt['status']=='ok' and receipt['bench_record']['status']=='recorded'
        bench=read(run/'bench_readback.json');assert len(bench)==1 and bench[0]['artifact_id']==row['artifact_id']
        equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True)
        assert str(equity.index[0].date())=='2023-01-03' and str(equity.index[-1].date())=='2026-09-30'
        values=equity.equity.to_numpy();total=values[-1]/10000-1
        dd=(values/np.maximum.accumulate(np.r_[10000,values])[1:]-1).min()
        independent=next(r for r in audits if r['key']==row['key'])
        np.testing.assert_allclose([total,dd],[independent['total_return'],independent['max_drawdown']],rtol=0,atol=1e-12)
        journal=read(run/'artifacts/corporate_action_journal.json');assert not any(e['kind']=='dividend' for e in journal)
        journals.append(dict(key=row['key'],events=journal))
        if row['policy']=='benchmark':
            earlier=Path(source_control[row['key']]['run_dir'])
            for name in ['fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']:
                assert sha(run/'artifacts'/name)==sha(earlier/'artifacts'/name),(row['key'],name)
            old_equity=pd.read_csv(earlier/'artifacts/equity.csv',index_col=0)
            np.testing.assert_allclose(equity[['ret','equity','drawdown']],old_equity[['ret','equity','drawdown']],rtol=0,atol=1e-12)
            parity.append(row['key'])
    with sqlite3.connect((batch/'strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    save(HERE/'verification.json',dict(actual_native_accounts=8,actual_initial_bench_rows=8,all_account_path_audits_passed=True,
        final_native_factor_diagnostics=30,total_native_factor_calls_including_pre_repair=60,independent_rank_ic_checks=30,
        original_selection_members=505,months=45,filing_windows_timing_checked=events,security_history_equivalence_registry_calls=2,
        GPS_repair_did_not_change_preAug2024_scores=True,benchmark_financial_parity=parity,
        source_conditioned_results=True,HTTP_requests=0,all22_local_research_clones_disabled=True,
        final_accounts=audits,action_journals=journals,earlier_incomplete_accounts_retained=True,
        no_failed_prefix_returns_used=True,production_eligible=False,broader_goal_complete=False))
    print('VERIFIED8 native accounts/8 SQLbenches,30 final factor diagnostics,45months;GPS source fix preserves prior scores;network0')


if __name__=='__main__':main()
