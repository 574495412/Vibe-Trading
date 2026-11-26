"""Native selector compatibility and conditional resource contract preflight.

Synthetic ranking comparisons only; no fitted forecast outcome or NAV selection.
"""
from datetime import datetime,timezone
from pathlib import Path
import ast,json,math,hashlib
import numpy as np
import pandas as pd
from freeze import HERE,ROOT,read,save,sha
from backtest.signal_panels import PanelRankingSignalEngine,carry_monthly_budgets


def main():
    assert not(HERE/'account_adapter_verification.json').exists()
    assert '17 passed' in(HERE/'tests_account_adapter.log').read_text()
    parent=read(HERE.parent/'pairwise_rank_strategy_native_20261115_v1/protocol.json')
    baseline=Path(parent['baseline_runs']['standard']);code_path=baseline/'code/signal_engine.py'
    tree=ast.parse(code_path.read_text());wanted={'TOP_K','N_DROP','BUDGET','EXPOSURE_BY_EXECUTION'}
    globals_={}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in wanted:
            globals_[node.targets[0].id]=ast.literal_eval(node.value)
    assert globals_['TOP_K']==10 and globals_['N_DROP']==1 and globals_['BUDGET']==1.
    classes=[node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='SignalEngine']
    scope=dict(math=math,pd=pd,**globals_)
    exec(compile(ast.Module(body=classes,type_ignores=[]),'unchanged_original_native_selector','exec'),scope)
    original=scope['SignalEngine']()
    source=HERE.parent/'qlib_daily_lgbm_native_20261115_v1/runtime/daily_inputs'
    meta=read(source/'metadata.json');index=pd.DatetimeIndex(meta['dates']);dates=index[(index>='2023-03-31')&(index<'2026-09-30')]
    config=read(baseline/'config.json');codes=config['codes'];assert len(codes)==503
    # Dummy ranking values only: no real current GRU score panel is inspected.
    dummy=pd.DataFrame(np.tile(np.arange(1,504,dtype=float),(len(dates),1)),index=dates,columns=codes)
    schedule=carry_monthly_budgets(dates,globals_['EXPOSURE_BY_EXECUTION'])
    adapter=PanelRankingSignalEngine(dummy,schedule,top_k=10,n_drop=1)
    assert len(schedule)==877 and schedule.index[0]==pd.Timestamp('2023-04-03') and schedule.index[-1]==pd.Timestamp('2026-09-30')
    assert schedule.budget.between(.5,1).all()
    rng=np.random.RandomState(53);comparisons=0;weight_cells=0
    for execution,(decision,budget) in globals_['EXPOSURE_BY_EXECUTION'].items():
        day=pd.Timestamp(execution)
        assert schedule.loc[day,'decision']==pd.Timestamp(decision)
        assert schedule.loc[day,'budget_observation']==pd.Timestamp(decision)
        assert schedule.loc[day,'budget']==budget
        for n in [0,1,5,10,15,20]:
            values={code:float(v) for code,v in zip(codes,rng.uniform(.01,1,len(codes)))}
            held=set(rng.choice(codes,n,replace=False))
            expected=original.select_rebalance_targets_at(values,held,day)
            actual=adapter.select_rebalance_targets_at(values,held,day)
            assert actual==expected
            weight_cells+=len(actual);comparisons+=1
    config_paths=[Path(path)/'config.json' for path in parent['baseline_runs'].values()]
    cost_checks=[]
    for cost,path in zip(parent['baseline_runs'],config_paths):
        cfg=read(path)
        assert cfg['initial_cash']==10000 and cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares']
        assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
        factor=1 if cost=='standard' else 2
        assert cfg['us_commission']==.003*factor and cfg['slippage_us']==.001*factor and cfg['us_minimum_fee']==1.*factor
        cost_checks.append(dict(cost=cost,path=str(path),sha256=sha(path),commission=cfg['us_commission'],slippage=cfg['slippage_us'],minimum_fee=cfg['us_minimum_fee']))
    snapshot_paths=list((baseline/'artifacts').glob('ohlcv_*.csv'));assert len(snapshot_paths)==503
    bytes_per_account=sum(q.stat().st_size for q in snapshot_paths)
    native_owners=[ROOT/n for n in ['agent/backtest/signal_panels.py','agent/backtest/signal_panels.md',
        'agent/tests/test_signal_panels.py','agent/tests/test_timed_rebalance_selector.py',
        'agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/loaders/local_loader.py']]
    for path in native_owners:
        copy_path=HERE/'account_adapter_sources_v2'/path.relative_to(ROOT);copy_path.parent.mkdir(parents=True,exist_ok=True);copy_path.write_bytes(path.read_bytes())
    save(HERE/'account_adapter_verification.json',dict(status='native_supported_adapter_verified',verified_at=datetime.now(timezone.utc).isoformat(),
         source=str(code_path),source_sha256=sha(code_path),source_monthly_budget_points=42,daily_execution_points=877,
         selector_comparisons=comparisons,target_weight_cells_exact=weight_cells,source_normal_case_rule_exact=True,
         native_interface_test_cases=17,synthetic_engineering_only=True,source_forecast_model_unchanged=True,
         actual_research_hypotheses=0,actual_research_accounts=0,actual_research_benches=0,
         owners={str(q):sha(q) for q in native_owners},baseline_costs=cost_checks))
    save(HERE/'conditional_account_preparation_plan.json',dict(prepared_at=datetime.now(timezone.utc).isoformat(),
         no_prediction_results_read=True,required_before_accounts=['42fits/877predictions/6nativeFApass','Fullsourceforward/FA/causalaudit','Actualduplicateadmissionwithsourcehashes','Explicitstorage-onlypreflight'],
         supported_interface='backtest.signal_panels.PanelRankingSignalEngine via generated native SignalEngine wrapper',
         pricing_bridge='Unchangedoriginal503localbridge;externalSHA-pinnedscoreCSVreadinsideSignalEngine;no 503duplicateinputCSVaugmentation',
         policies=['raw_model','native combine_factors explicit .75baseline/.25model cross-sectional standardization on same mask','same-maskdailybaseline'],
         costs=['standard','stress'],planned_native_account_attempts=6,existing_baseline_costs=cost_checks,
         daily_execution_dates=877,calendar_start='2023-04-03',calendar_end='2026-09-30',capital_USD=10000,
         native_price_snapshot_bytes_per_account=bytes_per_account,six_snapshot_logical_bytes=6*bytes_per_account,
         current_study_logical_cap=read(HERE/'protocol.json')['resources']['maximum_study_bytes'],
         storage_gap='Six100MBnativequoteartifactsets exceed initial256MiB logicalstudycap. Beforeanyfundedrun,require explicitstorage-onlyaddendum and verifiedpostwriterdedup/immutable quote reference plan;no prelinkingwriters,removingoldfailures or changingeconomics',
         account_results_not_started=True,account_CAGR=None,account_maximum_drawdown=None,goal_complete=False))
    print('VERIFIED_NATIVE_ACCOUNT_ADAPTER',comparisons,weight_cells,'877executiondates',flush=True)

if __name__=='__main__':main()
