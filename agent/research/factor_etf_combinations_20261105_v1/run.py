"""One immutable run of four ETF combinations and seven controls, two costs."""
from pathlib import Path
from datetime import datetime, timezone
from functools import lru_cache
import json
import hashlib
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from pandas.tseries.holiday import USFederalHolidayCalendar
from .signals import form
from .account import simulate

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x') as f:json.dump(v,f,indent=2,sort_keys=True,allow_nan=False)


@lru_cache(None)
def calendar():
    assert xcals.__version__=='4.13.2'
    return xcals.get_calendar('XNYS',start='2013-01-01',end='2027-01-31').schedule


def clocks(data):
    cal=calendar();dates=cal.loc['2015-01-02':'2026-09-30'].index
    holidays=set(USFederalHolidayCalendar().holidays('2013-01-01','2027-01-31'))
    bank=[d for d in cal.index if d not in holidays]
    settles={}
    for date in dates:
        day=str(date.date());lag=3 if day<'2017-09-05' else 2 if day<'2024-05-28' else 1
        future=[d for d in bank if d>date][:lag]
        settles[day]=str(future[-1].date())
    pays={}
    for s,actions in data['dividends'].items():
        for d,a in actions.items():
            future=cal.index[cal.index>=pd.Timestamp(a['pay_date'])]
            pays[s,d]=str(future[0].date()) if len(future) else None
    return [str(x.date()) for x in dates],settles,pays


def metrics(result):
    curve=result['curve'];nav=np.array([100000.]+[float(r['nav']) for r in curve]);r=nav[-1]/nav[0]-1
    peak=np.maximum.accumulate(nav);dd=1-nav/peak
    years={};previous=nav[0]
    for year in sorted(set(r['date'][:4] for r in curve)):
        end=float([r['nav'] for r in curve if r['date'].startswith(year)][-1]);years[year]=end/previous-1;previous=end
    blocks={};previous=nav[0]
    for label,start,end in [('2015_2018','2015-01-02','2018-12-31'),('2019_2022','2019-01-01','2022-12-31'),('2023_2026Sep','2023-01-01','2026-09-30')]:
        value=float([r['nav'] for r in curve if start<=r['date']<=end][-1]);blocks[label]=value/previous-1;previous=value
    fills=[e for e in result['events'] if e['kind']=='fill']
    annualized=(1+r)**(365.2425/((pd.Timestamp(curve[-1]['date'])-pd.Timestamp(curve[0]['date'])).days+1))-1
    return {'return':r,'cagr':annualized,'max_close_drawdown':float(dd.max()),'end_nav':float(nav[-1]),
        'annual_returns':years,'block_returns':blocks,'average_gross':float(np.mean([float(r['gross']) for r in curve])),
        'fills':len(fills),'fees':sum(float(e['fee']) for e in fills),'slippage':sum(float(e['slippage']) for e in fills),
        'turnover_initial_capital':sum(e['quantity']*float(e['price']) for e in fills)/100000,
        'expired_order_quantity':sum(o['expired'] for o in result['orders']),
        'capacity_binding_orders':sum(o['capacity']<o['requested'] for o in result['orders']),
        'cash_limited_orders':sum(o['filled']<min(o['capacity'],o['requested']) for o in result['orders']),
        'end_receivables':curve[-1]['receivables'],'sessions':len(curve)}


def main():
    protocol=read(HERE/'protocol.json');admission=read(HERE/'data_admission_v2.json');data=read(HERE/'data.json')
    assert admission['status']=='PASS_WITH_DECLARED_LIMITS' and data['data_admission_sha256']==sha(HERE/'data_admission_v2.json')
    for p,d in admission['sources'].items():assert sha(p)==d,p
    out=HERE/'execution';out.mkdir(exist_ok=False)
    files=[p for p in HERE.iterdir() if p.is_file() and p.suffix in {'.py','.json'}]
    seal={'started_at_utc':datetime.now(timezone.utc).isoformat(),'sources':{str(p):sha(p) for p in files},'orders_enabled':False}
    save(out/'implementation_seal.json',seal)
    formation,tr=form(data,calendar());save(out/'formation.json',formation)
    save(out/'formation_seal.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'sha256':sha(out/'formation.json'),
        'decisions':len(formation),'causal_prefix_checks':len(formation),'economic_results_computed':False})
    days,settles,pays=clocks(data);save(out/'clocks.json',{'settlements':settles,'payments':{s+':'+d:v for (s,d),v in pays.items()}})
    results=[]
    for cost,settings in protocol['costs'].items():
        for name in list(protocol['candidates'])+protocol['controls']:
            folder=out/(cost+'__'+name);folder.mkdir()
            result=simulate(name,settings,data,formation,days,settles,pays)
            summary={'name':name,'cost':cost,**metrics(result),'orders_enabled':False,'independent_oos_verified':False}
            save(folder/'account.json',result);save(folder/'summary.json',summary);results.append(summary)
            print(json.dumps(summary),flush=True)
    for p,d in seal['sources'].items():assert sha(p)==d,p
    save(out/'summary.json',{'accounts':results,'completed_at_utc':datetime.now(timezone.utc).isoformat(),'orders_enabled':False})


if __name__=='__main__':main()
