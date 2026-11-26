"""Native Registry/factor_analysis inputs; native cash owner remains account source."""
from copy import deepcopy
import argparse
import ast
import importlib.util
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml
import exchange_calendars as xcals
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool
from backtest.loaders.monthly_ff3_inputs import read_french_monthly,prepare_monthly_ff3_inputs
from backtest.engines.global_equity import GlobalEquityEngine


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch;out.mkdir(parents=True,exist_ok=False);protocol=read(HERE/'protocol.json');study=HERE.parent;hashes={};transitions=[]
    before=read(HERE/'protocol_metadata_fix.json');assert before['current_protocol_sha256']==sha(HERE/'protocol.json')
    for r in read(HERE/'sources.json')['receipts']:assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256']
    old=study/'acceleration_filing_revalidation_20261111_v1/runtime/inputs_v1';oldprep=read(old/'prepared.json');item=deepcopy(oldprep['markets']['US'])
    for p,h in {**oldprep['source_and_input_hashes'],**item['input_hashes']}.items():
        if sha(p)!=h:
            assert p==str(ROOT/'agent/src/factors/zoo/core/filing_response_excess_return.py'),p
            archive=study/'hk_filing_multifactor_native_20261111_v1/runtime/owner_sources/filing_response_excess_return.py';assert sha(archive)==h
            def definitions(path):return [ast.dump(n,include_attributes=False) for n in ast.parse(Path(path).read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.Import,ast.ImportFrom))]
            assert definitions(archive)==definitions(p)
            transitions.append(dict(owner=p,old_sha256=h,current_sha256=sha(p),old_archive=str(archive),numeric_definitions_ast_equal=True,reason='Existing HK metadata extension; old seal preserved'))
            hashes[str(archive)]=h
        hashes[p]=sha(p)
    hashes[str(old/'prepared.json')]=sha(old/'prepared.json');save(out/'source_transition.json',transitions)
    cfg=read(item['base_config']);assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256'];hashes[item['base_config']]=item['base_config_sha256'];hashes[item['bridge']]=item['bridge_sha256']
    source_dir=study/'high52_momentum_native_20261106_v1/inputs/US';close_path=source_dir/'total_return.csv';reference_path=source_dir/'factors/MOM.csv';close=pd.read_csv(close_path,index_col=0,parse_dates=True);reference=pd.read_csv(reference_path,index_col=0,parse_dates=True);assert len(close.columns)==495
    initial=study/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1';meta=read(initial/'candidate_inputs.json')['acceleration_filing'];spy_path=next(Path(p) for p in meta['extra_input_hashes'] if p.endswith('/inputs/SPY.US.csv'));assert sha(spy_path)==meta['extra_input_hashes'][str(spy_path)];spy=pd.read_csv(spy_path,index_col=0,parse_dates=True).total_return;hashes[str(spy_path)]=sha(spy_path)
    manifest_path=initial/'filing_event_manifest.json';manifest=read(manifest_path);helper_path=study/'topk_dropout_native_20261106_v1/filing_response.py';spec=importlib.util.spec_from_file_location('pinned_filing_endpoints',helper_path);helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    calendar=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-01-15');decisions=reference.index[(reference.index>='2023-12-29')&(reference.index<='2026-08-31')];executions=[str(calendar.next_session(d).date()) for d in decisions];assert len(decisions)==33 and executions[0]=='2024-01-02'
    early=study/'early_corporate_actions_native_20261111_v1/catalog.json';adjustments=read(early)['price_adjustments'];actions=[dict(symbol=e['symbol'],date=e['date'],kind='price_adjustment') for e in adjustments]+[e for e in cfg['us_corporate_actions'] if e['kind']!='dividend'];save(out/'nonordinary_action_mask.json',actions)
    french_path=HERE/'runtime/sources_v1/ff_monthly.zip';french=read_french_monthly(french_path);monthly_panel,monthly_return,receipt=prepare_monthly_ff3_inputs(close,french,nonordinary_actions=actions);save(out/'monthly_input_contract.json',receipt)
    monthly_folder=out/'monthly';monthly_folder.mkdir();
    for name,frame in {**monthly_panel,'monthly_return':monthly_return}.items():frame.to_csv(monthly_folder/(name+'.csv'),index_label='date')
    reg=Registry();factor=reg.compute('core_ff3_residual_momentum_36_11',monthly_panel);factor.to_csv(monthly_folder/'residual_score.csv',index_label='date')
    def at_decisions(frame):
        frame=frame.copy();frame.index=frame.index.to_period('M');result=frame.reindex(decisions.to_period('M'));result.index=decisions;return result
    residual=at_decisions(factor)
    momentum=reg.compute('core_momentum_252_21',{'close':close,'cash_dividend':close*0,'split_ratio':close*0+1}).reindex(decisions).where(reference.reindex(decisions).notna())
    acceleration=reg.compute('core_momentum_acceleration_231_21',{'close':close}).reindex(decisions).where(reference.reindex(decisions).notna())
    common=momentum.notna()&acceleration.notna()&residual.notna();assert common.sum(axis=1).min()>=10
    m,a,r=[f.where(common) for f in [momentum,acceleration,residual]]
    admitted_manifest={symbol:[e for e in events if pd.Timestamp(e['decision']) in decisions] for symbol,events in manifest.items()}
    filing=reg.compute('core_filing_response_excess_return',helper.window_panels(close,spy,m,admitted_manifest)).reindex_like(m).where(common)
    ranks={name:frame.rank(axis=1,pct=True) for name,frame in {'m':m,'a':a,'r':r,'f':filing}.items()}
    price=(2*ranks['m']+ranks['a'])/3;base=combine_factors({'price':price,'filing':ranks['f']},method='equal',standardize=False).composite
    scores=dict(momentum=ranks['m'],residual=ranks['r'],momentum_residual=combine_factors({'m':ranks['m'],'r':ranks['r']},method='equal',standardize=False).composite,combined=base,combined_residual=combine_factors({'base':base,'r':ranks['r']},method='equal',standardize=False).composite)
    for frame in scores.values():assert frame.notna().equals(common)
    # Same-period source labels are diagnostics, never an independent account.
    maturities=list(decisions[1:])+[pd.Timestamp('2026-09-30')];labels=pd.DataFrame(np.nan,index=decisions,columns=close.columns)
    masked_months={(e['symbol'],pd.Timestamp(e['date']).to_period('M')) for e in actions}
    for date,end in zip(decisions,maturities,strict=True):
        period=end.to_period('M');valid=monthly_return.loc[monthly_return.index.to_period('M')==period].iloc[0];labels.loc[date]=valid
        for symbol in close:
            if (symbol,period) in masked_months:labels.loc[date,symbol]=np.nan
    labels=labels.where(common)
    # Independently check the monthly source label endpoints; no label crosses
    # the train/replay boundary because splits use the holding/execution month.
    label_error=0.
    for date,end in zip(decisions,maturities,strict=True):
        expected=close.loc[end]/close.loc[date]-1;valid=labels.loc[date].notna();error=(labels.loc[date,valid]-expected[valid]).abs();label_error=max(label_error,float(error.max()))
    assert label_error<1e-10
    splits={'all':np.ones(33,dtype=bool),'train':pd.to_datetime(executions)<'2025-01-01','replay':pd.to_datetime(executions)>='2025-01-01'};assert sum(splits['train'])==12 and sum(splits['replay'])==21
    components=dict(raw_momentum=m,raw_acceleration=a,raw_filing=filing,raw_residual=r);panels={**components,**scores};receipts=[];group_receipts=[]
    for split,chosen in splits.items():
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);return_path=folder/'returns.csv';labels.loc[chosen].to_csv(return_path,index_label='date')
        for name,frame in panels.items():
            path=folder/(name+'.csv');frame.where(labels.notna()).loc[chosen].to_csv(path,index_label='date');artifact=folder/'artifacts'/name;result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(return_path),output_dir=str(artifact),n_groups=5));assert result['status']=='ok',result
            used=pd.read_csv(path,index_col=0,parse_dates=True);outcome=pd.read_csv(return_path,index_col=0,parse_dates=True);series=pd.read_csv(artifact/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            for date,value in series.items():
                valid=used.loc[date].notna()&outcome.loc[date].notna();expected=spearmanr(used.loc[date,valid],outcome.loc[date,valid]).statistic;assert abs(value-expected)<1e-10 or (pd.isna(value) and pd.isna(expected))
            group=pd.read_csv(artifact/'group_equity.csv',index_col=0);assert len(group)==sum(chosen) and len(group.columns)==5
            receipts.append(dict(factor=name,split=split,result=result,factor_csv=str(path),return_csv=str(return_path)));group_receipts.append(dict(factor=name,split=split,path=str(artifact/'group_equity.csv'),sha256=sha(artifact/'group_equity.csv'),final=group.iloc[-1].to_dict()))
    # Change all later stock and FF inputs; earlier residual scores must survive.
    perturbed={k:v.copy() for k,v in monthly_panel.items()}
    for frame in perturbed.values():frame.loc['2025-01-01':]*=3
    alternate=reg.compute('core_ff3_residual_momentum_36_11',perturbed);pd.testing.assert_frame_equal(factor.loc[:'2024-12-31'],alternate.loc[:'2024-12-31'])
    # Attach already validated known cash principal contracts to every policy.
    cash=study/'known_cash_merger_native_20261111_v1';contracts=read(cash/'known_cash_contracts.json')
    cfg['us_corporate_actions']=[dict(e,**contracts[e['symbol']]) if e['symbol'] in contracts and e['kind']=='merger' else e for e in cfg['us_corporate_actions']]
    cfg.update(start_date='2023-12-29',evaluation_start_date='2024-01-02',end_date='2026-09-30',rebalance_mask=executions)
    GlobalEquityEngine(cfg,market='us')
    fields=[f'score_monthly_{p}' for p in protocol['markets']['US']['policies']]+['decision_monthly'];entries=[]
    for source in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        assert sha(source['path'])==item['input_hashes'][source['path']];raw=pd.read_csv(source['path'],index_col=0,parse_dates=True)[['open','high','low','close','volume']].loc['2023-12-29':'2026-09-30'].copy();symbol=source['symbol']
        for policy in protocol['markets']['US']['policies']:
            raw[f'score_monthly_{policy}']=(1. if symbol=='SPY.US' else np.nan) if policy=='benchmark' else scores[policy][symbol].reindex(raw.index) if symbol in scores[policy] else np.nan
        raw['decision_monthly']=raw.index.isin(decisions).astype(int);path=out/'inputs'/(symbol+'.csv');path.parent.mkdir(exist_ok=True);raw.to_csv(path,index_label='date');entries.append(dict(symbol=symbol,type='csv',path=str(path),columns={n:n for n in fields}))
    bridge=out/'data_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries)));config=out/'base_config.json';save(config,cfg)
    for path in [close_path,reference_path,manifest_path,helper_path,early,cash/'known_cash_contracts.json',cash/'sources.json']+[HERE/n for n in ['protocol.json','sources.json','source_review.json','freeze_receipt.json','protocol_metadata_fix.json','prepare.py','signal_engine.py','audit_cash.py','target_audit.py']]+[ROOT/p for p in ['agent/src/factors/zoo/core/ff3_residual_momentum_36_11.py','agent/backtest/loaders/monthly_ff3_inputs.py','agent/src/factors/registry.py','agent/src/tools/factor_analysis_tool.py','agent/src/quantlib/combination.py']]:hashes[str(path)]=sha(path)
    for source in read(cash/'sources.json'):
        if source.get('path'):assert sha(source['path'])==source['sha256'];hashes[source['path']]=source['sha256']
    for frame_path in monthly_folder.glob('*.csv'):hashes[str(frame_path)]=sha(frame_path)
    item=dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(config),base_config_sha256=sha(config),input_hashes={e['path']:sha(e['path']) for e in entries},calendars={'monthly':dict(decisions=[str(d.date()) for d in decisions],executions=executions)})
    save(out/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=hashes,markets={'US':item}));save(out/'protocol.json',protocol);save(out/'factor_receipts.json',receipts)
    save(HERE/'screen_summary.json',dict(calls=len(receipts),results=receipts,common_eligible_min=int(common.sum(axis=1).min()),common_eligible_max=int(common.sum(axis=1).max()),common_eligible_median=float(common.sum(axis=1).median()),label_error=label_error,label_valid_cells=int(labels.notna().sum().sum()),decisions=33,train=12,replay=21,raw_residual_momentum_mean_rank_correlation=float(m.rank(axis=1).corrwith(r.rank(axis=1),axis=1).mean()),future_perturbation_passed=True,independent_oos=False));save(HERE/'group_evaluation.json',group_receipts)
    print('PREPARED',len(entries),'sources',len(receipts),'factor_analysis calls',flush=True)

if __name__=='__main__':main()
