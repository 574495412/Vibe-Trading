"""Native Registry, equal combinations, dividend labels and factor analysis."""
import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

from common import HERE, ROOT, read, save, sha
sys.path.insert(0,str(ROOT/'agent'))
from backtest.dividend_features import dividend_holding_labels
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch;out.mkdir(parents=True,exist_ok=False)
    frozen=read(HERE/'protocol.json');rules=frozen['account']
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    admission=read(HERE/'source_admission.json');hashes={}
    for file,digest in admission['source_hashes'].items():
        assert sha(file)==digest,file;hashes[file]=digest
    assert admission['calendar_prefix_causality_passed'] and admission['unique_issuer_years']==70
    src=HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23'
    features=read(src/'features_prepared.json');folder=Path(features['features_path']);members=features['members']
    for file,digest in features['input_hashes'].items():assert sha(file)==digest,file;hashes[file]=digest
    close=pd.read_csv(folder/'cash_reinvestment_feature.csv',index_col=0,parse_dates=True)
    segments=pd.read_csv(folder/'segments.csv',index_col=0,parse_dates=True)
    raw={s:pd.read_csv(file,index_col=0,parse_dates=True) for s,file in features['native_paths'].items()}
    source=HERE.parent/'hk_filing_multifactor_native_20261111_v1/runtime/inputs_v4/prepared.json'
    old=read(source)['markets']['HK'];assert sha(old['base_config'])==old['base_config_sha256']
    cfg=deepcopy(read(old['base_config']));cfg.pop('artifact_id',None);cfg.pop('bench_type',None)
    assert cfg['evaluation_start_date']==rules['start'] and cfg['end_date']==rules['end']
    decisions=pd.DatetimeIndex(old['calendars']['monthly']['decisions'])
    executions=close.index[close.index.get_indexer(decisions)+1]
    assert list(executions.strftime('%Y-%m-%d'))==old['calendars']['monthly']['executions']
    assert len(decisions)==69 and cfg['hk_all_in_fee_bps']==50 and cfg['initial_cash']==100000
    admitted=Path(admission['statements_path']).parent
    q=pd.read_csv(admitted/'fund_roa_monthly.csv',index_col=0,parse_dates=True)
    i=pd.read_csv(admitted/'fund_asset_growth_monthly.csv',index_col=0,parse_dates=True)
    assert q.index.equals(decisions) and i.index.equals(decisions) and set(q.columns)==set(members)
    eligible=pd.DataFrame({s:raw[s].active.eq(1)&raw[s].core_member.eq(1) for s in members})
    eligible &= segments[members].eq(segments[members].shift(252)) & segments[members].ge(0)
    eligible=eligible.reindex(decisions)
    registry=Registry();assert not registry.health()['failed']
    raw_components={
        'momentum':registry.compute('core_momentum_252_21',{'close':close[members], 'cash_dividend':close[members]*0,'split_ratio':close[members]*0+1}).reindex(decisions),
        'roa':registry.compute('fund_roa',{'fund:roa':q[members]}),
        'investment':registry.compute('fund_asset_growth',{'fund:asset_growth':i[members]}),
    }
    common=eligible.copy()
    for component in raw_components.values():common &= component.notna()
    components={k:v.where(common).rename_axis(index=None,columns=None) for k,v in raw_components.items()}
    ranks={k:v.rank(axis=1,pct=True) for k,v in components.items()}
    scores={'momentum':ranks['momentum'],
            'momentum_roa':combine_factors({k:ranks[k] for k in ['momentum','roa']},method='equal',standardize=False).composite.where(common),
            'momentum_roa_investment':combine_factors(ranks,method='equal',standardize=False).composite.where(common)}
    pd.testing.assert_frame_equal(scores['momentum_roa'],((ranks['momentum']+ranks['roa'])/2).where(common))
    np.testing.assert_allclose(scores['momentum_roa_investment'],sum(ranks.values())/3,equal_nan=True,atol=1e-14)
    correlations={a+'_'+b:float(components[a].corrwith(components[b],axis=1,method='spearman').mean()) for a,b in [('momentum','roa'),('momentum','investment'),('roa','investment')]}
    assert all(abs(v)<.99 for v in correlations.values()),'Duplicate component; stop before economics'
    ends=pd.Series([*decisions[1:],pd.Timestamp(rules['end'])],index=decisions)
    spans=pd.Series(close.index.get_indexer(ends)-close.index.get_indexer(decisions),index=decisions)
    labels=pd.DataFrame(np.nan,index=decisions,columns=members);censoring=[]
    for symbol in members:
        events=[e for e in cfg['hk_corporate_actions'] if e['symbol']==symbol]
        for horizon in sorted(map(int,spans.unique())):
            result=dividend_holding_labels(raw[symbol],symbol=symbol,
                events=[e for e in events if e['kind']=='dividend'],
                non_dividend_events=[e for e in events if e['kind']!='dividend'],
                fx_observations=cfg['hk_dividend_fx_observations'],horizon=horizon,max_fx_age_days=14)
            dates=spans.index[spans.eq(horizon)];labels.loc[dates,symbol]=result.values.reindex(dates)
            censoring.extend(r for r in result.censoring if pd.Timestamp(r['observation_date']) in dates)
    save(out/'label_censoring.json',censoring)
    split=pd.Timestamp(rules['replay_split']);masks={'all':pd.Series(True,index=decisions),'train':ends.lt(split),'replay':pd.Series(decisions>=split,index=decisions)}
    receipts=[]
    for split_name,mask in masks.items():
        target=out/'diagnostics'/split_name;target.mkdir(parents=True)
        for name,value in {**{'raw_'+k:v for k,v in components.items()},**scores}.items():
            observed=value.loc[mask].where(labels.loc[mask].notna());returns=labels.loc[mask].where(observed.notna())
            f=target/(name+'.csv');r=target/(name+'_returns.csv');observed.to_csv(f);returns.to_csv(r)
            artifact=target/'artifacts'/name
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(f),return_csv=str(r),output_dir=str(artifact),n_groups=5))
            error=0.
            if result.get('status')=='ok':
                x=pd.read_csv(f,index_col=0,parse_dates=True);y=pd.read_csv(r,index_col=0,parse_dates=True)
                for day,ic in pd.read_csv(artifact/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0].items():
                    valid=x.loc[day].notna()&y.loc[day].notna();error=max(error,abs(ic-spearmanr(x.loc[day,valid],y.loc[day,valid]).statistic))
                assert error<1e-10
            receipts.append(dict(factor=name,split=split_name,result=result,independent_ic_error=error,
                                 factor_csv=str(f),factor_sha256=sha(f),return_csv=str(r),return_sha256=sha(r)))
    protocol=dict(frozen_protocol_sha256=sha(HERE/'protocol.json'),factor_ids=frozen['factors'],
                  markets={'HK':rules},native_account_horizons=['monthly'],costs=['standard','stress'],
                  claim_scenarios=rules['claim_scenarios'],replacement_limit=rules['elective_replacement_limit'],
                  policy_overrides={'benchmark':{'top_k':1,'budget':1.}},
                  research_sources=frozen['publication_references'],
                  policies={'momentum':'Common M/Q/I eligible percentile momentum control',
                            'momentum_roa':'Equal native percentiles of momentum and annual consolidated closing-assets ROA',
                            'momentum_roa_investment':'Equal native percentiles of momentum, ROA and negative asset growth',
                            'benchmark':'Native2800.HK cash account'},
                  limitations=['Fixed ten stock cohort; sector-correlated annual profitability; not independent OOS',
                               'Current source document/metadata vintage; historical withdrawals/revisions/custody not certified',
                               'Native HK timed dividend/corporate action research contract; unsupported held actions must fail',
                               'No orders/deployment/service changes; no weight or direction rescue'])
    save(out/'protocol.json',protocol)
    fields=[f'score_monthly_{p}' for p in rules['policies']]+['decision_monthly'];sources=[]
    for symbol,original in raw.items():
        frame=original[['open','high','low','close','volume']].loc[cfg['start_date']:cfg['end_date']].copy()
        for policy in rules['policies']:
            if policy=='benchmark':frame[f'score_monthly_{policy}']=pd.Series(1. if symbol==rules['benchmark'] else np.nan,index=decisions)
            else:frame[f'score_monthly_{policy}']=scores[policy][symbol] if symbol in members else np.nan
        frame['decision_monthly']=frame.index.isin(decisions).astype(int)
        file=out/'inputs'/(symbol+'.csv');file.parent.mkdir(exist_ok=True);frame.to_csv(file,index_label='date')
        reread=pd.read_csv(file,index_col=0,parse_dates=True)
        np.testing.assert_allclose(reread[['open','high','low','close','volume']],original.loc[frame.index,['open','high','low','close','volume']],rtol=1e-14,atol=1e-9,equal_nan=True)
        sources.append(dict(symbol=symbol,type='csv',path=str(file),columns={field:field for field in fields}))
    bridge=out/'data_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=sources)))
    save(out/'base_config.json',cfg);save(out/'factor_receipts.json',receipts)
    owners=[HERE/'protocol.json',HERE/'source_admission.json',Path(__file__),HERE/'signal_engine.py',
            ROOT/'agent/backtest/loaders/hk_annual_inputs.py',ROOT/'agent/src/factors/registry.py',
            ROOT/'agent/src/quantlib/combination.py',ROOT/'agent/src/tools/factor_analysis_tool.py',
            source,Path(old['base_config']),folder/'cash_reinvestment_feature.csv',folder/'segments.csv']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in frozen['factors']]
    hashes.update({str(file):sha(file) for file in owners})
    market=dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),input_hashes={s['path']:sha(s['path']) for s in sources},calendars=old['calendars'])
    save(out/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),markets={'HK':market},source_and_input_hashes=hashes))
    save(HERE/'screen_summary.json',dict(calls=len(receipts),results=receipts,monthly_decisions=69,
         common_eligible_min=int(common.sum(axis=1).min()),common_eligible_max=int(common.sum(axis=1).max()),
         common_eligible_cells=int(common.sum().sum()),rank_correlations=correlations,
         native_financial_prefix_check=admission['calendar_prefix_causality_passed'],independent_oos=False))
    print('PREPARED',len(receipts),'native diagnostics;',int(common.sum().sum()),'common eligible cells',flush=True)


if __name__=='__main__':main()
