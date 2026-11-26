"""Freeze original risk policies and stage cash-dividend-free native inputs only."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import statistics
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from dividend_contract import exclude_cash_dividends


def main():
    assert not (HERE/'protocol.json').exists()
    parent=HERE.parent/'equity_variance_budget_native_20261111_v1'
    source=parent/'runtime/inputs_US_recent/prepared.json';original=read(source);item=deepcopy(original['markets']['US'])
    inherited={};aliases=[]
    for path,h in original['source_and_input_hashes'].items():
        if sha(path)==h:inherited[path]=h
        else:
            assert path==str(ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py'),path
            archived=parent/'runtime/us_recent_v1/owner_sources/agent/backtest/loaders/monthly_volatility_inputs.py'
            assert sha(archived)==h
            inherited[str(archived)]=h
            aliases.append(dict(original_path=path,expected_sha256=h,current_sha256=sha(path),archive=str(archived),
                reason='Historical owner version retained;current loader has subsequent optional factor-moment extensions'))
    for path,h in item['input_hashes'].items():assert sha(path)==h,path
    for key in ('bridge','base_config','budget_path'):
        assert sha(item[key])==item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[key]]
    cfg=read(item['base_config']);converted=exclude_cash_dividends(cfg)
    assert [e for e in cfg['us_corporate_actions'] if e['kind']!='dividend']==converted['us_corporate_actions']
    assert {k:v for k,v in cfg.items() if k not in ('us_corporate_actions','research_account_return_basis')}=={k:v for k,v in converted.items() if k not in ('us_corporate_actions','research_account_return_basis')}
    # Independently reconstruct all42 exposure observations from the same cached ETF inputs.
    oldp=read(parent/'protocol.json');spy_path=oldp['inputs']['source_us_spy']['path']
    from backtest.loaders.monthly_volatility_inputs import session_returns
    from src.quantlib.volatility_budget import monthly_variance_budget,prewindow_constant
    spy=pd.read_csv(spy_path,index_col=0,parse_dates=True,float_precision='round_trip').loc['2017-01-01':,['total_return']]
    daily,_=session_returns(spy,market='XNYS');daily=daily.total_return;model=monthly_variance_budget(daily)
    schedule=pd.read_csv(item['budget_path'],float_precision='round_trip');decisions=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);months=decisions.to_period('M')
    for field in ('variance','reference','adaptive'):
        np.testing.assert_allclose(schedule[field],model.loc[months,field].to_numpy(),atol=1e-15,rtol=0)
    constant=prewindow_constant(model.adaptive,months[0]);np.testing.assert_allclose(schedule.constant,constant,atol=1e-15,rtol=0)
    periods=daily.index.to_period('M');maximum=0.
    for row,month in zip(schedule.itertuples(index=False),months,strict=True):
        values=daily.loc[periods==month].tolist();variance=statistics.variance(values)
        history=[statistics.variance(daily.loc[periods==month-lag].tolist()) for lag in range(1,13)]
        adaptive=.5+.5*min(1.,statistics.median(history)/variance)
        maximum=max(maximum,abs(adaptive-row.adaptive));assert abs(adaptive-row.adaptive)<1e-12
    changed=daily.copy();pivot=pd.Timestamp('2024-12-31');changed.loc[changed.index>pivot]*=2
    pd.testing.assert_frame_equal(model.loc[:pivot.to_period('M')],monthly_variance_budget(changed).loc[:pivot.to_period('M')],check_exact=True)
    # Existing SPY-only benchmark scores share the original bridge; no new feature injection.
    entries=yaml.safe_load(Path(item['bridge']).read_text())['sources']
    benchmark=next(e for e in entries if e['symbol']=='SPY.US')
    q=pd.read_csv(benchmark['path'],index_col=0,parse_dates=True)
    assert q.loc[decisions,'score_monthly_benchmark'].eq(1).all()
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False)
    save(out/'base_config.json',converted);schedule['benchmark']=1.;schedule.to_csv(out/'budget_schedule.csv',index=False)
    save(out/'event_delta.json',dict(removed_cash_dividend_events=sum(e['kind']=='dividend' for e in cfg['us_corporate_actions']),
        retained_non_cash_events=len(converted['us_corporate_actions']),all_non_cash_events_exact=True,all_other_config_exact=True,quotes_and_scores_changed=False))
    save(out/'budget_verification.json',dict(original_constant=constant,original_budget_rows=42,maximum_scalar_error=maximum,
        current_native_model_parity=True,future_perturbation_invariant=True,ETF_total_return_input_retained=True,account_cash_dividends_excluded=True))
    save(HERE/'source_version_aliases.json',aliases)
    inputs=dict(inherited)
    for f in [source,parent/'protocol.json',parent/'results.json',parent/'sources.json',Path(item['bridge']),Path(item['base_config']),Path(item['budget_path']),
              ROOT/'agent/src/quantlib/volatility_budget.py',ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py']:
        inputs[str(f)]=sha(f)
    for name in ('prepare.py','dividend_contract.py','test_dividend_contract.py','tests.log','run_native.py','signal_engine.py','audit_cash.py','target_audit.py','source_version_aliases.json'):
        inputs[str(HERE/name)]=sha(HERE/name)
    rules=dict(oldp['cohorts']['US_recent']);rules['policies']=['full','constant','adaptive','benchmark']
    p=dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_results=True,
        inputs=inputs,cohorts={'recent':rules},policies={**oldp['policies'],'benchmark':'SPY only;full budget and same native no-dividend cash contract/cost/capital/dates'},
        policy_overrides={'benchmark':{'top_k':1,'budget':1.}},factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,
        references=oldp['references'],user_target={'calendar_cagr_gte':.25,'max_drawdown_gte':-.25,'primary_policy':'adaptive','primary_cost':'standard','stress_target_reported_separately':True},
        historical_scope='Original fixed2022 cohort495;continuous USD10000 account2023-04-03 to2026-09-30;not the different2020-cohort2021-start account',
        primary_question='Does the already observed fixed adaptive risk-budget candidate still meet25/25 with all cash dividends excluded?',
        no_rescue='No new stock scores,weights,risk parameters,windows,event collection or outcome-driven exclusions;failure remainsUNKNOWN',
        return_basis='net_price_return_excluding_all_cash_dividends',reused_factor_diagnostics=True,new_factor_analysis_calls=0,
        limitations=oldp['limitations']+['Post-result choice of a previously observed legacy candidate;not new independent OOS',
            'No earlier2021 performance claim from the2022-fixed cohort','Cached stock and ETF total-return-compatible feature inputs retained;account return excludes cash dividends',
            'Existing noncash events and unknown zero-valued cash rights retained;not certified broker delivery or custody',
            'Risk-sizing design is a local no-leverage policy inspired by literature,not a published portfolio replication'],
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_requests=0,independent_oos=False,production_eligible=False,broader_goal_complete=False)
    save(HERE/'protocol.json',p)
    original_receipt=parent/'runtime/inputs_US_recent/factor_receipts.json'
    save(out/'factor_receipts.json',dict(reused_from=str(original_receipt),sha256=sha(original_receipt),new_calls=0))
    rows=[a for a in read(parent/'results.json')['accounts'] if a['cohort']=='US_recent' and a['claim']=='zero']
    assert len(rows)==6;save(out/'legacy_accounts.json',rows)
    item.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'))
    item['prior_run']=next(a['run_dir'] for a in rows if a['policy']=='full' and a['cost']=='standard')
    save(out/'protocol.json',p)
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=inputs,markets={'US':item}))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_native_results=True,attempts=8,
        unchanged_stock_score_bridge=True,unchanged42exposure_observations=True,removed_only_cash_dividends=True))
    print('FROZEN8native accounts;fixed4policies/2costs;cash dividends excluded;no new data')


if __name__=='__main__':main()
