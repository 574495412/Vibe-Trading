"""Native annual snapshots and Registry source GP; no account simulator."""
from collections import Counter
from pathlib import Path
import hashlib,json

import numpy as np
import pandas as pd

from common import HERE,read,save,sha,panel
from research.reported_shares_inputs_20261105_v1.build import filings
from backtest.loaders.annual_gross_profit_inputs import (
    index_annual_operating_filings,index_annual_gross_profit_facts,
    annual_gross_profit_snapshot,admitted_source_sic,
)
from src.factors.registry import Registry


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
    assert not (HERE/'runtime').exists()
    p=read(HERE/'protocol.json')
    for path,digest_value in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest_value,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    for k,path in paths.items():assert sha(path)==p['inputs'][k]['sha256'],path
    source_anchor=read(HERE/'sec_source_freeze.json')
    for path,digest_value in source_anchor.items():assert sha(path)==digest_value,path
    base=panel(paths['baseline']);dates=base.index;codes=base.columns
    assert base.shape==(42,495)
    classification=read(paths['classifications']);header_receipt=read(paths['header_receipt'])
    assert sha(paths['classifications'])==header_receipt['classifications_sha256']
    for path,digest_value in header_receipt['files'].items():assert sha(path)==digest_value,path
    members=read(paths['members'])['issuer_members'];identity={s[0]+'.US':cik for cik,s in members.items()if len(s)==1}
    assert codes.isin(identity).all()
    out=HERE/'runtime';(out/'issuers').mkdir(parents=True)
    fields={key:base*np.nan for key in ['fund:gp_sales','fund:gp_cogs','fund:gp_assets','gp_source_sic']}
    dependencies=dict(header_receipt['files']);counts=Counter();prefix_count=future_rows=future_issuers=0
    import exchange_calendars as xcals
    calendar=xcals.get_calendar('XNYS',start=dates[0]-pd.Timedelta(days=10),end=dates[-1]+pd.Timedelta(days=10))
    for i,symbol in enumerate(codes,1):
        cik=identity[symbol];folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        metadata=filings(folder,dependencies)
        facts_path=folder/'companyfacts.json';receipt=read(folder/'companyfacts.json.receipt.json')
        assert receipt['status']=='CAPTURED'and sha(facts_path)==receipt['sha256']
        dependencies[str(facts_path)]=receipt['sha256']
        facts=read(facts_path);indexed=index_annual_gross_profit_facts(facts)
        annuals=index_annual_operating_filings(metadata)
        states=[];proofs={}
        for day in dates:
            asof=calendar.session_close(day)
            state=annual_gross_profit_snapshot(annuals,indexed,asof=asof)
            key=digest(state);proofs[key]=state
            sic=admitted_source_sic(classification.get(cik),issuer_cik=cik,asof=asof)
            states.append(dict(decision=str(day.date()),symbol=symbol,asof=asof.isoformat(),proof_sha256=key,sic=sic))
            counts[state['status']+':'+state['reason']]+=1
            for field in ['sales','cogs','assets']:
                if state[field]is not None:fields['fund:gp_'+field].at[day,symbol]=float(state[field])
            if sic is not None:fields['gp_source_sic'].at[day,symbol]=float(sic)
        # Actual later facts and later annual metadata are both perturbed/deleted.
        asof=calendar.session_close(pd.Timestamp('2024-12-31'))
        original=annual_gross_profit_snapshot(annuals,indexed,asof=asof)
        later=lambda r:bool(r.get('filed')and r['filed']>'2024-12-31')
        changed={k:[dict(r,val=10**30)if later(r)else r for r in rows]for k,rows in indexed.items()}
        truncated={k:[r for r in rows if not later(r)]for k,rows in indexed.items()}
        assert annual_gross_profit_snapshot(annuals,changed,asof=asof)==original
        assert annual_gross_profit_snapshot([r for r in annuals if pd.Timestamp(r['available_at'])<=asof],truncated,asof=asof)==original
        actual=sum(later(r)for rows in indexed.values()for r in rows)
        future_rows+=actual;future_issuers+=actual>0;prefix_count+=1
        save(out/'issuers'/f'{cik}.json',dict(issuer_cik=cik,symbol=symbol,states=states,proofs=proofs,
            actual_future_fact_rows=actual,future_and_truncated_native_snapshots_equal=True))
        if i%100==0:print('NATIVE_GP_ISSUERS',i,flush=True)
    for source in list(dependencies):
        receipt=Path(source).with_name(Path(source).name+'.receipt.json')
        if receipt.exists():dependencies[str(receipt)]=sha(receipt)
    save(out/'source_dependencies.json',dependencies)
    for source,digest_value in dependencies.items():
        if '/sec_raw/'in source:
            assert source in source_anchor and source_anchor[source]==digest_value,source
    for key,frame in fields.items():frame.to_csv(out/(key.removeprefix('fund:')+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],fields).where(base.notna())
    raw.to_csv(out/'raw.csv');base.where(raw.notna()).to_csv(out/'matched_baseline.csv')
    save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    probes=[]
    for stop in [dates[6],dates[20],dates[34]]:
        changed={k:v.copy()for k,v in fields.items()}
        for k in ['fund:gp_sales','fund:gp_cogs','fund:gp_assets']:changed[k].loc[changed[k].index>stop]*=13
        changed['gp_source_sic'].loc[changed['gp_source_sic'].index>stop]=6500
        actual=registry.compute(p['factor_id'],changed).where(base.notna()).loc[:stop]
        prefix=registry.compute(p['factor_id'],{k:v.loc[:stop]for k,v in fields.items()}).where(base.loc[:stop].notna())
        pd.testing.assert_frame_equal(raw.loc[:stop],actual,check_exact=True)
        pd.testing.assert_frame_equal(actual,prefix,check_exact=True)
        probes.append(dict(cutoff=str(stop.date()),raw_cells_each_comparison=raw.loc[:stop].size,
            actual_future_input_cells_changed=sum(int(v.loc[v.index>stop].notna().sum().sum())for v in fields.values())))
    save(out/'Registry_causal_probes.json',probes)
    save(HERE/'input_verification.json',dict(issuers=495,stock_month_states=20790,
        snapshot_status_counts=dict(counts),raw_finite_cells=int(raw.notna().sum().sum()),
        minimum_raw_stocks=int(raw.notna().sum(axis=1).min()),maximum_raw_stocks=int(raw.notna().sum(axis=1).max()),
        financial_sic_cells=int(fields['gp_source_sic'].ge(6000).mul(fields['gp_source_sic'].lt(7000)).sum().sum()),
        unknown_sic_cells=int(fields['gp_source_sic'].isna().sum().sum()),
        actual_future_probe_issuers=prefix_count,issuers_with_actual_future_rows=future_issuers,
        actual_future_fact_rows_changed=future_rows,native_Registry_calls=7,
        literal_GrossProfit_used_as_fallback=False,source12monthholding_not_changed_into_monthlyclaim=True,
        new_market_SEC_dividend_action_requests=0,goal_complete=False))
    print('PREPARED_GP',int(raw.notna().sum().sum()),flush=True)


if __name__=='__main__':main()
