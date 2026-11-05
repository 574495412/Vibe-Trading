"""Frozen HK cohort factor accounts and non-trading shadow observations."""
from __future__ import annotations
import argparse,datetime as dt,hashlib,importlib.util,json,math,sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'agent'))
from src.factors.zoo.core import low_volatility_63,risk_adjusted_momentum_252_21,path_efficiency_63
MODULES=[low_volatility_63,risk_adjusted_momentum_252_21,path_efficiency_63]
TA=Path('/Users/chrise/GitHub/TradingAgents')
spec=importlib.util.spec_from_file_location('hk_existing_calendar',TA/'tradingagents/research/equities/data.py')
calendar_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(calendar_module)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')

def inputs(yahoo,tencent):
    p=json.loads((ROOT/'protocol.json').read_text())
    ym=json.loads((yahoo/'manifest.json').read_text());tm=json.loads((tencent/'manifest.json').read_text())
    yr={r['symbol']:r for r in ym['symbols']};tr={r['symbol']:r for r in tm['symbols']}
    end=min(ym['requested_end_exclusive'],tm['end_exclusive'])
    cal=calendar_module.sessions('HK',p['history_start'],end)
    frames={};quality=[]
    for symbol in p['members']+[p['benchmark']]:
        yf=yahoo/(symbol+'.csv');tf=tencent/(symbol+'.csv')
        if sha(yf)!=yr[symbol]['csv_sha256'] or sha(tf)!=tr[symbol]['csv_sha256']:raise ValueError('Input hash mismatch')
        y=pd.read_csv(yf,index_col='date',parse_dates=True);t=pd.read_csv(tf,index_col='date',parse_dates=True)
        f=t.reindex(cal.index).copy();f['dividend']=y.dividend.reindex(cal.index);f['split']=y.split.reindex(cal.index)
        fields=['open','high','low','close','volume','dividend','split']
        invalid=f[fields].isna().any(axis=1)|(f[['open','high','low','close','volume']]<=0).any(axis=1)
        invalid |= (f.high<f[['open','close','low']].max(axis=1))|(f.low>f[['open','close','high']].min(axis=1))
        if (f['split'].dropna()!=1).any():raise ValueError('Nominal split reconstruction is not supported')
        quality.append({'symbol':symbol,'calendar_rows':len(cal),'invalid_dates':cal.index[invalid].strftime('%F').tolist(),
                        'source_extra_dates':t.index.difference(cal.index).strftime('%F').tolist(),
                        'yahoo_sha256':sha(yf),'nominal_price_sha256':sha(tf),
                        'nominal_price_source':tm.get('source','Tencent unadjusted'),
                        'dividend_claims':int((f.dividend>0).sum())})
        # No invented prices; invalid source observations are explicitly unknown.
        f.loc[invalid,['open','high','low','close','volume']]=np.nan
        f['valid']=~invalid
        # A new price segment starts at an arbitrary scale after every gap.
        # Scores additionally require the whole lookback to remain valid.
        values=[];value=100.;previous=None
        for row in f.itertuples():
            if not row.valid:values.append(float('nan'));previous=None;continue
            value=100. if previous is None else value*(row.close+row.dividend)/previous
            values.append(value);previous=row.close
        f['total_return_index']=values;frames[symbol]=f
    return p,cal,frames,quality

def score_panels(p,frames):
    close=pd.DataFrame({s:frames[s].total_return_index for s in p['members']})
    scores={};checks={}
    for module in MODULES:
        factor=module.__alpha_meta__['id'];warmup=module.__alpha_meta__['min_warmup_bars']
        valid=close.rolling(warmup,min_periods=warmup).count()==warmup
        score=module.compute({'close':close}).where(valid)
        # Preserve identical all-member cross section; never shrink based on outcomes.
        score.loc[~score.notna().all(axis=1),:]=np.nan
        for i in [500,1000,len(close)-10]:
            prefix=module.compute({'close':close.iloc[:i+1]}).where(valid.iloc[:i+1])
            prefix.loc[~prefix.notna().all(axis=1),:]=np.nan
            pd.testing.assert_frame_equal(score.iloc[:i+1],prefix)
        scores[factor]=score;checks[factor]={'prefix_causality':True,'module_sha256':sha(module.__file__),'warmup':warmup}
    return scores,checks

def monthly_dates(cal):
    idx=cal.index
    return set(idx[:-1][idx[:-1].month!=idx[1:].month])

def pick(p,frames,scores,name,day):
    if name=='same_cohort_equal_weight_80pct':chosen=p['members']
    elif name=='2800_HK_80pct':chosen=[p['benchmark']]
    else:
        row=scores[name].loc[day]
        if row.isna().any():return None
        chosen=sorted(row.index,key=lambda s:(-float(row[s]),s))[:p['top_n']]
    if any(not frames[s].at[day,'valid'] for s in chosen):return None
    return {s:p['gross_target']/len(chosen) for s in chosen}

