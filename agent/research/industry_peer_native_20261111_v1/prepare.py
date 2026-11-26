"""Prepare source-bound industry ranks and run native factor diagnostics."""
import argparse
from collections import Counter
import csv
import importlib.util
import json
from pathlib import Path
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from backtest.loaders.industry_peer_inputs import prepare_industry_peer_inputs
from backtest.loaders.monthly_ff3_inputs import read_french_monthly,prepare_monthly_ff3_inputs
from backtest.engines.global_equity import GlobalEquityEngine
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch;out.mkdir(parents=True,exist_ok=False)
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    study=HERE.parent;prior=study/'residual_ff3_native_20261111_v1'
    base=prior/'runtime/inputs_v6/prepared.json';prep=read(base);item=prep['markets']['US'];hashes={}
    headers=read(HERE/'header_verification.json');assert headers['issuers_checked']==498
    for file,digest in {**protocol['input_hashes'],**headers['files'],**prep['source_and_input_hashes'],**item['input_hashes']}.items():
        assert sha(file)==digest,file;hashes[file]=digest
    for row in read(HERE/'sources.json')['receipts']:
        if row.get('path'):assert sha(row['path'])==row['sha256'];hashes[row['path']]=row['sha256']
    classes=read(headers['classifications_path']);assert sha(headers['classifications_path'])==headers['classifications_sha256']
    hashes[headers['classifications_path']]=headers['classifications_sha256']
    assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
    cfg=read(item['base_config']);cfg.pop('artifact_id',None);cfg.pop('bench_type',None)
    assert cfg['start_date']=='2023-03-31' and len(cfg['codes'])==503
    prices=study/'high52_momentum_native_20261106_v1/inputs/US';close_path=prices/'total_return.csv';reference_path=prices/'factors/MOM.csv'
    close=pd.read_csv(close_path,index_col=0,parse_dates=True);reference=pd.read_csv(reference_path,index_col=0,parse_dates=True)
    assert close.shape[1]==495
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-01-15')
    decisions=reference.index[(reference.index>='2023-03-31')&(reference.index<='2026-08-31')]
    executions=[str(cal.next_session(d).date()) for d in decisions];assert len(decisions)==42 and executions[0]=='2023-04-03'
    # Reuse the native complete-session-grid TR construction and independently
    # check it against the prior frozen monthly input bytes. FF3 extras are
    # deliberately not consumed by the new industry factor.
    prior_monthly=prior/'runtime/inputs_v4/monthly';action_path=prior/'runtime/inputs_v4/nonordinary_action_mask.json'
    ff=prior/'runtime/sources_v1/ff_monthly.zip';actions=read(action_path)
    native,monthly_returns,calendar_receipt=prepare_monthly_ff3_inputs(close,read_french_monthly(ff),nonordinary_actions=actions)
    for frame,name in [(native['close'],'close.csv'),(monthly_returns,'monthly_return.csv')]:
        original=pd.read_csv(prior_monthly/name,index_col=0,parse_dates=True)
        pd.testing.assert_frame_equal(frame,original,check_names=False,check_freq=False,rtol=1e-14,atol=1e-14)
        hashes[str(prior_monthly/name)]=sha(prior_monthly/name)
    monthly_clocks=pd.Series([cal.session_close(cal.date_to_session(day,direction='previous'))+pd.Timedelta(minutes=15) for day in monthly_returns.index],index=monthly_returns.index)
    anchor_path=study/'broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json'
    members={s+'.US':dict(cik=r['issuer_cik'],historical_symbol=s) for s,r in read(anchor_path)['members'].items() if r['issuer_cik']}
    assert set(close.columns)<=set(members),'Unexpected unmapped price label; preserve and investigate'
    cap_path=study/'reported_shares_inputs_20261105_v1/features.json';caps=read(cap_path)
    panels,input_audit=prepare_industry_peer_inputs(native['close'],monthly_returns,decision_clocks=monthly_clocks,
                                                    security_members=members,classifications=classes,market_value_snapshots=caps)
    save(out/'input_audit.json',input_audit)
    pdir=out/'monthly';pdir.mkdir()
    for name,frame in panels.items():frame.to_csv(pdir/(name+'.csv'),index_label='date');hashes[str(pdir/(name+'.csv'))]=sha(pdir/(name+'.csv'))
    registry=Registry();assert not registry.health()['failed']
    industry=registry.compute('core_sec_industry_momentum_5m',panels)
    # Scalar audit of the actual group estimator and recipient admission. For
    # each group compute compound return by explicit product of five values.
    maximum=0.;checked=0;unknown_checked=0;group_details=[]
    for n,day in enumerate(industry.index):
        if day.to_period('M') not in decisions.to_period('M'):continue
        groups=panels['industry_code'].loc[day];weight=panels['market_value_proxy'].loc[day]
        for code in sorted(groups.dropna().unique()):
            names=groups.index[groups.eq(code)];peers=[]
            for s in names:
                rs=panels['monthly_total_return'].iloc[n-5:n][s].tolist()
                w=weight[s]
                if len(rs)==5 and all(np.isfinite(rs)) and np.isfinite(w) and w>0:
                    gross=1.
                    for r in rs:gross*=1+r
                    peers.append((w,gross-1))
            supported=len(peers)>=5 and len(peers)*5>=len(names)*4
            v=sum(w*m for w,m in peers)/sum(w for w,m in peers) if supported else None
            group_details.append(dict(month=str(day.to_period('M')),sic2=f'{int(code):02d}',members=len(names),valid_peers=len(peers),supported=supported))
            for s in names:
                recipient=all(np.isfinite(panels[k].at[day,s]) for k in panels)
                actual=industry.at[day,s]
                if v is None or not recipient:assert pd.isna(actual);unknown_checked+=1
                else:
                    assert np.isfinite(actual),(day,s,code,v)
                    maximum=max(maximum,abs(actual-v));checked+=1
    assert maximum<1e-12 and checked>0
    save(out/'group_peer_coverage.json',group_details)
    change={k:v.copy() for k,v in panels.items()};change['monthly_total_return'].loc['2025-01-01':]*=.25
    change['market_value_proxy'].loc['2025-01-01':,change['market_value_proxy'].columns[0]]*=3
    alternate=registry.compute('core_sec_industry_momentum_5m',change)
    pd.testing.assert_frame_equal(industry.loc[:'2024-12-31'],alternate.loc[:'2024-12-31'])
    industry.to_csv(pdir/'industry_score.csv',index_label='date')
    def at_decisions(frame):
        frame=frame.copy();frame.index=frame.index.to_period('M');result=frame.reindex(decisions.to_period('M'));result.index=decisions;return result
    p=at_decisions(industry)
    m=registry.compute('core_momentum_252_21',dict(close=close,cash_dividend=close*0,split_ratio=close*0+1)).reindex(decisions).where(reference.reindex(decisions).notna())
    a=registry.compute('core_momentum_acceleration_231_21',dict(close=close)).reindex(decisions).where(reference.reindex(decisions).notna())
    common=m.notna()&a.notna()&p.notna();assert common.sum(axis=1).min()>=10
    m,a,p=[f.where(common) for f in [m,a,p]]
    initial=study/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1';meta=read(initial/'candidate_inputs.json')['acceleration_filing']
    spy_path=next(Path(path) for path in meta['extra_input_hashes'] if path.endswith('/inputs/SPY.US.csv'))
    assert sha(spy_path)==meta['extra_input_hashes'][str(spy_path)];spy=pd.read_csv(spy_path,index_col=0,parse_dates=True).total_return
    manifest_path=initial/'filing_event_manifest.json';manifest=read(manifest_path)
    helper_path=study/'topk_dropout_native_20261106_v1/filing_response.py';spec=importlib.util.spec_from_file_location('source_filing_endpoints',helper_path)
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    filtered={symbol:[e for e in events if pd.Timestamp(e['decision']) in decisions] for symbol,events in manifest.items()}
    f=registry.compute('core_filing_response_excess_return',helper.window_panels(close,spy,m,filtered)).reindex_like(m).where(common)
    ranks={k:v.rank(axis=1,pct=True) for k,v in dict(m=m,a=a,p=p,f=f).items()}
    price=(2*ranks['m']+ranks['a'])/3
    b=combine_factors({'price':price,'filing':ranks['f']},method='equal',standardize=False).composite
    scores=dict(momentum=ranks['m'],industry=ranks['p'],combined=b,
                momentum_industry=combine_factors({'m':ranks['m'],'p':ranks['p']},method='equal',standardize=False).composite,
                combined_industry=combine_factors({'b':b,'p':ranks['p']},method='equal',standardize=False).composite)
    for frame in scores.values():assert frame.notna().equals(common)
    corr=float(m.corrwith(p,axis=1,method='spearman').mean());assert abs(corr)<.99
    maturities=list(decisions[1:])+[pd.Timestamp('2026-09-30')]
    labels=pd.DataFrame(np.nan,index=decisions,columns=close.columns)
    label_error=0.
    for day,end in zip(decisions,maturities,strict=True):
        labels.loc[day]=monthly_returns.loc[end.to_period('M').end_time.normalize()]
        valid=labels.loc[day].notna();expected=close.loc[end]/close.loc[day]-1
        if valid.any():label_error=max(label_error,float((labels.loc[day,valid]-expected[valid]).abs().max()))
    assert label_error<1e-10;labels=labels.where(common)
    splits={'all':np.ones(42,dtype=bool),'train':pd.to_datetime(executions)<'2025-01-01','replay':pd.to_datetime(executions)>='2025-01-01'}
    assert sum(splits['train'])==sum(splits['replay'])==21
    receipts=[];group_receipts=[]
    for split,chosen in splits.items():
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);rp=folder/'returns.csv';labels.loc[chosen].to_csv(rp,index_label='date')
        for name,frame in {**dict(raw_momentum=m,raw_acceleration=a,raw_filing=f,raw_industry=p),**scores}.items():
            path=folder/(name+'.csv');frame.where(labels.notna()).loc[chosen].to_csv(path,index_label='date')
            artifact=folder/'artifacts'/name
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(rp),output_dir=str(artifact),n_groups=5));assert result['status']=='ok',result
            x=pd.read_csv(path,index_col=0,parse_dates=True);y=pd.read_csv(rp,index_col=0,parse_dates=True)
            series=pd.read_csv(artifact/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            for day,value in series.items():
                valid=x.loc[day].notna()&y.loc[day].notna();expected=spearmanr(x.loc[day,valid],y.loc[day,valid]).statistic
                assert abs(value-expected)<1e-10 or (pd.isna(value) and pd.isna(expected))
            group=pd.read_csv(artifact/'group_equity.csv',index_col=0);assert len(group)==sum(chosen) and len(group.columns)==5
            receipts.append(dict(factor=name,split=split,result=result,factor_csv=str(path),return_csv=str(rp)))
            group_receipts.append(dict(factor=name,split=split,path=str(artifact/'group_equity.csv'),sha256=sha(artifact/'group_equity.csv'),final=group.iloc[-1].to_dict()))
    cfg.update(evaluation_start_date='2023-04-03',rebalance_mask=executions)
    assert cfg['end_date']=='2026-09-30' and cfg['initial_cash']==10000
    GlobalEquityEngine(cfg,market='us')
    fields=[f'score_monthly_{p}' for p in protocol['markets']['US']['policies']]+['decision_monthly'];entries=[];quote_cells=0
    for src in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        original=pd.read_csv(src['path'],index_col=0,parse_dates=True)[['open','high','low','close','volume']];symbol=src['symbol'];raw=original.copy()
        for policy in protocol['markets']['US']['policies']:
            raw[f'score_monthly_{policy}']=(pd.Series(1. if symbol=='SPY.US' else np.nan,index=decisions).reindex(raw.index) if policy=='benchmark' else scores[policy][symbol].reindex(raw.index) if symbol in scores[policy] else np.nan)
        raw['decision_monthly']=raw.index.isin(decisions).astype(int)
        target=out/'quotes'/(symbol+'.csv');target.parent.mkdir(exist_ok=True)
        # Preserve original quote tokens; do not reserialize source OHLCV
        # floats through a second decimal parser just to append new scores.
        with Path(src['path']).open(newline='') as src_file,target.open('w',newline='') as dst_file:
            reader=csv.DictReader(src_file);writer=csv.DictWriter(dst_file,fieldnames=['date','open','high','low','close','volume',*fields]);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row['date']);entry={k:row[k] for k in ['date','open','high','low','close','volume']}
                for field in fields:
                    value=raw.at[day,field];entry[field]=('' if pd.isna(value) else int(value) if field=='decision_monthly' else repr(float(value)))
                writer.writerow(entry)
        roundtrip=pd.read_csv(target,index_col=0,parse_dates=True)[['open','high','low','close','volume']]
        pd.testing.assert_frame_equal(roundtrip,original,check_exact=True);quote_cells+=original.size
        entries.append(dict(symbol=symbol,type='csv',path=str(target),columns={k:k for k in fields}))
    bridge=out/'data_bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries)))
    save(out/'base_config.json',cfg);save(out/'protocol.json',protocol);save(out/'factor_receipts.json',receipts)
    owners=[Path(__file__),HERE/'protocol.json',HERE/'native_contract_review.json',HERE/'signal_engine.py',
            HERE/'header_verification.json',HERE/'proxy_quote_alignment.json',HERE/'sources.json',base,
            Path(item['base_config']),Path(item['bridge']),close_path,reference_path,spy_path,manifest_path,helper_path,action_path,ff,cap_path,
            ROOT/'agent/backtest/loaders/industry_peer_inputs.py',ROOT/'agent/backtest/loaders/sec_filing_headers.py',
            ROOT/'agent/src/factors/registry.py',ROOT/'agent/src/quantlib/combination.py',ROOT/'agent/src/tools/factor_analysis_tool.py']
    owners += [Path(importlib.util.find_spec(registry.get(name).module_path).origin) for name in protocol['factor_ids']]
    hashes.update({str(file):sha(file) for file in owners})
    market=dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
                input_hashes={s['path']:sha(s['path']) for s in entries},calendars={'monthly':{'decisions':list(decisions.strftime('%Y-%m-%d')),'executions':executions}})
    save(out/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),markets={'US':market},source_and_input_hashes=hashes))
    save(HERE/'group_evaluation.json',group_receipts)
    save(HERE/'screen_summary.json',dict(calls=len(receipts),results=receipts,common_eligible_min=int(common.sum(axis=1).min()),
        common_eligible_max=int(common.sum(axis=1).max()),common_eligible_median=float(common.sum(axis=1).median()),common_eligible_cells=int(common.sum().sum()),
        label_error=label_error,label_valid_cells=int(labels.notna().sum().sum()),decisions=42,train=21,replay=21,
        raw_industry_momentum_mean_rank_correlation=corr,future_perturbation_passed=True,industry_scalar_cells=checked,
        industry_unknown_cells_checked=unknown_checked,industry_scalar_error=maximum,quote_cells_exact=quote_cells,
        monthly_return_receipt=calendar_receipt,proxy_unknown_reasons=dict(Counter(r.get('proxy_unknown_reason') for r in input_audit if r.get('proxy_unknown_reason'))),independent_oos=False))
    print('PREPARED',len(receipts),'native diagnostics;',int(common.sum().sum()),'common eligibility cells',flush=True)


if __name__=='__main__':main()
