from pathlib import Path
import csv, json, math, importlib.util, copy
from datetime import date, timedelta
from decimal import Decimal, getcontext
from collections import defaultdict
getcontext().prec = 40
D = Decimal
root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('independent_spot_subject', root/'spot_replay.py')
subject = importlib.util.module_from_spec(spec); spec.loader.exec_module(subject)
data, hashes = subject.load()
summary = json.loads((root/'spot_results.json').read_text())
assert hashes == summary['raw_file_sha256']
errors = defaultdict(float)
num_days=num_trades=0

def near(label, a,b,tol=1e-7):
    error=abs(float(a)-float(b)); errors[label]=max(errors[label],error)
    assert error <= tol, (label,a,b,error)

for result in summary['results']:
    name=result['scenario']; fee=D(str(result['fee'])); slip=D(str(result['slippage']))
    with (root/(name+'_nav.csv')).open() as f: nav=list(csv.DictReader(f))
    with (root/(name+'_trades.csv')).open() as f: trades=list(csv.DictReader(f))
    by_day=defaultdict(list)
    for t in trades: by_day[t['date']].append(t)
    cash=D('1000'); qty={s:D(0) for s in subject.SYMBOLS}; values=[1000.0]
    prior_nav={}
    for row in nav:
        day=row['date']; tday=by_day.get(day,[]); prices={s:D(str(data[s][day]['open'])) for s in qty}
        assert [D(t['quantity']) < 0 for t in tday] == sorted([D(t['quantity']) < 0 for t in tday], reverse=True), (name,day,'sell ordering')
        # Compute desired quantities using only prior close, independently of replay's pending state.
        sig=(date.fromisoformat(day)-timedelta(days=2+result['extra_delay_days'])).isoformat()
        have_signal=(not result['fixed_80_hold'] and sig in prior_nav and (date.fromisoformat(sig)+timedelta(days=1)).weekday()==result['decision_weekday'])
        if result['fixed_80_hold'] and day == result['start']:
            target={s:D(400)/prices[s] for s in qty}
        elif have_signal:
            past=(date.fromisoformat(sig)-timedelta(days=28)).isoformat()
            target={s:(D('0.4')*prior_nav[sig]/D(str(data[s][sig]['close'])) if data[s][sig]['close']>data[s][past]['close'] else D(0)) for s in qty}
        else:
            target=None
        if target is None:
            assert not tday, (name,day,'unexpected trade')
        else:
            sales={s:min(D(0),target[s]-qty[s]) for s in qty}
            cash_after_sell=cash+sum(-sales[s]*prices[s]*(1-slip)*(1-fee) for s in qty)
            demand={s:max(D(0),target[s]-(qty[s]+sales[s])) for s in qty}
            needed=sum(demand[s]*prices[s]*(1+slip)*(1+fee) for s in qty)
            scale=min(D(1),cash_after_sell/needed) if needed else D(1)
            expected={s:sales[s]+demand[s]*scale for s in qty}
            observed=defaultdict(Decimal)
            for t in tday: observed[t['symbol']]+=D(t['quantity'])
            for s in qty: near('target_quantity',observed[s],expected[s],1e-8)
        for t in tday:
            s=t['symbol']; dq=D(t['quantity']); px=prices[s]
            near('reference_open',D(t['reference_open']),px,1e-8)
            execution=px*(1+slip) if dq>0 else px*(1-slip)
            near('fill_price',D(t['fill_price']),execution,1e-7)
            fee_paid=abs(dq)*execution*fee
            near('fee',D(t['fee']),fee_paid,1e-7)
            cash -= dq*execution + fee_paid
            qty[s] += dq
            assert cash >= D('-0.0000001') and qty[s]>=D('-0.0000000001'), (name,day,'cash or inventory')
        reconstructed=cash+sum(qty[s]*D(str(data[s][day]['close'])) for s in qty)
        near('cash',D(row['cash']),cash,1e-6)
        near('nav',D(row['nav']),reconstructed,1e-6)
        for s in qty: near('quantity',D(row[s]),qty[s],1e-8)
        prior_nav[day]=reconstructed; values.append(float(reconstructed));num_days+=1
    num_trades+=len(trades)
    peak=values[0]; dd=0
    for v in values: peak=max(peak,v); dd=max(dd,1-v/peak)
    rets=[b/a-1 for a,b in zip(values,values[1:])]
    mean=math.fsum(rets)/len(rets); sd=math.sqrt(math.fsum((x-mean)**2 for x in rets)/(len(rets)-1))
    near('final_nav',result['final_nav_usdt'],values[-1],1e-6)
    near('total_return',result['total_return'],values[-1]/1000-1,1e-9)
    near('cagr',result['cagr'],(values[-1]/1000)**(365/len(nav))-1,1e-9)
    near('drawdown',result['max_daily_close_drawdown'],dd,1e-9)
    near('sharpe',result['daily_sharpe_zero_rf'],mean/sd*math.sqrt(365),1e-9)
    assert len(trades)==result['trade_count'] and len(nav)==result['days']

changed=copy.deepcopy(data)
cut='2026-05-01'
for s in subject.SYMBOLS:
    for day,bar in changed[s].items():
        if day>=cut:
            bar['open']*=1.7;bar['close']*=1.7;bar['volume']*=2
for delay in (0,1):
    for weekday in (0,2,3):
        args={'fee':.002,'slip':.0006,'delay':delay,'weekday':weekday}
        _,old_nav,old_trades=subject.replay(data,'2025-01-01',**args)
        _,new_nav,new_trades=subject.replay(changed,'2025-01-01',**args)
        assert [r for r in old_nav if r['date']<cut]==[r for r in new_nav if r['date']<cut]
        assert [r for r in old_trades if r['date']<cut]==[r for r in new_trades if r['date']<cut]
print(json.dumps({'scenarios':len(summary['results']),'daily_records':num_days,'trades':num_trades,'max_abs_errors':errors,'future_perturbation_cases':6,'raw_hashes_match':True},indent=2))
