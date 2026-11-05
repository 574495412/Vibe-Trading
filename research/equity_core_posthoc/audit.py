"""Reconstruct recorded cash, settlement, holdings and NAV without the account engine."""
from collections import defaultdict
from decimal import Decimal, getcontext
from pathlib import Path
from datetime import date
import csv, json, math
getcontext().prec = 40
D = Decimal
root = Path(__file__).resolve().parent / 'result'
summary = json.loads((root/'result.json').read_text())
max_error = D(0)
counts = {'accounts':0, 'daily_points':0, 'fills':0}
for case in summary['results']:
    label = f"{case['strategy']}_{int(case['cost_per_side']*10000)}bp"
    with (root/f'{label}_nav.csv').open() as f: days = list(csv.DictReader(f))
    with (root/f'{label}_trades.csv').open() as f: fills = list(csv.DictReader(f))
    grouped=defaultdict(list)
    for t in fills: grouped[t['day']].append(t)
    cash=D(10000); shares=dict.fromkeys(summary['symbols'],0); pending=[]
    for i,day in enumerate(days):
        due=[amount for at,amount in pending if at<=i]
        cash+=sum(due); pending=[x for x in pending if x[0]>i]
        trades=grouped[day['day']]
        assert [int(t['quantity'])<0 for t in trades]==sorted([int(t['quantity'])<0 for t in trades],reverse=True)
        for t in trades:
            qty=int(t['quantity']);symbol=t['symbol']; price=D(t['open']); gross=abs(qty)*price; cost=gross*D(str(case['cost_per_side']))
            assert abs(D(t['gross'])-gross)<D('0.00000001')
            assert abs(D(t['cost'])-cost)<D('0.00000001')
            if qty<0: pending.append((i+3,gross-cost))
            else: cash-=gross+cost
            shares[symbol]+=qty
            assert shares[symbol]>=0 and cash >= D('-0.000001')
        for s in shares: assert shares[s]==int(day[s])
        receivable=sum((value for _,value in pending),D(0));mv=D(day['market_value'])
        expected=cash+receivable+mv*(1-D(str(case['cost_per_side'])))
        for key, value in [('cash',cash),('receivables',receivable),('exit_reserve_nav',expected)]:
            err=abs(D(day[key])-value);max_error=max(max_error,err);assert err<D('0.000001'),(label,day['day'],key,err)
        counts['daily_points']+=1
    counts['fills']+=len(fills);counts['accounts']+=1
    assert abs(D(days[-1]['exit_reserve_nav'])-D(str(case['end_exit_reserve_nav'])))<D('0.000001')
    values=[10000.0]+[float(row['exit_reserve_nav']) for row in days]
    peak=values[0]; drawdown=0.0
    for value in values:
        peak=max(peak,value); drawdown=max(drawdown,1-value/peak)
    returns=[b/a-1 for a,b in zip(values,values[1:])]
    mean=math.fsum(returns)/len(returns)
    sigma=math.sqrt(math.fsum((r-mean)**2 for r in returns)/(len(returns)-1))
    elapsed=(date.fromisoformat(days[-1]['day'])-date.fromisoformat(days[0]['day'])).days+1
    assert abs(case['total_return']-(values[-1]/10000-1))<1e-10
    assert abs(case['cagr']-((values[-1]/10000)**(365/elapsed)-1))<1e-10
    assert abs(case['daily_close_mdd']-drawdown)<1e-10
    assert abs(case['sharpe_252']-mean/sigma*math.sqrt(252))<1e-10
print(json.dumps({**counts,'maximum_decimal_error_usd':str(max_error),'scope':'cash, delayed settlements, recorded holdings and reserve NAV from same inputs; not independent price or disclosure verification'},indent=2))
