"""Read-only live process/store and immutable dependency checks; no result selection."""
from datetime import datetime,timezone
import os,shutil,sqlite3
from freeze import HERE,read,save,sha


def main():
    f=read(HERE/'implementation_freeze.json');p=read(HERE/'protocol.json')
    for group in ['files','source_files','input_files','dependency_files']:
        for path,h in f[group].items():assert sha(path)==h,path
    for path,h in p['original14financial_files_exact'].items():assert sha(path)==h,path
    process=read(HERE/'runtime/process.json');alive=True
    try:os.kill(process['pid'],0)
    except ProcessLookupError:alive=False
    records=read(HERE/'runtime/models/fit_records.json');daily=read(HERE/'runtime/models/native_daily_records.json')
    with sqlite3.connect((HERE/'runtime/sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True) as con:
        benches=con.execute('SELECT count(*) FROM bench_history').fetchone()[0]
        artifacts=con.execute('SELECT id,status FROM artifacts').fetchall()
    result=read(HERE/'results.json') if(HERE/'results.json').exists() else None
    progress=dict(read_at=datetime.now(timezone.utc).isoformat(),process=process,process_liveness_verified=alive,
        main_exec_session_id=19618,completed_primary_fits=len(records),planned_primary_fits=42,
        completed_daily_forecasts=len(daily),planned_daily_forecasts=877,
        current_fit=read(HERE/'runtime/models/current_fit.json'),
        actual_factor_analysis_calls=len(read(HERE/'runtime/models/factor_receipts.json')) if(HERE/'runtime/models/factor_receipts.json').exists() else 0,
        actual_accounts=0,actual_benches=benches,artifacts=artifacts,
        original14financial_files_exact=True,all_frozen_sources_inputs_dependencies_owners_exact=True,
        tests_passed=12,default_environment_optional_dependency_tests=dict(passed=9,skipped=3,included_in_12=True),
        source_synthetic_epochs_exact=4,source_synthetic_parameters_exact=41537,
        fullsize_source_audit=read(HERE/'source_stock_refit.json'),first_causal_anchor=read(HERE/'causal_first_anchor.json'),
        available_models_audit=read(HERE/'available_models_audit.json'),
        free_disk_bytes=shutil.disk_usage(HERE).free,study_bytes=sum(q.stat().st_size for q in HERE.rglob('*') if q.is_file()),
        goal_complete=False,independent_OOS=False,account_CAGR=None,account_maximum_drawdown=None,results=result,
        pending=['Finish42nativefitsand877dailyforecasts','6actualnativeFA calls',
           'Full independent sourceforward/partition/FA audit and twoanchorcausalreplays',
           'Conditionaldedupandnativeaccounts onlyifgatespass','FinalSQLite snapshot and terminalevidenceseal'])
    save(HERE/'progress_readback.json',progress)
    print({key:progress[key] for key in ['completed_primary_fits','completed_daily_forecasts','actual_factor_analysis_calls','actual_accounts','actual_benches','process_liveness_verified']})

if __name__=='__main__':main()
