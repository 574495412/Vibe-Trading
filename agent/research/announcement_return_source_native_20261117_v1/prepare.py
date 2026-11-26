"""Native dated event inputs and Registry scores; supporting preparation only."""
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from common import HERE, ROOT, read, save, sha, panel
from backtest.loaders.announcement_return_inputs import announcement_return_inputs
from backtest.loaders.monthly_volatility_inputs import read_french_daily
from src.factors.registry import Registry
from research.reported_shares_inputs_20261105_v1.build import filings


def main():
    assert not (HERE/'runtime').exists()
    p=read(HERE/'protocol.json')
    for path,digest in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    for k,path in paths.items():assert sha(path)==p['inputs'][k]['sha256'],path
    baseline=panel(paths['baseline']);assert baseline.shape==(42,495)
    dates=baseline.index;codes=baseline.columns
    grid=pd.read_csv(paths['session_grid'],usecols=[0],parse_dates=[0]).iloc[:,0]
    grid=pd.DatetimeIndex(grid[grid<=pd.Timestamp('2026-09-30')])
    table=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas()
    table['date']=pd.to_datetime(table.date)
    close=table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(
        columns=lambda s:s+'.US').reindex(index=grid,columns=codes).rename_axis(columns=None).astype(float)
    factors=read_french_daily(paths['daily_french'],expected_vintage='202609')
    market=(factors['Mkt-RF']+factors['RF']).reindex(grid)
    members=read(paths['members'])['issuer_members'];identity={s[0]+'.US':cik for cik,s in members.items()if len(s)==1}
    assert codes.isin(identity).all()
    records={};dependencies={}
    for symbol in codes:
        cik=identity[symbol];folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        rows=filings(folder,dependencies)
        rows=[r for r in rows if r.get('form')=='8-K' and '2.02'in[x.strip()for x in(r.get('items')or'').split(',')]
            and '2020-01-01'<=r.get('filingDate','')<='2026-09-30']
        records[symbol]=dict(issuer_cik=cik,rows=rows)
    for path in list(dependencies):
        receipt=Path(path).with_name(Path(path).name+'.receipt.json')
        if receipt.exists():dependencies[str(receipt)]=sha(receipt)
    units_source=read(paths['unit_events']);units=units_source['pure_splits']+units_source['nonordinary']
    prepared=announcement_return_inputs(close,market,records,dates,units)
    out=HERE/'runtime';out.mkdir()
    close.to_csv(out/'source_close.csv');market.to_csv(out/'source_market.csv')
    save(out/'issuer_records.json',records);save(out/'source_dependencies.json',dependencies)
    save(out/'snapshots.json',prepared['ledger']);save(out/'event_windows.json',prepared['event_windows'])
    save(out/'skipped_events.json',prepared['skipped_events'])
    for name,frame in prepared['panel'].items():frame.to_csv(out/(name+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],dict(close=baseline*0+100.,**prepared['panel'])).where(baseline.notna())
    raw.to_csv(out/'raw.csv');baseline.where(raw.notna()).to_csv(out/'matched_baseline.csv')
    save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    probes=[]
    for number in [6,20,34]:
        stop=dates[number];changed=close.copy();changed.loc[changed.index>stop]*=13
        modified_market=market.copy();modified_market.loc[modified_market.index>stop]+=.3
        future=announcement_return_inputs(changed,modified_market,records,dates[:number+1],units)
        cutoff=pd.Timestamp(prepared['ledger'][number*len(codes)]['decision_at'])
        prefix_records={s:dict(issuer_cik=r['issuer_cik'],rows=[v for v in r['rows']
            if pd.Timestamp(v['acceptanceDateTime'])+pd.Timedelta(hours=1)<=cutoff])for s,r in records.items()}
        truncated=announcement_return_inputs(close.loc[:stop],market.loc[:stop],prefix_records,dates[:number+1],
            [r for r in units if pd.Timestamp(r['date'])<=stop])
        for result in [future,truncated]:
            for name,frame in prepared['panel'].items():
                pd.testing.assert_frame_equal(frame.loc[:stop],result['panel'][name],check_exact=True)
            candidate=registry.compute(p['factor_id'],dict(close=baseline.loc[:stop]*0+100.,**result['panel'])).where(baseline.loc[:stop].notna())
            pd.testing.assert_frame_equal(raw.loc[:stop],candidate,check_exact=True)
        probes.append(dict(cutoff=str(stop.date()),input_cells_each_comparison=2*(number+1)*len(codes),
            raw_cells_each_comparison=(number+1)*len(codes),
            future_price_cells_changed=int((close.index>stop).sum()*len(codes)),
            future_market_rows_changed=int((market.index>stop).sum()),
            future_SEC_records_removed=sum(len(records[s]['rows'])-len(prefix_records[s]['rows'])for s in codes)))
        print('CAUSAL_PREFIX',str(stop.date()),flush=True)
    save(out/'causal_probes.json',probes)
    save(HERE/'input_verification.json',dict(issuers=len(records),decisions=42,
        category_records=sum(len(r['rows'])for r in records.values()),
        native_event_windows=sum(len(r)for r in prepared['event_windows'].values()),
        known_snapshot_cells=sum(r['status']=='known'for r in prepared['ledger']),
        raw_finite_cells=int(raw.notna().sum().sum()),minimum_raw_stocks=int(raw.notna().sum(axis=1).min()),
        maximum_raw_stocks=int(raw.notna().sum(axis=1).max()),
        reasons=dict(Counter(r['reason']or'known'for r in prepared['ledger'])),
        native_Registry_calls=7,causal_cases=3,native_causal_input_calls=6,
        initial_earnings_dates_certified=False,source_price_only_not_CRSP_total_return=True,
        no_new_market_SEC_dividend_action_requests=True,goal_complete=False))
    print('PREPARED_ANNOUNCEMENT',int(raw.notna().sum().sum()),flush=True)


if __name__=='__main__':main()
