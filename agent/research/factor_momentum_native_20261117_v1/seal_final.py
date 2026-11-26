"""Seal native predictive rejection and independent source/clock readback."""
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
import sqlite3
import pandas as pd
import exchange_calendars as xcals
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    dependencies={}
    def check(files):
        for path,digest in files.items():
            assert sha(path)==digest,path
            if path in dependencies:assert dependencies[path]==digest,path
            dependencies[path]=digest
    for name in ['implementation_freeze.json','implementation_freeze_v2.json','model_freeze.json']:check(read(HERE/name)['files'])
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')=='bc6370cc9734b2270eb30e861944dac7d1488e576ac95605451c695a495b21e8'
    check({r['path']:r['sha256']for r in p['inputs'].values()})
    check(read(HERE/'runtime/component_output_hashes.json'))
    check(read(HERE/'runtime/peer_dependencies.json'))
    screen=read(HERE/'screen_results.json');data=read(HERE/'input_verification.json')
    diagnostics=read(HERE/'independent_diagnostic_verification.json');model=read(HERE/'independent_model_verification.json')
    labels=read(HERE/'independent_label_verification.json');peers=read(HERE/'runtime/deduplication.json')
    assert screen['total_actual_FA_calls']==163 and screen['actual_component_FA_calls']==154 and screen['actual_prediction_FA_calls']==9
    assert screen['input_coverage_gate']and not screen['predictive_gate']and not screen['conditional_account_admission_pending_dedup']
    assert data['decision_weights_known']==42 and data['finite_raw_stockmonths']==20346
    assert diagnostics['independent_scipy_IC_rows']==10724 and diagnostics['diagnostic_group_index_cells']==53620
    assert model['weight_cells']==6468 and model['scalar_dynamic_cells']==20346
    assert labels['known_price_only_labels']==33122 and not labels['cash_dividends_added']
    assert '31 passed'in(HERE/'tests_final.log').read_text()
    pages=read(HERE/'native_doc_readback.json');assert len(pages)==53 and all(x['status']=='ok'and not x['truncated']for x in pages)
    assert sha(HERE/'references/AEA_2019Jun_factor_momentum.pdf')==p['source']['sha256']
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2026-09-30')
    def clocks(name):return pd.to_datetime(pd.read_csv(HERE/'runtime'/name,index_col=0,parse_dates=True).iloc[:,0],utc=True)
    ends=clocks('economic_endpoints.csv');maturity=clocks('maturity.csv');decisions=clocks('decision_clocks.csv')
    for (day,end),window in zip(ends.items(),read(HERE/'runtime/label_windows.json'),strict=True):
        assert end==cal.session_close(pd.Timestamp(window['end']))and maturity.at[day]==end+pd.Timedelta(hours=1)
    for day,clock in decisions.items():assert clock==cal.session_close(day)
    baseline=read(p['inputs']['baseline_readback']['path'])['original14financial_files_exact'];check(baseline)
    snapshot=Path(diagnostics['snapshot']);check({str(snapshot):diagnostics['snapshot_sha256']})
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==1
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
    owners=[ROOT/name for name in ['agent/src/quantlib/factor_momentum.py','agent/src/quantlib/factor_momentum.md',
        'agent/src/quantlib/combination.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py',
        'agent/src/tools/factor_analysis_tool.py','agent/backtest/loaders/next_month_price_labels.py',
        'agent/tests/quantlib/test_factor_momentum.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    for source in owners:
        archive=HERE/'owner_sources'/source.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(source.read_bytes())
    save(HERE/'results.json',dict(status='native_diagnostic_factor_momentum_predictive_rejected',
        input_verification=data,summaries=screen['summaries'],actual_native_FA_calls=163,
        component_FA_calls=154,prediction_FA_calls=9,reused_existing_Registry_features=154,new_Registry_definitions=0,
        native_weight_calls=7,native_combine_calls=8,dedup_comparisons=len(peers['compared']),dedup_skips=len(peers['skipped']),
        maximum_cached_peer_absPearson=peers['compared'][0]['mean_abs_pearson'],duplicate=peers['duplicate'],
        independent_diagnostics=diagnostics,independent_model=model,independent_labels=labels,
        conditional_account_admission=False,planned_native_accounts=6,new_native_accounts=0,new_actual_benches=0,
        calendar_cagr=None,max_drawdown=None,isolated_record_disabled=1,tests_passed=31,
        source2019workingdraft_not2022codepackage=True,original_paper_portfolio_replicated=False,
        core_inventory_unchanged=118,new_accepted_stock_alphas=0,original14financial_files_exact=baseline,
        independent_OOS=False,production_eligible=False,goal_complete=False,new_market_SEC_dividend_action_requests=0,
        orders=0,services_changed=False))
    files={str(path):sha(path)for path in HERE.rglob('*')if path.is_file()and '__pycache__'not in path.parts
        and path.name!='seal_final.log'and not path.name.endswith(('-wal','-shm'))}
    files.update(dependencies)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),
        actual_native_FA_calls=163,new_native_accounts=0,actual_benches=0,original14financial_files_unchanged=True,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
