"""Supporting original OHLCV serialization and largest-correlation readback."""
from math import fsum,sqrt
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from freeze import HERE,RESEARCH,read,save,sha

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not(HERE/'input_peer_readback.json').exists()
    p=read(HERE/'protocol.json');out=HERE/'runtime';reference=panel(out/'close.csv');index=reference.index;columns=reference.columns
    positions={day:i for i,day in enumerate(index)};stocks={s[:-3]:j for j,s in enumerate(columns)}
    fields=['open','high','low','close'];expected={k:np.full(reference.shape,np.nan)for k in fields}
    data=ds.dataset(p['inputs']['nominal_source']['path']).to_table(columns=['historical_symbol','date']+['nominal_candidate_'+k for k in fields],filter=ds.field('historical_symbol').isin(list(stocks))).to_pandas()
    data['date']=pd.to_datetime(data['date']);data=data[data['date'].isin(index)]
    for row in data.itertuples(index=False):
        i,j=positions[row.date],stocks[row.historical_symbol]
        for k in fields:
            value=getattr(row,'nominal_candidate_'+k);expected[k][i,j]=np.nan if value is None else float(value)
    for k in fields:assert np.array_equal(expected[k],panel(out/(k+'.csv')).to_numpy(),equal_nan=True),k
    source_volume=panel(p['inputs']['volume']['path']).reindex_like(reference)
    pd.testing.assert_frame_equal(source_volume,panel(out/'volume.csv'),check_exact=True,check_names=False)
    dedup=read(out/'deduplication.json');bundle=RESEARCH/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv');monthly=pd.DatetimeIndex(read(out/'calendar.json')['monthly'])
    correlations=[];checked=0
    with np.load(bundle)as archive:
        for name in p['factors']:
            row=dedup['compared'][name][0];path=row['peer'];a=panel(out/(name+'.csv')).loc[monthly]
            b=(pd.DataFrame(archive[path.split(':',1)[1]],index=axes.index,columns=axes.columns)if path.startswith('cached_Alpha158_model_input:')else panel(path)).reindex_like(a)
            cs=[]
            for day in a.index:
                pairs=[(a.at[day,s],b.at[day,s])for s in a if pd.notna(a.at[day,s])and pd.notna(b.at[day,s])]
                if len(pairs)<30:continue
                av=fsum(x for x,y in pairs)/len(pairs);bv=fsum(y for x,y in pairs)/len(pairs)
                xx=fsum((x-av)**2 for x,y in pairs);yy=fsum((y-bv)**2 for x,y in pairs)
                if xx==0 or yy==0:continue
                cs.append(abs(fsum((x-av)*(y-bv)for x,y in pairs)/sqrt(xx*yy)));checked+=len(pairs)
            value=fsum(cs)/len(cs);error=abs(value-row['mean_abs_pearson']);assert len(cs)==row['dates']and error<1e-13
            correlations.append(dict(factor=name,peer=path,dates=len(cs),scalar_mean_abs_pearson=value,error=error))
    save(HERE/'input_peer_readback.json',dict(source_Parquet_rows=len(data),original_OHLC_cells_checked=4*reference.size,OHLC_exact=True,
        restored_volume_cells_checked=reference.size,volume_exact=True,scalar_correlation_cells_checked=checked,
        largest_correlation_checks=correlations,new_factor_analysis_calls=0,new_accounts=0,no_input_or_signal_changes=True))
    print('INPUT_PEER_READBACK',4*reference.size,reference.size,checked,flush=True)

if __name__=='__main__':main()
