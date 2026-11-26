"""Read actual native artifacts/benches; independent reconciliation only."""
from collections import defaultdict
from copy import deepcopy
import importlib.util
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from calendar_score_audit import aligned_selector_scores
from backtest.loaders.hrp_inputs import load_hrp_history, hrp_price_window
from source_reference import source_weights, independent_window, independent_reference
from src.quantlib.online_allocation import exponentiated_gradient
from backtest.loaders.online_allocation_inputs import monthly_price_relative_window, funded_reference_weights


def trace_audit(row, prepared):
    run=Path(row['run_dir']);art=run/'artifacts'
    trace=read(art/'selector_state_trace.json')
    selections=read(run/'independent_selection_audit.json')
    assert len(trace)==len(selections)==42
    sources=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']
    data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True,float_precision='round_trip',
          usecols=lambda c:c in {'trade_date','date','open','score_monthly_baseline','decision_monthly'}) for s in sources}
    decisions=dict(zip(prepared['calendars']['monthly']['executions'],prepared['calendars']['monthly']['decisions'],strict=True))
    scores,_=aligned_selector_scores(data,decisions,'score_monthly_baseline',art)
    journal={r['date']:r for r in read(art/'cash_account_journal.json')}
    fills=defaultdict(list)
    for line in (art/'fills.jsonl').read_text().splitlines():
        import json
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    spec=importlib.util.spec_from_file_location('observed_'+row['key'],run/'code/signal_engine.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    engine=module.SignalEngine();engine.generate(data)
    records=[];prefix=[]
    for i,(item,selection) in enumerate(zip(trace,selections,strict=True)):
        day=item['timestamp'][:10];decision=decisions[day];state=item['state']
        assert set(item['selected'])==set(selection['selected'])
        assert sorted(state['positions'])==selection['held_before']
        assert state['initial_cash']==10000 and decision<day
        for symbol,value in state['opens'].items():
            actual=float(data[symbol].loc[pd.Timestamp(day),'open'])
            assert (value is None and not np.isfinite(actual)) or value==actual
        bought=sum(f['notional']+f['fee'] for f in fills[day] if f['signed_quantity']>0)
        assert abs(state['available_cash']-journal[day]['available_cash']-bought)<1e-5
        cash_before=journal[day]['capital_including_claims']+sum(f['signed_quantity']*f['execution_price']+f['fee'] for f in fills[day])
        open_value=sum(p['size']*state['opens'][s] for s,p in state['positions'].items())
        assert abs(cash_before+open_value-state['equity'])<1e-5
        budget=module.EXPOSURE_BY_EXECUTION[day][1]
        assert abs(sum(item['selected'].values())-budget)<1e-12
        if row['policy']=='eg':
            names=sorted(item['selected'])
            window=monthly_price_relative_window(engine.risk_price,engine.risk_events,names,as_of=decision)
            independent=independent_window(engine.risk_price,engine.risk_events,names,decision)
            pd.testing.assert_frame_equal(window,independent,check_exact=True)
            reference=independent_reference(names,{s:p['size']for s,p in state['positions'].items()},state['opens'])
            weights=source_weights(independent,reference)*budget
            error=max(abs(item['selected'][s]-weights[s]) for s in names)
            assert error<1e-10
            b=funded_reference_weights(names,state['positions'],state['opens'])
            np.testing.assert_allclose(b,reference,atol=1e-14,rtol=0)
            native,diagnostic=exponentiated_gradient(window.iloc[-1]/window.iloc[0],b,eta=.05)
            assert max(abs(native[s]*budget-item['selected'][s]) for s in names)<1e-14
            records.append(dict(decision=decision,execution=day,observations=len(window),
                                last_history=str(window.index[-1].date()),max_source_weight_error=error,
                                max_target_weight=max(item['selected'].values()),
                                zero_reference_absorbed=diagnostic['zero_reference_absorbed'],
                                zero_reference_assets=diagnostic['zero_reference_assets'],
                                positive_target_assets=diagnostic['active_assets']))
        if i in [0,20,41]:
            original=engine.select_rebalance_targets_from_state(scores[day],deepcopy(state),pd.Timestamp(day))
            assert original==item['selected']
            changed={s:f.copy() for s,f in data.items()}
            for frame in changed.values():
                frame.loc[frame.index>decision,'score_monthly_baseline']=-999.
                frame.loc[frame.index>decision,'decision_monthly']=1
            future=module.SignalEngine();future_signals=future.generate(changed)
            truncated=module.SignalEngine();past_signals=truncated.generate({s:f.loc[:decision] for s,f in data.items()})
            for s in data:
                pd.testing.assert_series_equal(future_signals[s].loc[:decision],past_signals[s],check_exact=True)
            for model in [future,truncated]:
                if row['policy']=='eg':
                    if model is future:
                        model.risk_price.loc[model.risk_price.index>decision]*=7.
                        model.risk_events.loc[model.risk_events.index>decision]=True
                    else:
                        model.risk_price=model.risk_price.loc[:decision]
                        model.risk_events=model.risk_events.loc[:decision]
                assert model.select_rebalance_targets_from_state(scores[day],deepcopy(state),pd.Timestamp(day))==original
            prefix.append(dict(decision=decision,execution=day,actual_funded_state=True,
                               future_history_perturbation_and_truncation_exact=True))
    result=dict(key=row['key'],funded_trace_calls=len(trace),source_weight_checks=records,causal_checks=prefix,
                actual_opens_cash_equity_and_held_sets_verified=True)
    save(run/'funded_trace_audit.json',result)
    return result


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    prep=read(HERE/'runtime/inputs_recent/prepared.json');protocol=read(HERE/'protocol.json')
    assert prep['protocol_sha256']==sha(HERE/'protocol.json')
    for path,digest in prep['source_and_input_hashes'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(path)==digest,path
    out=HERE/'runtime/accounts_v1';completion=read(out/'completion.json');rows=read(out/'accounts.json')
    assert completion['attempts']==len(rows)==4 and not completion['source_drift']
    audits=read(out/'per_account_audits.json');lookup={a['key']:a for a in audits}
    old=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    original_hashes=old['original14financial_files_exact']
    for path,digest in original_hashes.items():assert sha(path)==digest,path
    prior={'standard':HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/runs/autopilot_6df6e0fd2921',
           'stress':HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/runs/autopilot_30072f21cde5'}
    controls=[];traces=[];annual=[];unknown=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            run=Path(row['run_dir']);benches=db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            if row['status']!='ok':
                assert not benches and row['key'] not in lookup
                unknown.append(row);continue
            assert read(run/'state.json')['status']=='success' and len(benches)==1
            a=lookup[row['key']];bench=benches[0]
            assert a['complete'] and bench['run_dir']==str(run) and bench['bench_type']=='initial'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            for field,expected in [('annual_return',a['native_annual_return']),('max_drawdown',a['max_drawdown']),('sharpe',a['sharpe'])]:assert abs(bench[field]-expected)<2e-6
            cfg=read(run/'config.json');provenance=read(run/'research_provenance.json')
            for filename,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/filename)==provenance[key]
            assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
            assert cfg['leverage']==1 and cfg['us_cash_account'] and cfg['us_whole_shares'] and cfg['research_selector_state_trace']
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind'] in {'dividend','cash_dividend'} for e in cfg['us_corporate_actions'])
            art=run/'artifacts';equity=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
            values=np.r_[10000.,equity.equity.to_numpy()]
            cagr=(values[-1]/10000)**(365.25/(equity.index[-1]-equity.index[0]).days)-1
            dd=(values/np.maximum.accumulate(values)-1).min()
            assert abs(cagr-a['calendar_cagr'])<1e-12 and abs(dd-a['max_drawdown'])<1e-12
            a['meets_50_25']=bool(cagr>=.5 and dd>=-.25)
            if row['policy']=='baseline':
                previous=prior[row['cost']]/'artifacts'
                for filename in ['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv',
                                 'cash_account_journal.json','corporate_action_journal.json']:
                    assert sha(art/filename)==sha(previous/filename),(row['key'],filename)
                controls.append(dict(cost=row['cost'],original_run=str(previous.parent),seven_financial_files_byte_exact=True))
            traces.append(trace_audit(row,prep['markets']['US']))
            for year,part in equity.groupby(equity.index.year):
                before=equity.loc[equity.index<part.index[0]];seed=before.equity.iloc[-1] if len(before) else 10000.
                annual.append(dict(policy=row['policy'],cost=row['cost'],year=int(year),partial_year=year in [2023,2026],actual_period_return=float(part.equity.iloc[-1]/seed-1)))
        statuses=[dict(r) for r in db.execute('SELECT id,status,disabled_at FROM artifacts')]
        assert len(statuses)==4 and all(r['status']=='disabled' and r['disabled_at'] for r in statuses)
        benches=[dict(r) for r in db.execute('SELECT * FROM bench_history ORDER BY artifact_id')]
        assert len(benches)==len(audits)==completion['tool_success']
    save(HERE/'final_bench_readback.json',benches)
    save(HERE/'original_baseline_readback.json',dict(original14financial_files_exact=original_hashes,
        scope='Only14financial files;not historic mutable SQLite custody'))
    candidates=[a for a in audits if a['policy']=='eg' and a['cost']=='standard' and a['meets_50_25']]
    comparisons=[]
    for a in audits:
        if a['policy']=='eg':
            b=next(x for x in audits if x['policy']=='baseline' and x['cost']==a['cost'])
            comparisons.append(dict(cost=a['cost'],calendar_cagr_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown']))
    save(HERE/'results.json',dict(native_attempts=4,actual_successful_native_accounts=len(audits),actual_initial_bench_rows=len(benches),
         accounts=audits,unknown_accounts=unknown,matched_baseline_checks=controls,funded_trace_checks=traces,annual_blocks=annual,
         comparisons=comparisons,isolated_artifacts_disabled=4,selected_new_candidate=candidates[0]['key'] if candidates else None,
         target_historical_candidate_found=bool(candidates),goal_complete=False,independent_oos=False,production_eligible=False,
         new_factor_analysis_calls=0,allocation_only=True,new_market_requests=0,new_dividend_requests=0,new_corporate_action_requests=0,
         economic_rules_retuned=False,orders_submitted=0,services_changed=0))
    for a in audits:print(a['policy'],a['cost'],f"CAGR{a['calendar_cagr']:.4%} DD{a['max_drawdown']:.4%}",flush=True)


if __name__=='__main__':main()
