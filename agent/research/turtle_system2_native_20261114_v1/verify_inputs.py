"""Independent segment/lfilter arithmetic from pinned raw input panels."""
from pathlib import Path
import json,hashlib,math
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy.signal import lfilter
import exchange_calendars as xcals

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'independent_input_verification.json').exists()
    p=read(HERE/'protocol.json');paths={k:ROOT/v for k,v in p['inputs'].items()}
    f=read(HERE/'implementation_freeze.json')
    for path,h in f['input_hashes'].items():assert sha(path)==h,path
    price=panel(paths['price']);blocked=panel(paths['blocked']).to_numpy();z=np.load(HERE/'runtime/inputs/features.npz',allow_pickle=False)
    assert np.array_equal(z['dates'],price.index.to_numpy())and np.array_equal(z['codes'],price.columns.to_numpy(dtype=str))
    names=['nominal_candidate_'+v for v in ['open','high','low','close']]
    table=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date']+names,filter=ds.field('historical_symbol').isin([s[:-3]for s in price.columns])).to_pandas();table['date']=pd.to_datetime(table.date)
    arrays={k:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=price.columns).to_numpy(dtype=float)for k in ['open','high','low','close']}
    raw=price.to_numpy();valid=np.isfinite(raw)&(raw>0)
    for a in arrays.values():valid&=np.isfinite(a)&(a>0)
    valid&=arrays['high']>=arrays['low']
    for k in ['open','close']:valid&=(arrays[k]>=arrays['low']-arrays['high']*1e-10)&(arrays[k]<=arrays['high']+arrays['high']*1e-10)
    scale=np.where(valid,raw/arrays['close'],np.nan);high=arrays['high']*scale;low=arrays['low']*scale
    expected={k:np.full(raw.shape,np.nan)for k in ['N','entry','exit','strength','weekly_N','scale']};expected['scale']=scale;known=np.zeros(raw.shape,dtype=bool)
    pure_n=np.full(raw.shape,np.nan);segments=0
    for j in range(raw.shape[1]):
        i=0
        while i<len(raw):
            if not valid[i,j]:i+=1;continue
            start=i;i+=1
            while i<len(raw)and valid[i,j]and not blocked[i,j]:i+=1
            end=i;segments+=1
            tr=np.maximum.reduce([high[start+1:end,j]-low[start+1:end,j],np.abs(high[start+1:end,j]-raw[start:end-1,j]),np.abs(raw[start:end-1,j]-low[start+1:end,j])])
            if len(tr)>=20:
                seed=math.fsum(tr[:20])/20;pure_n[start+20,j]=seed
                values,_=lfilter([.05],[1.,-.95],tr[20:],zi=[.95*seed]);pure_n[start+21:end,j]=values
            for k in range(start+55,end):
                if not(np.isfinite(pure_n[k,j])and pure_n[k,j]>0):continue
                known[k,j]=True
                expected['entry'][k,j]=np.max(high[k-54:k+1,j])/scale[k,j]+.01
                expected['exit'][k,j]=np.min(low[k-19:k+1,j])/scale[k,j]-.01
                expected['strength'][k,j]=raw[k,j]/raw[k-55,j]-1
    expected['N']=pure_n/scale
    calendar=xcals.get_calendar('XNYS',start=price.index[0]-pd.Timedelta(days=10),end=price.index[-1]+pd.Timedelta(days=20))
    sessions=calendar.sessions;sheet=np.full(raw.shape[1],np.nan);weekly_resets=0
    for i,day in enumerate(price.index):
        next_session=sessions[sessions.searchsorted(day,side='right')]
        if day.to_period('W-SUN')!=next_session.to_period('W-SUN'):
            sheet=np.where(known[i],pure_n[i],np.nan);weekly_resets+=1
        expected['weekly_N'][i]=np.where(known[i],sheet/scale[i],np.nan)
    assert np.array_equal(z['known'],known)
    errors={};cells=known.size
    for k,a in expected.items():
        actual=z[k];assert np.array_equal(np.isnan(a),np.isnan(actual)),k
        delta=float(np.nanmax(np.abs(a-actual)))if np.isfinite(a).any()else 0.
        assert np.allclose(a,actual,rtol=1e-11,atol=1e-10,equal_nan=True),(k,delta)
        errors[k]=delta;cells+=a.size
    output=dict(status='verified',raw_source_rows=len(table),price_shape=list(raw.shape),valid_contiguous_segments=segments,weekly_resets=weekly_resets,actual_feature_cells=cells,known_stock_session_cells=int(known.sum()),maximum_field_errors=errors,method='Independent contiguous runs,Wilderlfilter,explicitwindowmax/min and weekly pureunit rebinding;no native source helper imports',historical_firstseen_certified=False,new_return_accounts=0,goal_complete=False)
    (HERE/'independent_input_verification.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n');print(json.dumps(output),flush=True)

if __name__=='__main__':main()
