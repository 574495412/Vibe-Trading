"""Post-result supporting source precision/closest-mechanism readback only.

No native input, score, gate or diagnostic is changed or rerun.
"""
from decimal import Decimal
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from freeze import HERE,RESEARCH,read,save,sha

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not(HERE/'supporting_diagnostics.json').exists()
    p=read(HERE/'protocol.json');paths={k:Path(v['path'])for k,v in p['inputs'].items()};out=HERE/'runtime'
    raw=panel(out/'raw.csv');strings=pd.read_csv(out/'nominal_close.csv',index_col=0,parse_dates=True,dtype=str,keep_default_na=False)
    snapshots=read(paths['share_snapshots']);audit=read(out/'input_audit.json');mismatches=[]
    for r in audit:
        if r.get('strict_market_proxy_reason')!='nominal_quote_binding_mismatch':continue
        day=next(d for d in raw.index if str(d.to_period('M'))==r['month'])
        source=snapshots[str(day.date())][r['cik']]['nominal_quote'];observed=strings.at[day,r['symbol']]
        a,b=Decimal(observed),Decimal(source)
        mismatches.append(dict(symbol=r['symbol'],day=str(day.date()),source_nominal=observed,cap_source_quote=source,
            same_binary64=float(a)==float(b),relative_difference=float(abs(a-b)/abs(b))))
    # Verify every saved literal string against the unchanged Parquet source.
    data=ds.dataset(paths['nominal_source']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in raw.columns])).to_pandas()
    data['date']=pd.to_datetime(data['date']);data=data[data['date'].isin(raw.index)]
    lookup={(row.date,row.historical_symbol+'.US'):row.nominal_candidate_close for row in data.itertuples(index=False)}
    for day in raw.index:
        for symbol in raw.columns:
            value=lookup.get((day,symbol));expected=''if value is None or(not isinstance(value,str)and pd.isna(value))else str(value)
            assert strings.at[day,symbol]==expected,(day,symbol,strings.at[day,symbol],expected)
    compared=[]
    for path in[RESEARCH/'industry_peer_native_20261111_v1/runtime/inputs_v3/diagnostics/all/raw_industry.csv',
                RESEARCH/'lead_lag_source_native_20261113_v1/runtime/diagnostics/monthly/all/factor.csv']:
        other=panel(path);assert other.index.is_unique
        if not other.index.equals(raw.index):
            periods=other.index.to_period('M');assert periods.is_unique
            other.index=periods;other=other.reindex(raw.index.to_period('M'));other.index=raw.index
        other=other.reindex_like(raw);support=(raw.notna()&other.notna()).sum(axis=1)
        corr=raw.corrwith(other,axis=1).where(support>=30).dropna()
        compared.append(dict(path=str(path),sha256=sha(path),dates=len(corr),
            mean_abs_pearson=None if corr.empty else float(corr.abs().mean()),
            common_stock_months=int(support.loc[corr.index].sum()),
            scope='Same calendar-month feature comparison only;prior pool/price conventions differ,not comparable account economics'))
    save(HERE/'supporting_diagnostics.json',dict(before_any_repair=True,source_literal_quote_cells_checked=strings.size,
        strict_quote_binding_unknowns=len(mismatches),same_binary64_quotes=sum(r['same_binary64']for r in mismatches),
        max_relative_quote_difference=max(r['relative_difference']for r in mismatches),
        mismatch_examples=mismatches[:6],closest_prior_mechanisms=compared,
        no_native_input_signal_or_gate_change=True,no_factor_analysis_rerun=True,new_accounts=0))
    print('SUPPORTING_DIAGNOSTICS',len(mismatches),'strict unknowns',compared,flush=True)

if __name__=='__main__':main()
