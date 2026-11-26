"""Native policy exposure/Registry/three factor-analysis calls; no account math."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.usmpd_beta_inputs import policy_response_beta_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not (HERE/'runtime').exists()
    protocol=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in protocol['inputs'].items()}
    for p in protocol['inputs'].values():assert sha(p['path'])==p['sha256']
    for p,h in protocol['owner_hashes'].items():assert sha(p)==h,p
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'initial_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=52,failures=0,errors=0,skipped=0),counts
    source_pin=read(HERE/'source_pin.json');assert source_pin['license']=='MIT' and not source_pin['source_replication']
    for r in read(HERE/'reference_receipts.json'):assert sha(r['path'])==r['sha256']and r['status']==200
    out=HERE/'runtime';out.mkdir()
    baseline=panel(paths['baseline']);price=panel(paths['price']);blocked=panel(paths['blocked']).astype(bool)
    labels=panel(paths['labels']).reindex(index=baseline.index,columns=baseline.columns)
    assert len(baseline)==42 and len(baseline.columns)==495
    assert price.index.equals(blocked.index)and price.columns.equals(baseline.columns)and blocked.columns.equals(baseline.columns)
    market=panel(paths['market']).close.reindex(price.index)
    policy=pd.read_parquet(paths['raw_policy'])
    cal=xcals.get_calendar('XNYS',start=price.index[0]-pd.Timedelta(days=7),end=price.index[-1]+pd.Timedelta(days=7))
    closes=cal.schedule.close.reindex(baseline.index)
    peer_list=read(paths['peer_catalog']);peers=sorted({r['peer']for k in ['compared','skipped']for r in peer_list[k]})
    symbolic={'Registry_intraday_12minus1','same_calendar_month_price_return'}
    real=[p for p in peers if not p.startswith('cached_Alpha158_model_input:') and p not in symbolic]
    virtual=[p for p in peers if p.startswith('cached_Alpha158_model_input:')]
    feature_root=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    deps={p['path']:p['sha256']for p in protocol['inputs'].values()}
    for p in real:deps[p]=sha(p)
    for p in [feature_root/'features.npz',feature_root/'baseline.csv']:deps[str(p)]=sha(p)
    owners=[ROOT/p for p in ['agent/src/quantlib/policy_response.py','agent/backtest/loaders/usmpd_beta_inputs.py',
        'agent/backtest/loaders/usmpd.py','agent/src/factors/zoo/core/macro_state_interaction.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/tests/test_policy_response.py',
        'agent/tests/test_usmpd.py','agent/tests/factors/test_core_registry.py']]+[HERE/p for p in ['protocol.json','screen_v2.py','source_pin.json']]
    hashes={str(p):sha(p)for p in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=deps,JUnit=counts,before_new_native_exposure_and_predictive_results=True,actual_checks_exit_code=0))
    result=policy_response_beta_inputs(price,market,blocked,policy,closes,counterfactual_event_clock=True)
    for k,v in result['panel'].items():v.to_csv(out/(k+'.csv'))
    result['event_responses'].to_csv(out/'event_responses.csv')
    save(out/'event_records.json',result['event_records']);save(out/'history.json',result['history'])
    beta=result['panel']['beta'].where(baseline.notna())
    characteristic=beta.rank(axis=1,pct=True)-.5
    state=result['panel']['latest_shock']
    registry=Registry();meta=registry.get(protocol['registry_id']).meta
    save(out/'registry_metadata.json',meta)
    raw=registry.compute(protocol['registry_id'],dict(close=price.reindex(baseline.index),ranked_stock_characteristic=characteristic,admitted_macro_state=state))
    raw.to_csv(out/'raw_policy_beta_continuation.csv');characteristic.to_csv(out/'ranked_beta.csv')
    valid_counts=raw.notna().sum(axis=1);coverage=bool(valid_counts.ge(50).all())
    zero_dates=int(state.iloc[:,0].eq(0).sum())
    save(out/'coverage.json',dict(stocks_min=int(valid_counts.min()),stocks_max=int(valid_counts.max()),finite_stock_months=int(raw.notna().sum().sum()),months=len(raw),zero_latest_shock_months=zero_dates,coverage_gate=coverage))
    # Native re-estimation with real future source/price mutation and truncation.
    prefix=[]
    for position in [8,21,35]:
        days=baseline.index[:position+1];cutoff=closes.iloc[position];end=days[-1]
        mutated_prices=price.copy();mutated_market=market.copy();mutated_policy=policy.copy()
        mutated_prices.loc[price.index>end]*=13.;mutated_market.loc[market.index>end]*=7.
        future=mutated_policy.modeled_available_at.gt(cutoff)
        mutated_policy.loc[future&mutated_policy.value_known,'value']=-123456.
        assert future.any()
        changed=policy_response_beta_inputs(mutated_prices,mutated_market,blocked,mutated_policy,closes.loc[days],counterfactual_event_clock=True)
        short=policy_response_beta_inputs(price.loc[:end],market.loc[:end],blocked.loc[:end],policy[~future],closes.loc[days],counterfactual_event_clock=True)
        checked=0
        for key in result['panel']:
            for other in [changed,short]:pd.testing.assert_frame_equal(result['panel'][key].loc[days],other['panel'][key],check_exact=True)
            checked+=len(days)*len(price.columns)
        prefix.append(dict(decision=str(end.date()),source_future_cells=int(future.sum()),checked_feature_cells=checked,real_refits=2,exact=True))
    save(out/'prefix_checks.json',prefix)
    compared=[];skipped=[dict(peer=p,reason='symbolic_name_without_raw_panel')for p in peers if p in symbolic]
    def peer_frames():
        for p in real:yield p,panel(p)
        axes=panel(feature_root/'baseline.csv')
        with np.load(feature_root/'features.npz') as bundle:
            for p in virtual:
                key=p.split(':',1)[1];yield p,pd.DataFrame(bundle[key],index=axes.index,columns=axes.columns)
    for path,frame in peer_frames():
        if not frame.index.is_unique:skipped.append(dict(peer=path,reason='nonunique_index'));continue
        frame=frame.reindex(index=raw.index,columns=raw.columns).apply(pd.to_numeric,errors='coerce')
        shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1).where(shared.ge(30)).dropna()
        if len(corr)<20:skipped.append(dict(peer=path,reason='fewer_than20dates_with30sharedstocks'));continue
        compared.append(dict(peer=path,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(x['mean_abs_pearson']>.99 for x in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='frozen available cached panels,not everyRegistry',before_any_accounts=True))
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    registered=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=HERE.name,universe='equity_us',
        source_url='https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/',
        source_paper='USMPD raw measurement;explicit local beta-continuation hypothesis,not source trading replication',
        formula_latex=r'(rank_{CS}(beta_{i,prior40})-.5)Delta ED4_{latest}',theme=meta['theme'],
        columns_required=meta['columns_required']+meta['extras_required'],developer='Local Vibe research',model_version=HERE.name,
        intended_use='Historical predictive diagnosis only',limitations=';'.join(protocol['limitation'])))
    save(out/'registration.json',registered);assert registered['status']=='ok'
    summaries={};receipts=[]
    for name,days in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
        folder=out/'diagnostics'/name;folder.mkdir(parents=True)
        raw.loc[days].to_csv(folder/'factor.csv');labels.loc[days].to_csv(folder/'returns.csv')
        response=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
        receipts.append(dict(split=name,result=response));save(out/'factor_receipts.json',receipts);assert response['status']=='ok',response
        summaries[name]=read(folder/'analysis/ic_summary.json')
    predictive=all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all' else 12)for k,s in summaries.items())
    admitted=bool(coverage and predictive and not duplicate)
    disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registered['artifact']['id'],reason='Frozen predictive evaluation retained;no live promotion'))
    save(out/'disabled.json',disabled);assert disabled['status']=='ok'
    for p,h in {**hashes,**deps}.items():assert sha(p)==h,p
    save(HERE/'screen_results.json',dict(status='native_predictive_complete',actual_factor_analysis_calls=3,summaries=summaries,coverage_gate=coverage,predictive_gate=predictive,duplicate=duplicate,
        conditional_account_admission=admitted,core_registry_definitions=99,new_registry_definitions=0,full_window_accounts=0,actual_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False,
        original_baseline_preserved=True,historical_first_seen_certified=False,source_quote_profile_unchanged=True))
    print('NATIVE_SCREEN_COMPLETE',json.dumps(dict(summaries=summaries,admitted=admitted),ensure_ascii=False),flush=True)
if __name__=='__main__':main()
