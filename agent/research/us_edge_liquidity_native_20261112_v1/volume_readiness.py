"""Reconcile cached volume overlap only; no new factors or return labels."""
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from common import HERE,read,save,sha

def main():
    source=HERE.parent/'broad_price_units_20261105_v1'
    inventory=read(source/'unit_inventory.json');path=source/'release_subset.parquet'
    assert str(path) == inventory['release_subset_file'] and sha(path)==inventory['release_subset_sha256']
    parent=read(HERE.parent/'us_risk_budget_price_return_native_20261111_v1/runtime/inputs_recent/prepared.json')['markets']['US']
    codes=pd.read_csv(HERE/'runtime/inputs_recent/baseline.csv',nrows=0).columns[1:]
    dependencies={str(path):sha(path),str(source/'unit_inventory.json'):sha(source/'unit_inventory.json'),parent['bridge']:sha(parent['bridge']),str(Path(__file__)):sha(__file__)}
    save(HERE/'volume_readiness_plan.json',dict(scope='Existing raw volume completeness and same-lineage overlap,not alpha or unit authentication',inputs=dependencies,new_factor_values=False,new_return_labels=False))
    labels={s:inventory['members'][s[:-3]]['package_label'] for s in codes}
    table=ds.dataset(path).to_table(columns=['date','ticker','volume','stock_splits','source'],filter=ds.field('ticker').isin(list(labels.values()))).to_pandas()
    groups={ticker:group.sort_values('date').set_index('date') for ticker,group in table.groupby('ticker')}
    entries={e['symbol']:e for e in yaml.safe_load(Path(parent['bridge']).read_text())['sources']};records=[]
    for symbol in codes:
        raw=groups[labels[symbol]];assert raw.index.is_unique,symbol
        raw=raw.loc[:'2026-09-30'];volume=raw.volume.where(np.isfinite(raw.volume)&raw.volume.ge(0))
        entry=entries[symbol];assert sha(entry['path'])==parent['input_hashes'][entry['path']]
        native=pd.read_csv(entry['path'],index_col=0,parse_dates=True,float_precision='round_trip').volume
        observed=volume.reindex(native.index);valid=observed.notna()&native.notna()&np.isfinite(native)&native.ge(0)
        equal=observed.loc[valid].eq(native.loc[valid]);positive=valid&native.gt(0);ratios=observed.loc[positive]/native.loc[positive]
        prior=volume.loc[:'2023-03-30'];changed=raw['source'].ne(raw['source'].shift()).sum()-1
        records.append(dict(symbol=symbol,label=labels[symbol],first_observed=str(volume.first_valid_index().date()) if volume.notna().any() else None,
            prior_to_evaluation_observed=int(prior.notna().sum()),prior_to_evaluation_missing=int(prior.isna().sum()),overlap=int(valid.sum()),overlap_exact_equal=int(equal.sum()),
            ratio_min=float(ratios.min()) if len(ratios) else None,ratio_max=float(ratios.max()) if len(ratios) else None,
            provider_sources=raw.source.value_counts().to_dict(),source_transitions=int(changed),nonunit_split_fields=int((raw.stock_splits.notna()&~raw.stock_splits.isin([0,1])).sum())))
    save(HERE/'runtime/volume_readiness_records.json',records)
    save(HERE/'volume_readiness.json',dict(stock_count=len(records),stocks_with_prior_history=sum(r['prior_to_evaluation_observed']>0 for r in records),
        stocks_entire_overlap_exact=sum(r['overlap']>0 and r['overlap']==r['overlap_exact_equal'] for r in records),
        total_overlap_rows=sum(r['overlap'] for r in records),exact_overlap_rows=sum(r['overlap_exact_equal'] for r in records),
        same_lineage_comparison_only=True,nominal_historical_share_volume_units_authenticated=False,new_factor_values=0,new_return_labels=0,new_market_requests=0,new_dividend_requests=0,
        finding='Earlier raw volume exists,so absence in staged native quote panels is not proof that historical data are unavailable. Same-lineage overlap cannot certify historical nominal split units or future-adjustment freedom;resolve those before cross-sectional share-volume factor admission.',
        old_model_failure_unchanged=True))
    print('VOLUME_READINESS',len(records),'stocks;new factor admission still pending',flush=True)

if __name__=='__main__':main()
