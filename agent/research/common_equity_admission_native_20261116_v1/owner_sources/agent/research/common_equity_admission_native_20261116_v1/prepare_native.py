"""Native selected-year common equity and literal gross-debt input snapshots."""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha,panel
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings,ANNUAL_FORMS
from backtest.loaders.sec_common_equity import index_common_equity_facts,common_equity_snapshot
from backtest.loaders.sec_debt_issuance import index_debt_issuance_facts,annual_debt_issuance_snapshot


def metadata(source,facts_path):
    rows=[]
    for path in source['sources']:
        if path==facts_path:continue
        obj=read(path);columns=obj['filings']['recent']if'filings'in obj else obj
        keys=['form','accessionNumber','filingDate','reportDate','acceptanceDateTime'];n=len(columns.get('form',[]))
        if any(len(columns.get(k,[]))!=n for k in keys):raise ValueError('Unaligned source metadata')
        for i,form in enumerate(columns['form']):
            if form in ANNUAL_FORMS and columns['filingDate'][i]>='2019-01-01':rows.append({k:columns[k][i]for k in keys})
    return rows

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'admission_protocol.json');freeze=read(HERE/'implementation_freeze.json')
    for path,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);cap=panel(p['inputs']['market_proxy'])
    assert baseline.shape==(42,495)and labels.index.equals(baseline.index)and cap.columns.equals(baseline.columns)
    dates=baseline.index;clocks=read(p['inputs']['snapshot_clocks']);members=read(p['inputs']['issuer_plan'])['issuer_members']
    out=HERE/'runtime';(out/'issuers').mkdir(parents=True)
    equity=baseline*np.nan;debt=baseline*np.nan;reasons=Counter();methods=Counter();debt_reasons=Counter()
    selected_states=stock_states=future_issuers=future_rows=prefix_issuers=0
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        symbols=[n+'.US'for n in names if n+'.US'in baseline]
        if not symbols:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'));facts_path=next(s for s in source['sources']if s.endswith('/companyfacts.json'))
        facts=read(facts_path);filings=index_annual_operating_filings(metadata(source,facts_path))
        eq_index=index_common_equity_facts(facts);debt_index=index_debt_issuance_facts(facts);proofs={};states=[]
        for day in dates:
            label=str(day.date());asof=clocks[label]['asof'];common=common_equity_snapshot(filings,eq_index,asof=asof)
            proceeds=annual_debt_issuance_snapshot(common,debt_index,asof=asof)
            proof=dict(common=common,debt=proceeds);key=digest(proof);proofs[key]=proof
            reasons[common['reason']]+=1;debt_reasons[proceeds['reason']]+=1;selected_states+=1
            if common['status']=='KNOWN_COMMON_EQUITY':methods[common['method']]+=1
            for symbol in symbols:
                stock_states+=1
                if common['value']is not None:equity.at[day,symbol]=float(common['value'])
                if proceeds['value']is not None:debt.at[day,symbol]=float(proceeds['value'])
                states.append(dict(symbol=symbol,decision=label,asof=asof,proof_sha256=key))
        cutoff='2024-12-31';asof=clocks[cutoff]['asof'];original=common_equity_snapshot(filings,eq_index,asof=asof)
        original_debt=annual_debt_issuance_snapshot(original,debt_index,asof=asof)
        nfuture=sum(isinstance(r.get('filed'),str)and r['filed']>cutoff for index in [eq_index,debt_index]for rows in index.values()for r in rows)
        future_rows+=nfuture;future_issuers+=nfuture>0
        short_filings=[f for f in filings if pd.Timestamp(f['available_at'])<=pd.Timestamp(asof)]
        changed=[];truncated=[]
        for index in [eq_index,debt_index]:
            changed.append({k:[dict(r,val=10**30)if isinstance(r.get('filed'),str)and r['filed']>cutoff else r for r in rows]for k,rows in index.items()})
            truncated.append({k:[r for r in rows if not(isinstance(r.get('filed'),str)and r['filed']>cutoff)]for k,rows in index.items()})
        for meta,indices in [(filings,changed),(short_filings,truncated)]:
            probe=common_equity_snapshot(meta,indices[0],asof=asof)
            assert probe==original and annual_debt_issuance_snapshot(probe,indices[1],asof=asof)==original_debt
        prefix_issuers+=1
        save(out/'issuers'/(cik+'.json'),dict(states=states,proofs=proofs,actual_future_rows=nfuture))
        if number%100==0:print('NATIVE_COMMON_EQUITY',number,dict(methods),flush=True)
    equity.to_csv(out/'common_equity.csv');debt.to_csv(out/'gross_longterm_proceeds.csv')
    joint=equity.ge(0)&debt.ge(0)&cap.gt(0)&baseline.notna()
    both=joint&labels.notna();zero=(debt.eq(0)&both).sum(axis=1);positive=(debt.gt(0)&both).sum(axis=1)
    save(HERE/'input_verification.json',dict(selected_issuer_months=selected_states,stock_month_states=stock_states,
        common_reasons=dict(reasons),common_methods=dict(methods),debt_reasons=dict(debt_reasons),
        common_known_cells=int(equity.notna().sum().sum()),common_negative_cells=int(equity.lt(0).sum().sum()),
        gross_proceeds_known_cells=int(debt.notna().sum().sum()),joint_current_input_cells=int(joint.sum().sum()),
        joint_label_coverage={str(d.date()):int(both.loc[d].sum())for d in dates},
        known_zero_proceeds_class={str(d.date()):int(zero.loc[d])for d in dates},
        known_positive_proceeds_class={str(d.date()):int(positive.loc[d])for d in dates},
        input_gate_for_frozen_debt_candidate=bool(both.sum(axis=1).ge(50).all()and zero.ge(5).all()and positive.ge(5).all()),
        raw_future_prefix_issuers=prefix_issuers,issuers_with_actual_future_rows=future_issuers,actual_future_fact_rows=future_rows,
        new_Registry_scores=0,new_FA=0,new_accounts=0,new_market_financial_dividend_action_requests=0))
    for path,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete_native_common_equity_and_gross_proceeds_inputs',new_FA=0,new_accounts=0))
    print('NATIVE_COMMON_INPUTS_COMPLETE',int(equity.notna().sum().sum()),int(debt.notna().sum().sum()),
        'joint_min',int(both.sum(axis=1).min()),'class_min',int(zero.min()),int(positive.min()),flush=True)


if __name__=='__main__':main()
