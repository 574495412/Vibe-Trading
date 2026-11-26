"""Independent source supports, pair-difference rank covariance and price math."""
from math import fsum,sqrt
import numpy as np
import pandas as pd
from common import HERE,read,save,panel


def complete(mask,span):
    sums=np.vstack([np.zeros((1,mask.shape[1]),dtype=np.int64),np.cumsum(mask.astype(int),axis=0)])
    result=np.zeros(mask.shape,dtype=bool);result[span-1:]=(sums[span:]-sums[:-span])==span
    return result


def rank_twice(values):
    values=list(values);order=sorted(range(len(values)),key=lambda i:values[i]);result=[0]*len(values);i=0
    while i<len(order):
        j=i+1
        while j<len(order)and values[order[j]]==values[order[i]]:j+=1
        for index in order[i:j]:result[index]=i+1+j
        i=j
    return np.array(result,dtype=np.int64)


def main():
    assert not(HERE/'independent_score_verification.json').exists()
    out=HERE/'runtime';corrected=HERE/'runtime_exact_cov';p=read(HERE/'protocol.json')
    dates=pd.DatetimeIndex(read(out/'calendar.json')['union'])
    frames={name:panel(out/(name+'.csv'))for name in ['open','high','low','close','volume']}
    days=frames['close'].index;columns=frames['close'].columns;arrays={k:v.to_numpy()for k,v in frames.items()}
    units=panel(out/'unit_boundaries.csv').to_numpy(dtype=bool);current=panel(out/'asof_baseline.csv')
    valid=np.ones(units.shape,dtype=bool)
    for field in ['open','high','low','close']:valid &= np.isfinite(arrays[field])&(arrays[field]>0)
    high,low,close=arrays['high'],arrays['low'],arrays['close'];valid &= high>=low
    for field in ['open','close']:valid &= (arrays[field]<=high+high*1e-10)&(arrays[field]>=low-high*1e-10)
    observed={field:valid for field in ['open','high','low','close']};observed['volume']=np.isfinite(arrays['volume'])&(arrays['volume']>=0)
    expected_units=np.zeros(units.shape,dtype=bool);events=read(p['inputs']['unit_events']['path'])
    for event in events['pure_splits']+events['nonordinary']:
        day=pd.Timestamp(event['date'])
        if days[0]<=day<=days[-1]:expected_units[days.searchsorted(day),columns.get_loc(event['symbol'])]=True
    assert np.array_equal(units,expected_units)
    specs=p['native_support'];support_cells=finite_cells=0;maximum={};legacy_difference_cells=0;legacy_max_difference=0.;legacy_equal_covariance_pairs=0
    for name,requirements in specs.items():
        support=complete(~units,max(requirements.values()))
        for field,span in requirements.items():support &= complete(observed[field],span)
        saved=panel(out/(name+'_support.csv')).to_numpy(dtype=bool)
        assert np.array_equal(support[days.get_indexer(dates)],saved);support_cells+=saved.size
        native=panel(out/(name+'.csv'));expected=native*np.nan
        if name=='alpha101_013':
            exact=panel(corrected/'core_alpha013_exact_rank_cov.csv')
            assert panel(corrected/'core_alpha013_exact_rank_cov_support.csv').equals(panel(out/'alpha101_013_support.csv'))
        for day in dates:
            t=days.get_loc(day);cohort=np.flatnonzero(support[t])
            if name=='alpha101_013':
                x=np.array([rank_twice(close[k,cohort])for k in range(t-4,t+1)])
                y=np.array([rank_twice(arrays['volume'][k,cohort])for k in range(t-4,t+1)])
                # Independent pairwise covariance identity, not the owner's
                # 5sum(xy)-sum(x)sum(y) rolling arithmetic.
                cov=np.zeros(len(cohort),dtype=np.int64)
                for a in range(5):
                    for b in range(a+1,5):cov+=(x[a]-x[b])*(y[a]-y[b])
                values=-rank_twice(cov)/(2*len(cohort))
            elif name=='alpha101_040':
                std=[];correlation=[]
                for j in cohort:
                    x=high[t-9:t+1,j].tolist();y=arrays['volume'][t-9:t+1,j].tolist()
                    mx=fsum(x)/10;my=fsum(y)/10
                    sx=fsum((v-mx)**2 for v in x)if max(x)!=min(x)else 0.
                    sy=fsum((v-my)**2 for v in y)if max(y)!=min(y)else 0.
                    std.append(sqrt(sx/9))
                    correlation.append(fsum((a-mx)*(b-my)for a,b in zip(x,y))/sqrt(sx*sy)if sx>0 and sy>0 else np.nan)
                values=-rank_twice(std)/(2*len(cohort))*np.array(correlation)
            else:
                def position(k,j):
                    denominator=close[k,j]-low[k,j]
                    return ((close[k,j]-low[k,j])-(high[k,j]-close[k,j]))/(denominator+1e-12)if denominator!=0 else np.nan
                values=np.array([-(position(t,j)-position(t-9,j))for j in cohort])
            for j,value in zip(cohort,values):
                if pd.notna(current.at[day,columns[j]]):expected.at[day,columns[j]]=value
        if name=='alpha101_013':
            assert exact.notna().equals(expected.notna())
            error=(exact-expected).abs();assert error.fillna(0).to_numpy().max()==0
            delta=(native-expected).abs();legacy_difference_cells=int(delta.gt(1e-12).sum().sum());legacy_max_difference=float(delta.max().max())
            finite_cells+=int(exact.notna().sum().sum());maximum['core_alpha013_exact_rank_cov']=0.
        else:
            assert native.notna().equals(expected.notna()),name
            error=(native-expected).abs();maximum[name]=float(error.max().max())
            tolerance=read(HERE/'independent_audit_plan.json')['tolerances'][name]
            assert np.allclose(native.to_numpy(),expected.to_numpy(),atol=tolerance,rtol=tolerance,equal_nan=True),(name,maximum[name])
            finite_cells+=int(native.notna().sum().sum())
    assert legacy_difference_cells>0
    save(HERE/'independent_score_verification.json',dict(source_support_cells_checked=support_cells,
        mathematical_factor_cells_checked=finite_cells,max_scalar_factor_errors=maximum,
        legacy013_mathematical_rank_differences=legacy_difference_cells,legacy013_maximum_rank_difference=legacy_max_difference,
        legacy013_full_math_compatibility=False,exact013_full_math_compatibility=True,
        corrected_cohort_support_unchanged=True,old_legacy_outputs_preserved=True,
        native_input_loader_or_Registry_or_factor_math_called=False,new_accepted_stock_alphas=0,goal_complete=False))
    print('SCORES_VERIFIED',support_cells,finite_cells,maximum,'legacydifferences',legacy_difference_cells,legacy_max_difference,flush=True)


if __name__=='__main__':main()
