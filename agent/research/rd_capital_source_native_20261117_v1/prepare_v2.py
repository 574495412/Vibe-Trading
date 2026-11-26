"""Native historical snapshot/size-proxy preparation and Registry; no NAV."""
from collections import Counter
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE,read,save,sha,panel
from research.reported_shares_inputs_20261105_v1.build import filings
from backtest.loaders.annual_rd_capital_inputs import index_annual_operating_filings,index_rd_capital_facts,rd_capital_snapshot,rd_capital_calendar_lags
from backtest.loaders.reported_proxy_close import reconstruct_reported_proxy_at_close
from src.factors.registry import Registry


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
    assert not(HERE/'runtime_v2').exists()
    p=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    for k,path in paths.items():assert sha(path)==p['inputs'][k]['sha256'],path
    for path,digest_value in read(HERE/'implementation_freeze_v2.json')['files'].items():assert sha(path)==digest_value,path
    anchor=read(HERE/'sec_source_freeze.json')
    for path,digest_value in anchor.items():assert sha(path)==digest_value,path
    base=panel(paths['baseline']);dates=base.index;codes=base.columns
    assert base.shape==(42,495)
    cal=xcals.get_calendar('XNYS',start='2019-03-01',end='2026-08-31')
    sessions=cal.sessions_in_range('2019-03-01','2026-08-31')
    history=pd.DatetimeIndex(pd.Series(sessions,index=sessions).groupby(sessions.to_period('M')).max())
    assert len(history)==90 and dates.isin(history).all()
    members=read(paths['members'])['issuer_members'];identity={symbols[0]+'.US':cik for cik,symbols in members.items()if len(symbols)==1}
    assert codes.isin(identity).all()
    proxy=read(paths['reported_proxy']);nominal=panel(paths['nominal_quotes']);prior_cap=panel(paths['prior_cap'])
    assert nominal.index.equals(dates)and nominal.columns.equals(codes)
    keys=['rd'+('_lag'+str(lag)+'m'if lag else '')for lag in [0,12,24,36,48]]+['assets','market_proxy']
    fields={'fund:rdcap_'+k:base*np.nan for k in keys}
    out=HERE/'runtime_v2';(out/'issuers').mkdir(parents=True)
    dependencies={};counts=Counter();proxy_reasons=Counter();future_rows=future_issuers=0
    for i,symbol in enumerate(codes,1):
        cik=identity[symbol];folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        metadata=filings(folder,dependencies);fact_path=folder/'companyfacts.json'
        receipt=read(folder/'companyfacts.json.receipt.json');assert receipt['status']=='CAPTURED'and sha(fact_path)==receipt['sha256']
        dependencies[str(fact_path)]=receipt['sha256']
        facts=read(fact_path);index=index_rd_capital_facts(facts);annuals=index_annual_operating_filings(metadata)
        states=[];proofs={};historical=[];cap_states=[]
        for day in history:
            clock=cal.session_close(day);state=rd_capital_snapshot(annuals,index,asof=clock)
            proof=digest(state);proofs[proof]=state;counts[state['status']+':'+state['reason']]+=1
            states.append(dict(date=str(day.date()),asof=clock.isoformat(),proof_sha256=proof))
            historical.append(dict(rd=state['rd'],assets=state['assets']))
        snapshots=pd.DataFrame(historical,index=history)
        lagged=rd_capital_calendar_lags(snapshots,dates)
        for key in keys[:-1]:fields['fund:rdcap_'+key][symbol]=pd.to_numeric(lagged[key])
        for day in dates:
            clock=cal.session_close(day);label=str(day.date());source=proxy.get(label,{}).get(cik)
            cap=reconstruct_reported_proxy_at_close(source,symbol=symbol[:-3],asof=clock,source_date=label,nominal_quote=nominal.at[day,symbol],quote_session=day)
            proxy_reasons[cap['reason']]+=1
            if cap['status']=='KNOWN_REPORTED_MARKET_PROXY':fields['fund:rdcap_market_proxy'].at[day,symbol]=float(cap['value'])
            cap_states.append(dict(decision=label,source_sha256=digest(source),admitted=cap))
        clock=cal.session_close(pd.Timestamp('2024-12-31'));original=rd_capital_snapshot(annuals,index,asof=clock)
        future=lambda r:bool(r.get('filed')and r['filed']>'2024-12-31')
        changed={k:[dict(r,val=10**30)if future(r)else r for r in rows]for k,rows in index.items()}
        truncated={k:[r for r in rows if not future(r)]for k,rows in index.items()}
        assert rd_capital_snapshot(annuals,changed,asof=clock)==original
        assert rd_capital_snapshot([r for r in annuals if pd.Timestamp(r['available_at'])<=clock],truncated,asof=clock)==original
        actual=sum(future(r)for rows in index.values()for r in rows);future_rows+=actual;future_issuers+=actual>0
        save(out/'issuers'/f'{cik}.json',dict(issuer_cik=cik,symbol=symbol,states=states,proofs=proofs,market_proxy_states=cap_states,actual_future_fact_rows=actual,future_and_truncated_native_snapshots_equal=True))
        if i%100==0:print('NATIVE_RDCAP_ISSUERS',i,flush=True)
    for source in list(dependencies):
        receipt=Path(source).with_name(Path(source).name+'.receipt.json')
        if receipt.exists():dependencies[str(receipt)]=sha(receipt)
    for path,digest_value in dependencies.items():assert path in anchor and anchor[path]==digest_value,path
    save(out/'source_dependencies.json',dependencies)
    pd.testing.assert_frame_equal(fields['fund:rdcap_market_proxy'],prior_cap,check_exact=True)
    for key,frame in fields.items():frame.to_csv(out/(key.removeprefix('fund:')+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],fields).where(base.notna())
    raw.to_csv(out/'raw.csv');base.where(raw.notna()).to_csv(out/'matched_baseline.csv')
    save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    probes=[]
    for stop in [dates[6],dates[20],dates[34]]:
        changed={k:v.copy()for k,v in fields.items()}
        for value in changed.values():value.loc[value.index>stop]*=13
        perturbed=registry.compute(p['factor_id'],changed).where(base.notna()).loc[:stop]
        truncated=registry.compute(p['factor_id'],{k:v.loc[:stop]for k,v in fields.items()}).where(base.loc[:stop].notna())
        pd.testing.assert_frame_equal(raw.loc[:stop],perturbed,check_exact=True)
        pd.testing.assert_frame_equal(perturbed,truncated,check_exact=True)
        probes.append(dict(cutoff=str(stop.date()),raw_cells_each_comparison=perturbed.size))
    save(out/'Registry_causal_probes.json',probes)
    save(HERE/'input_verification_v2.json',dict(issuers=495,annual_months=90,stock_month_snapshots=44550,formation_factor_cells=20790,
        snapshot_status_counts=dict(counts),proxy_reasons=dict(proxy_reasons),
        market_proxy_exact_prior_native_matrix=True,allfive_rd_known_cells=int(pd.concat([fields['fund:rdcap_'+k].notna()for k in keys[:5]],keys=range(5)).groupby(level=1).all().sum().sum()),
        raw_finite_cells=int(raw.notna().sum().sum()),minimum_raw_stocks=int(raw.notna().sum(axis=1).min()),maximum_raw_stocks=int(raw.notna().sum(axis=1).max()),
        actual_future_probe_issuers=495,issuers_with_actual_future_rows=future_issuers,actual_future_fact_rows_changed=future_rows,
        native_Registry_calls=7,small_size_before_RD_and_baseline_masks=True,source_missing_zero_convention_not_reproduced=True,
        new_market_SEC_dividend_action_requests=0,goal_complete=False))
    print('PREPARED_RDCAP',int(raw.notna().sum().sum()),int(raw.notna().sum(axis=1).min()),flush=True)


if __name__=='__main__':main()
