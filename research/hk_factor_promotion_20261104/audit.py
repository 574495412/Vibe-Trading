"""Independent Decimal cash/position reconstruction and scalar factor verification."""
from __future__ import annotations
import argparse,collections,json,math,statistics
from decimal import Decimal
from pathlib import Path
import pandas as pd
import run

def D(value):return Decimal(str(value))

def audit_account(result,p,cal,frames):
    cash=D(p['initial_cash_hkd']);receivable=Decimal(0);shares=collections.defaultdict(Decimal)
    trades=collections.defaultdict(list);dividends=collections.defaultdict(list)
    for row in result['fills']:trades[row['date']].append(row)
    for row in result['dividends']:dividends[row['date']].append(row)
    maximum=Decimal(0);errors=[]
    for row in result['curve']:
        date=row['date'];day=pd.Timestamp(date)
        expected={s:q*D(frames[s].at[day,'dividend']) for s,q in shares.items() if q and frames[s].at[day,'dividend']}
        actual=collections.defaultdict(Decimal)
        for item in dividends[date]:actual[item['symbol']]+=D(item['amount'])
        for s in set(expected)|set(actual):
            err=abs(expected.get(s,Decimal(0))-actual[s]);maximum=max(maximum,err)
            if err>D('0.00001'):errors.append('dividend_entitlement')
        receivable+=sum(actual.values(),Decimal(0))
        for fill in trades[date]:
            signal=pd.Timestamp(fill['signal_date']);i=cal.index.get_loc(signal)
            if cal.index[i+1]!=day:errors.append('not_next_session_execution')
            q,price,fee=D(fill['quantity']),D(fill['price']),D(fill['fee']);s=fill['symbol']
            if abs(price-D(frames[s].at[day,'open']))>D('0.00000001'):errors.append('not_source_open')
            expectedfee=max(D(p['minimum_cost_hkd']),q*price*D(result['cost_bps'])/D(10000))
            if abs(expectedfee-fee)>D('0.00000001'):errors.append('incorrect_fee')
            if fill['side']=='BUY':shares[s]+=q;cash-=q*price+fee
            elif fill['side']=='SELL':shares[s]-=q;cash+=q*price-fee
            else:errors.append('invalid_side')
            if cash<D('-0.00001') or shares[s]<D('-0.00000001'):errors.append('negative_cash_or_position')
        market=sum((q*D(frames[s].at[day,'close']) for s,q in shares.items() if q),Decimal(0))
        reserve=sum((max(D(p['minimum_cost_hkd']),q*D(frames[s].at[day,'close'])*D(result['cost_bps'])/D(10000)) for s,q in shares.items() if q>D('0.0000000001')),Decimal(0))
        for key,value in [('cash',cash),('receivables',receivable),('market_value',market),('nav',cash+receivable+market),('net_liquidation_nav',cash+receivable+market-reserve)]:
            err=abs(D(row[key])-value);maximum=max(maximum,err)
            if err>D('0.00001'):errors.append('ledger_mismatch:'+key)
    return {'strategy_id':result['strategy_id'],'cost_bps':result['cost_bps'],'checked_days':len(result['curve']),
            'checked_fills':len(result['fills']),'max_absolute_error_hkd':str(maximum),'errors':dict(collections.Counter(errors)),
            'arithmetic_consistent':not errors,'market_source_certified':False}

def scalar_scores(p,cal,frames,scores):
    checked=0;maximum=0.
    for day in sorted(run.monthly_dates(cal)):
        i=cal.index.get_loc(day)
        if i<252 or not '2019-01-01'<=str(day.date())<'2026-01-01':continue
        raw={name:{} for name in scores}
        for s in p['members']:
            prices=frames[s].total_return_index.iloc[i-252:i+1].tolist()
            returns=[b/a-1 for a,b in zip(prices,prices[1:])]
            sigma=statistics.stdev(returns[-63:])
            raw['core_low_volatility_63'][s]=-sigma
            raw['core_risk_adjusted_momentum_252_21'][s]=(prices[-22]/prices[0]-1)/sigma
            raw['core_path_efficiency_63'][s]=(prices[-1]/prices[-64]-1)/sum(abs(x) for x in returns[-63:])
        for name,values in raw.items():
            mean=statistics.mean(values.values());std=statistics.stdev(values.values())
            for s,value in values.items():
                err=abs((value-mean)/std-float(scores[name].at[day,s]));maximum=max(maximum,err);checked+=1
                if err>1e-8:raise AssertionError((name,str(day),s,err))
    return {'scalar_cells_checked':checked,'maximum_error':maximum,'consistent':True}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--yahoo',type=Path,required=True);a.add_argument('--tencent',type=Path,required=True);a.add_argument('--results',type=Path,required=True)
    args=a.parse_args();p,cal,frames,_=run.inputs(args.yahoo,args.tencent);scores,_=run.score_panels(p,frames)
    accounts=[]
    for path in sorted(args.results.glob('*bps.json')):
        result=json.loads(path.read_text());item=audit_account(result,p,cal,frames);item['account_sha256']=run.sha(path);accounts.append(item)
    receipt={'scope':'Independent code and Decimal arithmetic; same downloaded sources, no external audit certification',
             'accounts':accounts,'factors':scalar_scores(p,cal,frames,scores),'all_arithmetic_consistent':all(x['arithmetic_consistent'] for x in accounts)}
    if (args.results/'independent_audit.json').exists():raise FileExistsError('Audit receipt already exists')
    run.write(args.results/'independent_audit.json',receipt)
    print(json.dumps({'accounts':len(accounts),'all_consistent':receipt['all_arithmetic_consistent'],'factors':receipt['factors']}))
