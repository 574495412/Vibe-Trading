"""Independent source-pair/scalar coefficient/actual FA/SQLite reconciliation."""
from collections import Counter
from datetime import datetime
from math import fsum,sqrt,isfinite
import csv,io,sqlite3,zipfile

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE,read,sha,save


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    frozen=read(HERE/'implementation_freeze.json');out=HERE/'runtime/analysis';p=read(HERE/'protocol.json')
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    inp=p['inputs'];price=panel(inp['price']);blocked=panel(inp['nonordinary']);baseline=panel(inp['baseline']);raw=panel(out/'raw.csv')
    native={k:panel(out/(k+'.csv'))for k in ['beta','market_beta','intercept','joint_observations']}
    assert raw.index.equals(baseline.index)and raw.columns.equals(baseline.columns)
    levels={}
    for row in csv.DictReader(open(inp['vix'])):
        day=pd.Timestamp(datetime.strptime(row['DATE'],'%m/%d/%Y'))
        values=[float(row[k])for k in ['OPEN','HIGH','LOW','CLOSE']]
        if all(isfinite(v)and v>0 for v in values)and values[1]>=max(values)and values[2]<=min(values):levels[day]=values[3]
    with zipfile.ZipFile(inp['french_daily'])as archive:
        text=archive.read('F-F_Research_Data_Factors_daily.csv').decode('utf-8-sig')
    assert 'using the 202609 CRSP database'in text
    french={}
    for row in csv.reader(io.StringIO(text)):
        if len(row)!=5 or len(row[0].strip())!=8 or not row[0].strip().isdigit():continue
        m,rf=float(row[1]),float(row[4])
        if m in [-99.99,-999]or rf in [-99.99,-999]:continue
        if isfinite(m)and isfinite(rf):french[pd.Timestamp(datetime.strptime(row[0].strip(),'%Y%m%d'))]=(m/100,rf/100)
    cal=xcals.get_calendar('XNYS',start=price.index[0]-pd.Timedelta(days=70),end=price.index[-1]+pd.Timedelta(days=70))
    states=known=terms=0;errors=Counter();max_error=0.;coefficient_error=0.;counts_checked=0
    for day in raw.index:
        month=day.to_period('M')-1
        end=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]
        # Independently take final20 from a sufficiently long calendar range.
        span=cal.sessions_in_range(end-pd.Timedelta(days=60),end)[-20:]
        assert len(span)==20 and span[-1]<day
        for symbol in raw.columns:
            states+=1;expected=None
            if pd.isna(baseline.at[day,symbol]):
                errors['baseline_ineligible']+=1
                assert pd.isna(native['beta'].at[day,symbol])and native['joint_observations'].at[day,symbol]==0
            else:
                points=[]
                for date in span:
                    previous=cal.previous_session(date)
                    if date not in price.index or previous not in price.index or date not in french:continue
                    if blocked.at[date,symbol]or blocked.at[previous,symbol]:continue
                    now,old=float(price.at[date,symbol]),float(price.at[previous,symbol])
                    if not all(isfinite(v)and v>0 for v in [now,old]):continue
                    if date not in levels or previous not in levels:continue
                    available=(date+pd.Timedelta(hours=17,minutes=15)).tz_localize('America/New_York').tz_convert('UTC')
                    if available>cal.session_close(day):continue
                    market,rf=french[date]
                    if rf<=-1 or market+rf<=-1:continue
                    points.append((market,levels[date]-levels[previous],now/old-1-rf))
                n=len(points);assert native['joint_observations'].at[day,symbol]==n;counts_checked+=1
                if n<15:errors['fewer_than15_joint_pairs']+=1
                else:
                    mx,mz,my=[fsum(row[i]for row in points)/n for i in range(3)]
                    centered=[(x-mx,z-mz,y-my)for x,z,y in points]
                    xx=fsum(x*x for x,z,y in centered);zz=fsum(z*z for x,z,y in centered)
                    xz=fsum(x*z for x,z,y in centered);xy=fsum(x*y for x,z,y in centered);zy=fsum(z*y for x,z,y in centered)
                    rho=xz/sqrt(xx*zz)if xx>0 and zz>0 else 1.
                    condition=sqrt((1+abs(rho))/(1-abs(rho)))if abs(rho)<1 else float('inf')
                    if condition>1e10:errors['unidentified_design']+=1
                    else:
                        determinant=xx*zz-xz*xz
                        bm=(zz*xy-xz*zy)/determinant;bv=(xx*zy-xz*xy)/determinant;intercept=my-bm*mx-bv*mz
                        for name,value in [('beta',bv),('market_beta',bm),('intercept',intercept)]:
                            error=abs(native[name].at[day,symbol]-value);assert error<1e-10,(day,symbol,name,error)
                            coefficient_error=max(coefficient_error,error)
                        expected=-bv;terms+=n
            got=raw.at[day,symbol]
            if expected is None:assert pd.isna(got),(day,symbol,got)
            else:
                error=abs(got-expected);assert error<1e-11,(day,symbol,error)
                max_error=max(max_error,error);known+=1
    result=read(HERE/'screen_results.json');assert states==20790 and known==result['raw_finite_cells']
    ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split;factor=panel(folder/'factor.csv');returns=panel(folder/'returns.csv')
        observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5)
        for day in factor.index:
            valid=[s for s in factor if np.isfinite(factor.at[day,s])and np.isfinite(returns.at[day,s])]
            ic=spearmanr([factor.at[day,s]for s in valid],[returns.at[day,s]for s in valid]).statistic
            error=abs(float(observed_ic.loc[day].iloc[0])-ic);assert error<1e-12;max_ic=max(max_ic,error);ic_rows+=1
            ordered=sorted(valid,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            equity*=1+np.array([fsum(float(returns.at[day,s])for s in group)/len(group)for group in groups])
            error=float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy())));assert error<1e-12
            max_nav=max(max_nav,error);nav_points+=5
    assert ic_rows==84 and nav_points==420
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        count=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    if not result['conditional_account_admission']:assert status=='disabled'and count==0
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_decision_states_checked=states,joint_count_states_checked=counts_checked,
        finite_scalar_regressions_checked=known,independent_daily_pairs=terms,maximum_negative_beta_error=max_error,
        maximum_all_coefficient_error=coefficient_error,unknown_reasons=dict(errors),actual_IC_rows_verified=ic_rows,
        actual_group_NAV_points_verified=nav_points,maximum_IC_error=max_ic,maximum_group_NAV_error=max_nav,
        overlapping_all_and_halves_not_independent=True,isolated_SQLite_status=status,actual_bench_rows=count,
        independent_account_engine=False,historical_publication_certified=False,goal_complete=False))
    print('INDEPENDENT_VIX_BETA_VERIFIED',states,known,terms,ic_rows,nav_points,status,count,flush=True)


if __name__=='__main__':main()
