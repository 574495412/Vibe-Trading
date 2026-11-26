"""Independent scalar source/support/label and actual native-output audit only.

No import of new input loader, Registry, factor math or account simulation.
"""
from math import fsum
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from freeze import HERE,RESEARCH,read,save,sha

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def complete(mask,span):
    acc=np.vstack([np.zeros((1,mask.shape[1]),dtype=np.int64),np.cumsum(mask.astype(np.int64),axis=0)])
    out=np.zeros(mask.shape,dtype=bool);out[span-1:]=(acc[span:]-acc[:-span])==span
    return out

def ranks(values):
    result=[];known=[v for v in values if np.isfinite(v)]
    for value in values:
        if not np.isfinite(value):result.append(np.nan)
        else:result.append((sum(v<value for v in known)+(sum(v==value for v in known)+1)/2)/len(known))
    return result

def main():
    assert not(HERE/'independent_verification.json').exists()
    frozen=read(HERE/'implementation_freeze.json');p=read(HERE/'protocol.json');out=HERE/'runtime';result=read(HERE/'screen_results.json')
    for path,h in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()};calendar=read(out/'calendar.json')
    primary=pd.DatetimeIndex(calendar['primary']);monthly=pd.DatetimeIndex(calendar['monthly']);dates=pd.DatetimeIndex(calendar['union'])
    baseline=panel(paths['baseline']);current=panel(out/'asof_baseline.csv')
    pd.testing.assert_frame_equal(current,baseline.reindex(dates,method='ffill'),check_exact=True)
    frames={k:panel(out/(k+'.csv'))for k in['open','high','low','close','volume']}
    days=frames['close'].index;columns=frames['close'].columns
    arrays={k:v.to_numpy(dtype=float)for k,v in frames.items()};units=panel(out/'unit_boundaries.csv').to_numpy(dtype=bool)
    valid=np.ones(units.shape,dtype=bool)
    for k in['open','high','low','close']:valid &= np.isfinite(arrays[k])&(arrays[k]>0)
    h,l,c=arrays['high'],arrays['low'],arrays['close'];tolerance=h*1e-10
    valid &= h>=l
    for k in['open','close']:valid &= (arrays[k]<=h+tolerance)&(arrays[k]>=l-tolerance)
    observed={k:valid for k in['open','high','low','close']};observed['volume']=np.isfinite(arrays['volume'])&(arrays['volume']>=0)
    # Rebuild boundaries from raw existing event lists, not the native output mask.
    events=read(paths['unit_events']);expected_units=np.zeros(units.shape,dtype=bool)
    for event in events['pure_splits']+events['nonordinary']:
        event_day=pd.Timestamp(event['date'])
        if days[0]<=event_day<=days[-1]:expected_units[days.searchsorted(event_day),columns.get_loc(event['symbol'])]=True
    assert np.array_equal(expected_units,units)
    specifications={'alpha101_023':{'high':20,'close':1},'alpha101_024':{'close':200},'alpha101_060':{'close':10,'high':1,'low':1,'volume':1}}
    supports={};raws={};support_cells=0;max_factor=0.;factor_cells=0;branch_counts={'alpha24_left':0,'alpha24_right':0,'alpha23_active':0,'alpha23_zero':0};closest24=float('inf')
    for name,requirements in specifications.items():
        support=complete(~units,max(requirements.values()))
        for field,span in requirements.items():support &= complete(observed[field],span)
        saved=panel(out/(name+'_support.csv')).to_numpy(dtype=bool);positions=days.get_indexer(dates)
        assert np.array_equal(support[positions],saved);support_cells+=saved.size;supports[name]=support
        actual=panel(out/(name+'.csv'));wanted=pd.DataFrame(np.nan,index=dates,columns=columns)
        for day in dates:
            t=days.get_loc(day);cohort=np.flatnonzero(support[t])
            if name=='alpha101_060':
                x=[];a=[]
                for j in cohort:
                    denominator=h[t,j]-l[t,j]
                    x.append(np.nan if denominator==0 else((c[t,j]-l[t,j])-(h[t,j]-c[t,j]))/(denominator+1e-12)*arrays['volume'][t,j])
                    window=c[t-9:t+1,j].tolist();maximum=max(window);a.append(max(k for k,v in enumerate(window)if v==maximum))
                rx,ra=ranks(x),ranks(a);sx=fsum(v for v in rx if np.isfinite(v));sa=fsum(v for v in ra if np.isfinite(v))
                values=[-2*v/sx+w/sa if np.isfinite(v)and sx>0 and sa>0 else np.nan for v,w in zip(rx,ra)]
            else:
                values=[]
                for j in cohort:
                    if name=='alpha101_023':
                        threshold=fsum(map(float,h[t-19:t+1,j]))/20
                        active=threshold<h[t,j];values.append(-(h[t,j]-h[t-2,j])if active else 0.)
                        branch_counts['alpha23_active'if active else'alpha23_zero']+=1
                    else:
                        now=fsum(map(float,c[t-99:t+1,j]))/100;before=fsum(map(float,c[t-199:t-99,j]))/100
                        condition=(now-before)/(c[t-100,j]+1e-12);closest24=min(closest24,abs(condition-.05))
                        left=condition<=.05
                        values.append(-(c[t,j]-min(c[t-99:t+1,j]))if left else-(c[t,j]-c[t-3,j]))
                        branch_counts['alpha24_left'if left else'alpha24_right']+=1
            for j,value in zip(cohort,values):
                if pd.notna(current.at[day,columns[j]]):wanted.at[day,columns[j]]=value
        assert wanted.notna().equals(actual.notna()),name
        finite=actual.notna().to_numpy();delta=np.abs(wanted.to_numpy()[finite]-actual.to_numpy()[finite])
        maximum=float(delta.max())if len(delta)else 0.
        assert maximum<1e-9,(name,maximum);max_factor=max(max_factor,maximum);factor_cells+=int(finite.sum());raws[name]=actual
    # Independently check every fixed-session label; endpoint is exact+5positions.
    prices=panel(paths['price']);blocked=panel(paths['nonordinary']).to_numpy(dtype=bool);price=prices.to_numpy(dtype=float);labels=panel(out/'labels5.csv')
    finite5=0;label_error=0.
    for day in primary:
        t=prices.index.get_loc(day)
        assert str(prices.index[t+5].date())==next(r['end']for r in read(out/'label5_windows.json')if r['decision']==str(day.date()))
        for j,symbol in enumerate(columns):
            values=price[t:t+6,j];good=np.isfinite(values).all()and(values>0).all()and not blocked[t+1:t+6,j].any()
            if not good:assert pd.isna(labels.at[day,symbol])
            else:
                expected=values[-1]/values[0]-1;error=abs(expected-labels.at[day,symbol]);assert error<1e-14;label_error=max(label_error,error);finite5+=1
    finite_month=0;monthly_labels=panel(paths['monthly_labels'])
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31')
    for day in monthly_labels.index:
        m=day.to_period('M')+1;end=cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]
        for symbol,value in monthly_labels.loc[day].dropna().items():
            expected=prices.at[end,symbol]/prices.at[day,symbol]-1;assert abs(expected-value)<1e-14;finite_month+=1
    assert finite_month==20314
    ic_rows=group_points=0;max_ic=max_nav=0.;diagnostics=[]
    for entry in read(out/'factor_receipts.json'):
        folder=out/'diagnostics'/entry['factor']/entry['horizon']/entry['policy']/entry['split']
        # Reconcile native default CSV parser,including zero ties and rank order.
        factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);target=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        actual_ic=panel(folder/'analysis/ic_series.csv').iloc[:,0];actual_nav=panel(folder/'analysis/group_equity.csv');nav=np.ones(5);ics=[]
        for day in factor.index:
            common=[s for s in columns if pd.notna(factor.at[day,s])and pd.notna(target.at[day,s])];f=[factor.at[day,s]for s in common];y=[target.at[day,s]for s in common]
            if len(set(f))>1 and len(set(y))>1:
                ic=float(spearmanr(f,y).statistic);error=abs(ic-actual_ic.at[day]);assert error<1e-13;max_ic=max(max_ic,error);ics.append(ic);ic_rows+=1
            else:assert day not in actual_ic.index
            ordered=sorted(range(len(common)),key=lambda j:(f[j],j));n=len(ordered)
            for g in range(5):
                members=[y[ordered[j]]for j in range(n)if(j+1>=1+g*(n-1)/5 if g==0 else j+1>1+g*(n-1)/5)and j+1<=1+(g+1)*(n-1)/5]
                nav[g]*=1+fsum(members)/len(members);error=abs(nav[g]-actual_nav.at[day,'Group_'+str(g+1)])
                assert error<3e-12;max_nav=max(max_nav,error);group_points+=1
        a=np.asarray(ics);std=float(a.std(ddof=1));summary=dict(ic_mean=round(float(a.mean()),6),ic_std=round(std,6),ir=round(float(a.mean())/std,4),ic_positive_ratio=round(float((a>0).mean()),4),ic_count=len(a))
        assert summary==read(folder/'analysis/ic_summary.json');diagnostics.append(dict(factor=entry['factor'],horizon=entry['horizon'],policy=entry['policy'],split=entry['split'],summary=summary))
    dedup=read(out/'deduplication.json')
    for path,hsh in dedup['peer_hashes'].items():assert sha(path)==hsh,path
    financial=read(paths['baseline_readback'])['original14financial_files_exact']
    for path,hsh in financial.items():assert sha(path)==hsh,path
    statuses={}
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        for name,registered in read(out/'sdm_registrations.json').items():
            status=db.execute('SELECT status FROM artifacts WHERE id=?',(registered['artifact']['id'],)).fetchone()[0];assert status==('created'if result['states'][name]['conditional_account_admission']else'disabled');statuses[name]=status
        benches=db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0];assert benches==0
    db.close()
    for path,hsh in{**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==hsh,path
    save(HERE/'independent_verification.json',dict(source_support_cells_checked=support_cells,factor_cells_checked=factor_cells,max_scalar_factor_error=max_factor,
        branch_counts=branch_counts,closest_alpha24_threshold_distance=closest24,verified_5session_label_cells=finite5,max_5session_label_error=label_error,
        verified_original_monthly_labels=finite_month,actual_factor_analysis_calls=len(diagnostics),IC_rows_checked=ic_rows,group_NAV_points_checked=group_points,
        max_IC_error=max_ic,max_group_NAV_error=max_nav,diagnostics=diagnostics,actual_SQLite_statuses=statuses,actual_bench_rows=benches,
        original_financial_files_exact=len(financial),new_Registry_definitions=0,new_accepted_stock_alphas=0,account_CAGR=None,account_max_drawdown=None,
        independent_funded_return_engine=False,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('INDEPENDENT_ALPHA101_VERIFIED',support_cells,factor_cells,ic_rows,group_points,flush=True)

if __name__=='__main__':main()