def replay(p,cal,frames,scores,name,bps):
    initial=float(p['initial_cash_hkd']);cash=initial;receivables=0.;shares={s:0. for s in frames}
    rate=bps/10000.;floor=p['minimum_cost_hkd'];monthly=monthly_dates(cal)
    pending=None;curve=[];fills=[];distributions=[];selections=[];unknown_decisions=[];no_fills=[]
    start,end=p['historical_account'];dates=cal.index[(cal.index>=start)&(cal.index<end)]
    # First account day may execute a decision formed on the previous month end.
    before=cal.index[cal.index<start][-1]
    first=pick(p,frames,scores,name,before) if before in monthly else None
    if first is not None:pending=(before,{s:initial*first.get(s,0.)/frames[s].at[before,'close'] if first.get(s,0.) else 0. for s in shares})
    for day in dates:
        # Entitlement uses shares carried into ex-date, before this day's fills.
        for s,q in shares.items():
            if q and not frames[s].at[day,'valid']:raise ValueError(f'Unknown held mark: {s} {day.date()}')
            amount=q*frames[s].at[day,'dividend']
            if q and amount:
                receivables+=amount;distributions.append({'date':str(day.date()),'symbol':s,'amount':amount})
        if pending is not None:
            signal,target=pending;pending=None
            executable={s:frames[s].at[day,'open'] for s in shares if frames[s].at[day,'valid']}
            deltas={s:target[s]-shares[s] for s in shares}
            for s in sorted(shares):
                if abs(deltas[s])>1e-10 and s not in executable:no_fills.append({'date':str(day.date()),'symbol':s,'reason':'invalid_open'})
            for s in sorted(executable):
                q=-min(0.,deltas[s]);price=executable[s]
                if q<=1e-10:continue
                fee=max(floor,q*price*rate)
                if cash+q*price-fee < -1e-10:
                    no_fills.append({'date':str(day.date()),'symbol':s,'reason':'insufficient_cash_for_minimum_sell_fee'})
                    continue
                cash+=q*price-fee;shares[s]-=q
                fills.append({'date':str(day.date()),'signal_date':str(signal.date()),'symbol':s,'side':'SELL','quantity':q,'price':price,'fee':fee})
            buys={s:max(0.,deltas[s]) for s in executable if deltas[s]>1e-10}
            def spend(scale):return sum(q*scale*executable[s]+max(floor,q*scale*executable[s]*rate) for s,q in buys.items()) if scale else 0.
            scale=1.
            if spend(scale)>cash:
                lo,hi=0.,1.
                for _ in range(60):
                    mid=(lo+hi)/2
                    if spend(mid)<=cash:lo=mid
                    else:hi=mid
                scale=lo
            for s,q in sorted(buys.items()):
                q*=scale
                if q<=1e-10:continue
                price=executable[s];fee=max(floor,q*price*rate);cash-=q*price+fee;shares[s]+=q
                fills.append({'date':str(day.date()),'signal_date':str(signal.date()),'symbol':s,'side':'BUY','quantity':q,'price':price,'fee':fee})
        market_value=sum(q*frames[s].at[day,'close'] for s,q in shares.items() if q)
        reserve=sum(max(floor,q*frames[s].at[day,'close']*rate) for s,q in shares.items() if q>1e-10)
        nav=cash+receivables+market_value
        if cash < -1e-7 or any(q < -1e-7 for q in shares.values()):raise ValueError('Cash/position violation')
        curve.append({'date':str(day.date()),'cash':cash,'receivables':receivables,'market_value':market_value,'nav':nav,'exit_reserve':reserve,'net_liquidation_nav':nav-reserve})
        if day in monthly:
            weights=pick(p,frames,scores,name,day)
            if weights is None:unknown_decisions.append(str(day.date()));continue
            target={s:nav*weights.get(s,0.)/frames[s].at[day,'close'] if weights.get(s,0.) else 0. for s in shares}
            pending=(day,target);selections.append({'date':str(day.date()),'weights':weights})
    frame=pd.DataFrame(curve).set_index('date');daily=frame.net_liquidation_nav.copy();daily.index=pd.to_datetime(daily.index)
    metrics={}
    for label,(a,b) in {'all':p['historical_account'],'train':p['train'],'validation':p['validation'],'oos':p['retrospective_oos']}.items():
        part=daily[(daily.index>=a)&(daily.index<b)];prior=daily[daily.index<a];base=float(prior.iloc[-1]) if len(prior) else initial
        values=pd.concat([pd.Series([base],index=[part.index[0]-pd.Timedelta(days=1)]),part]);returns=values.pct_change().dropna()
        years=(part.index[-1]-pd.Timestamp(a)).days/365.25
        metrics[label]={'net_return':float(part.iloc[-1]/base-1),'cagr':float((part.iloc[-1]/base)**(1/years)-1),
                        'max_close_drawdown':float((1-values/values.cummax()).max()),'sharpe_zero_rf_252':float(returns.mean()/returns.std(ddof=1)*np.sqrt(252)),
                        'sessions':len(part),'start_nav':base,'end_nav':float(part.iloc[-1])}
    return {'strategy_id':name,'cost_bps':bps,'metrics':metrics,'fills':fills,'dividends':distributions,'curve':curve,
            'selections':selections,'unknown_decisions':unknown_decisions,'unfilled':no_fills,'orders_enabled':False,
            'promotion_status':'NOT_PROMOTED_RESEARCH_ONLY','fractional_shares':True}

