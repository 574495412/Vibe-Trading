"""Verify the pre-existing full-history conditional volume reconstruction."""
from pathlib import Path
import pandas as pd
import numpy as np
import yaml
from common import HERE,read,save,sha

def main():
    source=HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json';receipt=read(source)
    assert sha(receipt['panel'])==receipt['panel_sha256'] and sha(receipt['source_path'])==receipt['source_sha256']
    volume=pd.read_csv(receipt['panel'],index_col=0,parse_dates=True,float_precision='round_trip')
    prepared=HERE.parent/'us_risk_budget_price_return_native_20261111_v1/runtime/inputs_recent/prepared.json';item=read(prepared)['markets']['US']
    codes=pd.read_csv(HERE/'runtime/inputs_recent/baseline.csv',nrows=0).columns[1:];records=[]
    for entry in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        symbol=entry['symbol']
        if symbol not in codes:continue
        assert sha(entry['path'])==item['input_hashes'][entry['path']]
        actual=pd.read_csv(entry['path'],index_col=0,parse_dates=True,float_precision='round_trip').volume
        expected=volume[symbol].reindex(actual.index);mask=actual.notna()&expected.notna()
        delta=(actual.loc[mask]-expected.loc[mask]).abs();scale=np.maximum(1,actual.loc[mask].abs())
        prior=volume[symbol].loc[:'2023-03-30']
        records.append(dict(symbol=symbol,compared_rows=int(mask.sum()),maximum_absolute_error=float(delta.max()),maximum_relative_error=float((delta/scale).max()),
            prior_observed=int(prior.notna().sum()),first_observed=str(volume[symbol].first_valid_index().date()) if volume[symbol].notna().any() else None))
    assert len(records)==495 and all(r['maximum_relative_error']<1e-12 for r in records)
    save(HERE/'runtime/restored_volume_reconciliation_records.json',records)
    save(HERE/'restored_volume_reconciliation.json',dict(source_receipt=str(source),source_receipt_sha256=sha(source),restored_panel_path=receipt['panel'],restored_panel_sha256=receipt['panel_sha256'],source_protocol=read(receipt['protocol']),
        reconciliation_script_sha256=sha(__file__),stock_count=495,stocks_matching_native_conditional_unit_contract=495,compared_rows=sum(r['compared_rows'] for r in records),
        prior_observed_stock_sessions=sum(r['prior_observed'] for r in records),maximum_relative_error=max(r['maximum_relative_error'] for r in records),maximum_absolute_error=max(r['maximum_absolute_error'] for r in records),
        raw_volume_mismatch_resolved_by_existing_inverse_split_unit_reconstruction=True,new_factor_values=0,new_return_labels=0,new_market_requests=0,new_dividend_requests=0,old_model_failure_unchanged=True,
        limitation='Conditional reconstruction under pinned provider split factors,not original tape,CRSP history,point-in-time feed-vintage or capacity certification. New studies must pin this explicit contract;do not silently revise prior failed inputs.'))
    print('RESTORED_VOLUME_MATCH',len(records),'stocks',sum(r['compared_rows'] for r in records),'overlap rows',flush=True)

if __name__=='__main__':main()
