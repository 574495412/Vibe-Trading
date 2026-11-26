"""Native annual/proxy input admission and actual Registry/FA;no account math."""
from collections import Counter
from pathlib import Path
import hashlib,json,shutil
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha,panel
from backtest.loaders.annual_operating_inputs import (
    ANNUAL_FORMS,index_annual_operating_filings,index_annual_operating_facts,
    annual_operating_snapshot,
)
from backtest.loaders.industry_peer_inputs import admit_reported_market_proxy
from src.factors.registry import Registry
from screen_stage import finish


def metadata(source,facts_path):
    rows=[]
    for path in source['sources']:
        if path==facts_path:continue
        obj=read(path);columns=obj['filings']['recent']if'filings'in obj else obj
        n=len(columns.get('form',[]));keys=['form','accessionNumber','filingDate','reportDate','acceptanceDateTime']
        if any(len(columns.get(k,[]))!=n for k in keys):raise ValueError('Unaligned original submission arrays')
        for i,form in enumerate(columns['form']):
            if form in ANNUAL_FORMS and columns['filingDate'][i]>='2019-01-01':
                rows.append({k:columns[k][i]for k in keys})
    return rows


def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'research_protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);dates,codes=baseline.index,baseline.columns
    assert baseline.shape==(42,495)and labels.index.equals(dates)and labels.columns.equals(codes)
    nominal=panel(p['inputs']['nominal']);assert nominal.index.equals(dates)and nominal.columns.equals(codes)
    proxy=read(p['inputs']['reported_proxy']);clocks=read(p['inputs']['snapshot_clocks']);members=read(p['inputs']['issuer_plan'])['issuer_members']
    out=HERE/'runtime/analysis';(out/'snapshots').mkdir(parents=True)
    fields={name:baseline*np.nan for name in ['sales','cap']};reasons=Counter();proxy_reasons=Counter()
    records=snapshots=future_issuers=future_rows=0
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        symbols=[name+'.US'for name in names if name+'.US'in codes]
        if not symbols:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'))
        facts_path=next(path for path in source['sources']if path.endswith('/companyfacts.json'))
        facts=read(facts_path)
        # Only sales aliases enter annual interval admission;SGA is not required.
        index={k:v for k,v in index_annual_operating_facts(facts).items()if k[0]=='sales'}
        filings=index_annual_operating_filings(metadata(source,facts_path));proofs={};states=[]
        for day in dates:
            label=str(day.date());asof=clocks[label]['asof']
            annual=annual_operating_snapshot(filings,index,asof=asof);h=digest(annual);proofs[h]=annual
            reasons[annual['reason']]+=1;snapshots+=1
            for symbol in symbols:
                admitted=admit_reported_market_proxy(proxy.get(label,{}).get(cik),symbol=symbol[:-3],asof=asof,
                    source_date=label,nominal_quote=nominal.at[day,symbol])
                proxy_reasons[admitted['reason']]+=1;records+=1
                if annual['sales']is not None:fields['sales'].at[day,symbol]=float(annual['sales'])
                if admitted['status']=='KNOWN_REPORTED_MARKET_PROXY':fields['cap'].at[day,symbol]=float(admitted['value'])
                states.append(dict(decision=label,asof=asof,symbol=symbol,proof_sha256=h,market_proxy=admitted))
        cutoff=str(dates[21].date());asof=clocks[cutoff]['asof']
        original=annual_operating_snapshot(filings,index,asof=asof)
        later=sum(r.get('filed','9999')>cutoff for rows in index.values()for r in rows);future_rows+=later;future_issuers+=later>0
        past={k:[r for r in rows if r.get('filed','9999')<=cutoff]for k,rows in index.items()}
        changed={k:[dict(r,val=999999999999999)if r.get('filed','9999')>cutoff else r for r in rows]for k,rows in index.items()}
        prior_filings=[r for r in filings if pd.Timestamp(r['available_at'])<=pd.Timestamp(asof)]
        assert annual_operating_snapshot(prior_filings,past,asof=asof)==original
        assert annual_operating_snapshot(filings,changed,asof=asof)==original
        save(out/'snapshots'/(cik+'.json'),dict(states=states,proofs=proofs,raw_future_rows=later))
        if number%100==0:print('NATIVE_SALES_ISSUERS',number,flush=True)
        assert shutil.disk_usage(HERE).free>p['storage']['minimum_free_bytes']
    for name,frame in fields.items():frame.to_csv(out/(name+'.csv'))
    pd.testing.assert_frame_equal(fields['sales'],panel(p['inputs']['prior_annual_sales']),check_exact=True)
    pd.testing.assert_frame_equal(fields['cap'],panel(p['inputs']['prior_admitted_proxy']),check_exact=True)
    registry=Registry();mapping={'fund:annual_sales':fields['sales'],'fund:reported_market_proxy':fields['cap']}
    raw=registry.compute(p['factor_id'],mapping).where(baseline.notna());raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv')
    save(HERE/'registry_metadata.json',registry.get(p['factor_id']).meta)
    for end in [dates[10],dates[21],dates[34]]:
        changed={k:v.copy()for k,v in mapping.items()}
        for frame in changed.values():frame.loc[frame.index>end]*=17
        a=registry.compute(p['factor_id'],changed).where(baseline.notna()).loc[:end]
        b=registry.compute(p['factor_id'],{k:v.loc[:end]for k,v in mapping.items()}).where(baseline.loc[:end].notna())
        pd.testing.assert_frame_equal(raw.loc[:end],a,check_exact=True);pd.testing.assert_frame_equal(a,b,check_exact=True)
    save(HERE/'input_verification.json',dict(stock_month_states=records,historical_issuer_snapshots=snapshots,
        annual_reasons=dict(reasons),proxy_reasons=dict(proxy_reasons),raw_finite_cells=int(raw.notna().sum().sum()),
        known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},metadata_error_issuers=0,
        raw_future_checks=len(list((out/'snapshots').glob('*.json'))),issuers_with_actual_future_rows=future_issuers,
        actual_future_rows=future_rows,registry_prefixes=3,prior_sales_and_proxy_panels_exact=True,
        exact_current_market_equity_certified=False,historical_firstseen_certified=False,new_data_requests=0))
    finish(p,fields,raw,labels,dates,codes,registry,out)
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete_native_inputs_Registry_FA',new_accounts=0,new_benches=0))


if __name__=='__main__':main()