def shadow(p,cal,frames,scores,output,extra_evidence=None):
    if output.exists():raise FileExistsError('Never overwrite frozen observation')
    latest=cal.index[-1];nextcal=calendar_module.sessions('HK',str(latest.date()),str((latest+pd.Timedelta(days=45)).date()))
    next_open=nextcal.iloc[1]['open'].isoformat();monthends=monthly_dates(nextcal)
    nextdecision=min(d for d in monthends if d>=latest)
    result={'schema':'hk-factor-shadow.v1','generated_at':dt.datetime.now(dt.timezone.utc).isoformat(),
            'latest_data_cutoff':min(str(f.close.dropna().index[-1].date()) for f in frames.values()),
            'requested_session':str(latest.date()),'signal_at_utc':(cal.iloc[-1]['close']+pd.Timedelta(minutes=5)).isoformat(),
            'next_session_open_utc':next_open,'next_scheduled_decision':str(nextdecision.date()),
            'promotion_status':'NOT_PROMOTED_RESEARCH_SHADOW','orders_enabled':False,'paper_orders_enabled':False,
            'protocol_sha256':sha(ROOT/'protocol.json'),'source_amendment_sha256':sha(ROOT/'source_amendment_v1.json'),
            'strategies':[]}
    for name,score in scores.items():
        weights=pick(p,frames,scores,name,latest)
        result['strategies'].append({'strategy_id':name,'target_weights':weights,'cash_weight':1-sum(weights.values()) if weights else None,
                                    'scores':{k:None if pd.isna(v) else float(v) for k,v in score.loc[latest].items()},
                                    'status':'ready_for_observation' if weights else 'unknown_inputs',
                                    'orders_enabled':False,'promotion_status':'NOT_PROMOTED_RESEARCH_SHADOW'})
    if extra_evidence:result['capture_files']=extra_evidence
    output.parent.mkdir(parents=True,exist_ok=True);write(output,result);return result

def main():
    a=argparse.ArgumentParser();a.add_argument('--yahoo',type=Path,required=True);a.add_argument('--tencent',type=Path,required=True)
    a.add_argument('--output',type=Path);a.add_argument('--freeze',type=Path);args=a.parse_args()
    p,cal,frames,quality=inputs(args.yahoo,args.tencent);scores,checks=score_panels(p,frames)
    if args.freeze:shadow(p,cal,frames,scores,args.freeze)
    if args.output:
        if args.output.exists():raise FileExistsError('Use a new results directory')
        args.output.mkdir(parents=True);write(args.output/'data_quality.json',quality);write(args.output/'causality.json',checks)
        accounts=[]
        for name in list(scores)+p['comparators']:
            for bps in p['cost_bps_per_side']:
                try:
                    result=replay(p,cal,frames,scores,name,bps);stem=f'{name}_{bps}bps'
                    write(args.output/(stem+'.json'),result)
                    pd.DataFrame(result['curve']).to_csv(args.output/(stem+'_nav.csv'),index=False)
                    accounts.append({k:result[k] for k in ['strategy_id','cost_bps','metrics','promotion_status']})
                except Exception as e:accounts.append({'strategy_id':name,'cost_bps':bps,'error':str(e),'promotion_status':'UNKNOWN_INPUTS'})
        result={'protocol_sha256':sha(ROOT/'protocol.json'),'source_amendment_sha256':sha(ROOT/'source_amendment_v1.json'),
                'capture_manifests':{str(args.yahoo/'manifest.json'):sha(args.yahoo/'manifest.json'),str(args.tencent/'manifest.json'):sha(args.tencent/'manifest.json')},
                'accounts':accounts,'orders_enabled':False,'paper_orders_enabled':False,'promotion_status':'NOT_PROMOTED_RESEARCH_ONLY'}
        write(args.output/'summary.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
