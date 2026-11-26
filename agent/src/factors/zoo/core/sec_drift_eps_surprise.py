"""Independent monthly SEC-EPS adaptation of source drift/surprise arithmetic."""
import numpy as np
import pandas as pd

__alpha_meta__={
 'id':'core_sec_drift_eps_surprise','theme':['growth'],
 'formula_latex':'g_t=EPS_t-EPS_{t-12};u_t=g_t-mean(g_{t-3j},j=1..8);alpha_t=u_t/std_1(u_{t-3j},j=1..8)',
 'columns_required':['fund:basic_eps_snapshot'],'universe':['equity_us'],'frequency':['1M'],
 'decay_horizon':21,'min_warmup_bars':22,'stage':'research',
 'notes':'Local independent OpenSourceAP9f053398 monthly arithmetic adaptation,not analyst consensus or Compustatepspxq replication. Means/std skip missing as pinned source;sample SD>1e-10 requires>=2finite prior innovations,not eight distinct announcements. Up to61monthly observations can enter recursive history. Caller owns SEC clocks,quarter selection,units and missingness;old QC-SUE failure retained.'}

def moments(frames):
 values=[f.to_numpy(dtype=float) for f in frames];count=sum(np.isfinite(v) for v in values)
 total=sum(np.where(np.isfinite(v),v,0.) for v in values)
 mean=np.divide(total,count,out=np.full_like(total,np.nan),where=count>0)
 squares=sum(np.where(np.isfinite(v),(v-mean)**2,0.) for v in values)
 variance=np.divide(squares,count-1,out=np.full_like(total,np.nan),where=count>1)
 return pd.DataFrame(mean,index=frames[0].index,columns=frames[0].columns),pd.DataFrame(np.sqrt(variance),index=frames[0].index,columns=frames[0].columns)

def compute(panel):
 eps=panel['fund:basic_eps_snapshot'].astype(float)
 if not isinstance(eps.index,pd.DatetimeIndex) or eps.empty or eps.index.tz is not None or not eps.index.is_unique or not eps.index.is_monotonic_increasing or not eps.columns.is_unique:raise ValueError('Unique ordered local monthly EPS grid required')
 months=eps.index.to_period('M').asi8
 if len(months)>1 and not np.all(np.diff(months)==1):raise ValueError('Exactly one EPS snapshot per consecutive month required')
 eps=eps.where(np.isfinite(eps));growth=eps-eps.shift(12);growth=growth.where(np.isfinite(growth))
 drift,_=moments([growth.shift(3*j) for j in range(1,9)]);innovation=growth-drift
 _,sd=moments([innovation.shift(3*j) for j in range(1,9)])
 return (innovation/sd.where(sd>1e-10)).replace([np.inf,-np.inf],np.nan)
