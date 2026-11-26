"""Resume terminal pre-analysis checkpoint; no repeat source or feature work."""
from dataclasses import asdict,replace
from datetime import datetime,timezone
from prepare import HERE,ROOT,read,save,sha,panel,os,sqlite3,json,FactorAnalysisTool
def main():
    out=HERE/'runtime';assert not(HERE/'screen_results.json').exists()
    assert not(out/'diagnostics').exists()and not(out/'factor_receipts.json').exists()
    assert '34 passed'in(HERE/'tests_registration.log').read_text()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')['owner_and_peer_hashes']
    for name,h in frozen.items():assert sha(name)==h,name
    owners=[ROOT/'agent/src/tools/sdm_register_tool.py',ROOT/'agent/tests/test_sdm_register_decay_horizon.py',HERE/'tests_registration.log',HERE/'resume_analysis.py',HERE/'before_sdm_register_tool.py']
    extra={str(x):sha(x)for x in owners}
    save(HERE/'pre_analysis_interface_correction.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),initial_process=dict(session_id=64384,actual_exit_code=1,stage='Registration horizon assertion before any factor_analysis',actual_horizon=20,passed_horizon_argument=21),
        owner_gap='Native sdm_register lacked schema/execute support and silently ignored decay_horizon;now explicit integer0..512,omitted default20 preserved',
        no_repeat_registration=True,no_repeat_Registry_or_input_calculation=True,actual_completed_analysis_calls_before_resume=0,source_signal_labels_gates_unchanged=True,owner_hashes=extra))
    store=out/'sdm';os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    st=get_store();assert st.db_path.resolve()==(store/'strategy_store.db').resolve()
    aid=read(out/'sdm_registration.json')['artifact']['id'];before=st.get_artifact(aid)
    assert before.decay_horizon==20 and before.status.value=='created'
    after=st.update_artifact(replace(before,decay_horizon=21));assert after.decay_horizon==21
    save(out/'same_record_metadata_repair.json',dict(before=asdict(before),after=asdict(after),new_registrations=0,reason='Repair previously ignored explicit metadata through native store API;retain same original record'))
    raw=panel(out/'raw.csv');labels=panel(p['inputs']['labels']['path']);dates=raw.index
    duplicate=read(out/'deduplication.json')['duplicate'];coverage=bool((raw.notna()&labels.notna()).sum(axis=1).ge(50).all());receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            r=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r
            summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
    if not(gate and not duplicate):
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=aid,reason='Frozen source-positiveCSspread predictive/coverage/dedup gate failed;no sign/window/threshold rescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
    for name,h in {**frozen,**extra}.items():assert sha(name)==h,name
    save(HERE/'screen_results.json',dict(status='native_source_spread_screen_complete',summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),minimum_stocks_per_date=int((raw.notna()&labels.notna()).sum(axis=1).min()),maximum_stocks_per_date=int((raw.notna()&labels.notna()).sum(axis=1).max()),new_accounts=0,new_benches=0,goal_complete=False,independent_OOS=False))
    print('NATIVE_CS_SPREAD_SCREEN',summaries,'duplicate',duplicate,flush=True)
if __name__=='__main__':main()
