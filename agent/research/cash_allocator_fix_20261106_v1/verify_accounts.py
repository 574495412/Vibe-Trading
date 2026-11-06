"""Independent cash/share reconciliation plus existing native benchmark parity.

Does not import the screening engine or its metric/settlement functions.
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path
import hashlib
import json
import gzip
import argparse
import exchange_calendars as xcals
from pandas.tseries.holiday import USFederalHolidayCalendar
import pandas as pd

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'earnings_factor_rd_20261106_v1'
DATA = HERE.parent / 'cash_yield_combinations_20261105_v1'
D = Decimal


def read(path):
    return json.load(gzip.open(path, 'rt')) if str(path).endswith('.gz') else json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)


def run(out):
    expected_accounts = read(out / 'summary.json')['accounts']
    assert len(expected_accounts) == len(list(out.glob('*__*.json.gz'))) == 40
    seal = read(out / 'pre_run_seal.json')
    assert sha(HERE / 'engine.py') == seal['engine_sha256']
    dividend_inputs = read(DATA / 'dividend_inputs.json')['symbols']
    dividend_inputs['FMC'] = {'rows': read(PRIOR / 'capture/FMC_dividends_parsed.json')['rows']}
    etf_data = read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')
    for symbol in ['QUAL', 'MTUM']:
        dividend_inputs[symbol] = {'rows': [r for d,r in etf_data['dividends'][symbol].items() if '2022-12-30' < d <= '2026-09-30']}
    splits = read(HERE.parent / 'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    raw = pd.read_parquet(HERE.parent / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet')
    raw = raw[(raw.date >= '2022-12-30') & (raw.date <= '2026-09-30')]
    close = {(r.historical_symbol, r.date): D(r.nominal_candidate_close) for r in raw.itertuples() if r.error is None}
    opening = {(r.historical_symbol, r.date): D(r.nominal_candidate_open) for r in raw.itertuples() if r.error is None}
    etfs = read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')['prices']
    for s in ['SPY', 'QQQ', 'QUAL', 'MTUM']:
        for date, row in etfs[s].items():
            close[s, date], opening[s, date] = D(row['close']), D(row['open'])
    for s, prices in read(DATA / 'distribution_child_quotes_v3.json')['quotes'].items():
        for date, row in prices.items():
            close[s, date], opening[s, date] = D(row['close']), D(row['open'])
    raw_volumes = pd.read_parquet(HERE.parent/'broad_price_units_20261105_v1/release_subset.parquet', columns=['ticker','date','volume'])
    raw_volume={(r.ticker,str(r.date.date())):D(str(r.volume)) for r in raw_volumes.itertuples()}
    volume={(r.historical_symbol,r.date):raw_volume[r.package_label,r.date] for r in raw.itertuples() if r.error is None}
    for symbol in ['SPY','QQQ','QUAL','MTUM']:
        for date,row in etfs[symbol].items():volume[symbol,date]=D(str(row['volume']))
    formation=read(PRIOR/'formation/decisions.json')
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2028-01-01').schedule
    federal = set(USFederalHolidayCalendar().holidays(start='2022-01-01', end='2028-01-01'))
    due = {}
    for date in cal.loc['2022-12-30':'2026-09-30'].index:
        future = [x for x in cal.index[cal.index > date][:8] if x not in federal]
        due[str(date.date())] = cal.loc[future[1 if date < pd.Timestamp('2024-05-28') else 0], 'close']
    journal_dir = out / 'independent_audit'
    journal_dir.mkdir(exist_ok=False)
    totals, benchmarks = [], []
    for path in sorted(out.glob('*__*.json.gz')):
        account = read(path)
        summary = account['summary']
        mode = summary['mode']
        assert mode == seal['mode']
        zero_cost = mode == 'zero_cost_cf'
        zero_stress = summary['assumption_case'] == 'unresolved_cash_zero'
        rows = account['curve']
        cash, fee_total = D(10000), D(0)
        positions = defaultdict(int)
        receivables, journal = [], []
        distribution_claims = {}
        fills = defaultdict(list)
        for fill in account['fills']:
            fills[fill['date']].append(fill)
        minimum = D(0) if zero_cost else D(2) if summary['cost'] == 'stress' else D(1)
        cash_rate = D(0) if zero_cost else D('.006' if summary['cost'] == 'stress' else '.003')
        slip_rate = D(0) if zero_cost else D('.002' if summary['cost'] == 'stress' else '.001')
        native_key = 'base' if summary['cost'] == 'standard' else 'double'
        target_by_day={t['date']:t for t in account['targets']}
        audit_by_day=defaultdict(list)
        for order in account['execution_audit']:audit_by_day[order['date']].append(order)
        expected_orders={}
        def replace_orders(day):
            t=target_by_day[day]
            assert t['positions_before']=={s:positions[s] for s in t['positions_before']}
            assert t['weights']=={s:w for s,w in formation[day]['allocations'][summary['strategy']]['weights'].items() if D(w)>0}
            return {(s,'buy' if q-positions[s]>0 else 'sell',day):abs(q-positions[s])
                    for s,q in {**dict.fromkeys(positions,0),**t['target_quantities']}.items() if q!=positions[s]}
        expected_orders=replace_orders('2022-12-30')
        max_difference = D(0)
        for row in rows:
            day = row['date']; session = pd.Timestamp(day)
            opened, end = cal.loc[session, 'open'], cal.loc[session, 'close'] + pd.Timedelta(minutes=5)
            previous_day=str(cal.index[cal.index<session][-1].date())
            for key in list(expected_orders):
                symbol,side,decision=key
                for a in splits.get(symbol,[]):
                    if a['date']==day:
                        ratio=D(a['numerator'])/D(a['denominator'])
                        if ratio>=2 and ratio==int(ratio):expected_orders[key]*=int(ratio)
                if (symbol,day) in [('WRB','2024-07-11'),('AMCR','2026-01-15')]:
                    expected_orders[key]=int(D(expected_orders[key])*(D('1.5') if symbol=='WRB' else D('.2')))
                if (symbol,day) in [('WRK','2024-07-08'),('HES','2025-07-18'),('CMA','2026-02-02'),('SEE','2026-04-09'),('JNPR','2025-07-02'),('ATVI','2023-10-13'),('CTLT','2024-12-18')]:
                    del expected_orders[key]
            actual_orders={(o['symbol'],o['side'],o['decision']):o['quantity'] for o in audit_by_day[day]}
            assert actual_orders==expected_orders,(path.name,day,'order intent')
            # Settle receipts already available by this opening.
            remaining = []
            for rec in receivables:
                if rec['due'] is not None and rec['due'] <= opened:
                    cash += rec['amount']
                    journal.append({'kind': 'payment', 'date': day, 'receipt': rec['key'], 'amount': str(rec['amount'])})
                else:
                    remaining.append(rec)
            receivables = remaining
            for child, claim in list(distribution_claims.items()):
                if claim['sell_date'] != day:
                    continue
                price = opening[child, day] * (1 - slip_rate)
                gross = claim['quantity'] * price
                charge = D(0) if zero_stress else max(minimum, gross * cash_rate)
                amount = D(0) if zero_stress else gross - charge
                fee_total += charge
                receivables.append({'key': 'distribution_proceeds:' + child + ':' + day,
                    'amount': amount, 'due': due[day]})
                journal.append({'kind': 'modeled_child_sale', 'date': day, 'symbol': child,
                    'quantity': str(claim['quantity']), 'price': str(price), 'fee': str(charge), 'net_proceeds': str(amount)})
                del distribution_claims[child]
            for parent, action_day, child, ratio in [('GE', '2024-04-02', 'GEV', D(1) / 4), ('FDX', '2026-06-01', 'FDXF', D(1) / 2), ('BWA', '2023-07-05', 'PHIN', D(1) / 5), ('MMM', '2024-04-01', 'SOLV', D(1) / 4), ('APTV', '2026-04-01', 'VGNT', D(1) / 3)]:
                if day == action_day and positions.get(parent, 0):
                    quantity = positions[parent] * ratio
                    sell_date = str(cal.index[cal.index > session][0].date())
                    distribution_claims[child] = {'quantity': quantity, 'sell_date': sell_date}
                    journal.append({'kind': 'child_entitlement', 'date': day, 'parent': parent, 'symbol': child,
                        'parent_quantity': positions[parent], 'quantity': str(quantity)})
            if day == '2024-07-08' and positions.get('WRK', 0):
                old = positions['WRK']; positions['WRK'] = 0
                distribution_claims['SW'] = {'quantity': D(old), 'sell_date': '2024-07-09'}
                amount = D(0) if zero_stress else D(5) * old
                receivables.append({'key': 'fixed_WRK_cash', 'amount': amount, 'due': None})
                journal.append({'kind': 'mixed_merger', 'date': day, 'symbol': 'WRK', 'old_quantity': old,
                    'child': 'SW', 'child_quantity': old, 'fixed_gross_cash': str(amount)})
            for parent, effective_day, child, ratio in [('HES', '2025-07-18', 'CVX', D('1.025')), ('CMA', '2026-02-02', 'FITB', D('1.8663'))]:
                if day == effective_day and positions.get(parent, 0):
                    old = positions[parent]; positions[parent] = 0
                    quantity = old * ratio
                    distribution_claims[child] = {'quantity': quantity, 'sell_date': str(cal.index[cal.index > session][0].date())}
                    journal.append({'kind': 'stock_merger', 'date': day, 'symbol': parent, 'old_quantity': old,
                        'child': child, 'ratio': str(ratio), 'child_quantity': str(quantity)})
            for s in list(positions):
                for a in splits.get(s, []):
                    if a['date'] != day:
                        continue
                    ratio = D(a['numerator']) / D(a['denominator'])
                    if positions[s] and ratio >= 2 and ratio == int(ratio):
                        before = positions[s]; positions[s] *= int(ratio)
                        journal.append({'kind': 'split', 'date': day, 'symbol': s, 'before': before, 'after': positions[s], 'ratio': str(ratio)})
                if positions[s] and (s, day) in [('WRB', '2024-07-11'), ('AMCR', '2026-01-15')]:
                    ratio = D(3) / 2 if s == 'WRB' else D(1) / 5
                    before = positions[s]; whole = int(before * ratio); residual = before * ratio - whole
                    positions[s] = whole
                    cash_equivalent = D(0) if zero_stress else residual * opening[s, day] * (1 - slip_rate) * (1 - cash_rate)
                    receivables.append({'key': 'split_fraction:' + s + ':' + day, 'amount': cash_equivalent, 'due': end})
                    journal.append({'kind': 'split_fraction', 'symbol': s, 'date': day,
                        'before': before, 'after': whole, 'fraction': str(residual), 'modeled_cash': str(cash_equivalent)})
            for symbol, merger_date, consideration in [('SEE', '2026-04-09', '42.15'), ('JNPR', '2025-07-02', '40'), ('ATVI', '2023-10-13', '95'), ('CTLT', '2024-12-18', '63.50')]:
                if day == merger_date and positions.get(symbol, 0):
                    qty = positions[symbol]; positions[symbol] = 0
                    amount = D(0) if zero_stress else qty * D(consideration)
                    receivables.append({'key': 'cash_merger:' + symbol + ':' + day, 'amount': amount, 'due': None})
                    journal.append({'kind': 'fixed_gross_merger_receivable', 'date': day, 'symbol': symbol,
                        'quantity': qty, 'amount': str(amount), 'spendable': False})
            for s in list(positions):
                for dividend in dividend_inputs[s]['rows']:
                    if dividend['ex_date'] != day or not positions[s]:
                        continue
                    amount = D(dividend['amount']) * D('.7') * positions[s]
                    cash_due = None
                    if dividend['pay_date'] is not None:
                        payment_session = cal.index[cal.index >= pd.Timestamp(dividend['pay_date'])][0]
                        cash_due = cal.loc[payment_session, 'close'] + pd.Timedelta(minutes=5)
                    elif zero_stress:
                        amount = D(0)
                    key = 'dividend:' + s + ':' + day
                    receivables.append({'key': key, 'due': cash_due, 'amount': amount})
                    journal.append({'kind': 'dividend_entitlement', 'date': day, 'symbol': s, 'eligible_quantity': positions[s],
                        'gross_per_share': dividend['amount'], 'net_amount': str(amount), 'receipt': key})
            if mode == 'instant_distributions_cf':
                waiting = []
                for rec in receivables:
                    if rec['key'].startswith('sale:'):
                        waiting.append(rec)
                    else:
                        cash += rec['amount']
                        journal.append({'kind':'counterfactual_distribution_payment','date':day,'amount':str(rec['amount'])})
                receivables = waiting
            actual_filled={(f['symbol'],f['side'],f['decision']):f['quantity'] for f in fills[day]}
            assert len(actual_filled)==len(fills[day])
            assert set(actual_filled)<=set(expected_orders)
            buys=[];available=cash
            for order in audit_by_day[day]:
                symbol=order['symbol'];key=(symbol,order['side'],order['decision'])
                capacity=int(volume[symbol,previous_day]*D('.001'))
                planned=min(order['quantity'],capacity)
                filled=actual_filled.get(key,0)
                assert order['filled']==filled and order['unfilled']==order['quantity']-filled
                assert order['volume_limited']==max(0,order['quantity']-capacity)
                assert order['cash_limited']==(max(0,planned-filled) if order['side']=='buy' else 0)
                px=opening[symbol,day]*(1+(slip_rate if order['side']=='buy' else -slip_rate))
                if order['side']=='sell':
                    assert filled==min(planned,positions[symbol])
                    if mode=='instant_sales_cf' and filled:
                        available+=px*filled-max(minimum,px*filled*cash_rate)
                elif planned>0:buys.append((key,D(planned),px))
            def allocation(scale):return {key:int(q*scale) for key,q,px in buys}
            def cost(scale):
                return sum((int(q*scale)*px+max(minimum,int(q*scale)*px*cash_rate) for key,q,px in buys if int(q*scale)>0),D(0))
            lo,hi=D(0),D(1)
            if cost(hi)<=available:lo=hi
            else:
                for _ in range(90):
                    mid=(lo+hi)/2
                    if cost(mid)<=available:lo=mid
                    else:hi=mid
            chosen=allocation(lo)
            def charge(q,price):return q*price+max(minimum,q*price*cash_rate) if q else D(0)
            reserve=available-sum((charge(chosen[key],px) for key,q,px in buys),D(0))
            while True:
                feasible=[]
                for key,wanted,price in buys:
                    q=chosen[key]
                    if q>=wanted:continue
                    extra=charge(q+1,price)-charge(q,price)
                    if extra<=reserve:
                        reduction=((wanted-q)*price)**2-((wanted-q-1)*price)**2
                        feasible.append((reduction,key,extra))
                if not feasible:break
                best=sorted(feasible,key=lambda item:(-item[0],item[1][0]))[0]
                chosen[best[1]]+=1;reserve-=best[2]
            assert reserve>=0
            for key,q,px in buys:
                assert chosen[key]<=q
                if chosen[key]<q:assert charge(chosen[key]+1,px)-charge(chosen[key],px)>reserve
            for key,qty in chosen.items():assert qty==actual_filled.get(key,0),(path.name,day,'buy allocation')
            for idx, fill in enumerate(fills[day]):
                symbol, qty = fill['symbol'], fill['quantity']
                assert qty > 0 and qty == int(qty) and D(qty) <= D(fill['capacity'])
                price = opening[symbol, day] * (1 + (1 if fill['side'] == 'buy' else -1) * slip_rate)
                assert price == D(fill['price'])
                fee = max(minimum, price * qty * cash_rate)
                assert fee == D(fill['fee'])
                fee_total += fee
                if fill['side'] == 'buy':
                    cash -= price * qty + fee
                    positions[symbol] += qty
                else:
                    positions[symbol] -= qty
                    if mode == 'instant_sales_cf':
                        cash += price * qty - fee
                    else:
                        receivables.append({'key': 'sale:' + day + ':' + str(idx), 'amount': price * qty - fee, 'due': due[day]})
                assert cash >= 0 and positions[symbol] >= 0
                journal.append({'kind': 'fill', **fill})
            remaining = []
            for rec in receivables:
                if rec['due'] is not None and rec['due'] <= end:
                    cash += rec['amount']
                    journal.append({'kind': 'payment', 'date': day, 'receipt': rec['key'], 'amount': str(rec['amount'])})
                else:
                    remaining.append(rec)
            receivables = remaining
            actual_positions = {s: q for s, q in positions.items() if q}
            assert actual_positions == row['positions'], (path.name, day, 'positions')
            marked = {s: close[s, day] * q for s, q in actual_positions.items()}
            assert {s: D(q) for s, q in row['distribution_claims'].items()} == {s: c['quantity'] for s, c in distribution_claims.items()}
            for child, claim in distribution_claims.items():
                marked[child] = marked.get(child, D(0)) + (D(0) if zero_stress else claim['quantity'] * close[child, day])
            assert marked == {s: D(v) for s, v in row['marked_values'].items()}
            security = sum(marked.values(), D(0)); outstanding = sum((x['amount'] for x in receivables), D(0))
            equity = cash + security + outstanding
            for key, value in [('cash', cash), ('receivables', outstanding), ('security_value', security), ('equity', equity)]:
                difference = abs(D(row[key]) - value)
                max_difference = max(max_difference, difference)
                assert difference < D('1e-20'), (path.name, day, key, difference)
            if mode=='reissue_day_cf':
                expected_orders={key:q-actual_filled.get(key,0) for key,q in expected_orders.items() if q>actual_filled.get(key,0)}
            else:expected_orders={}
            if day in target_by_day:expected_orders=replace_orders(day)
        assert fee_total == D(summary['fees_usd'])
        assert summary['counterfactual_only'] == (mode not in ['baseline','tracking_rounding'])
        assert all(fill['decision'] < fill['date'] for fill in account['fills'])
        curve_by_day = {r['date']:r for r in rows}
        for target in account['targets']:
            if target['date']=='2022-12-30':
                expected_nav=D(10000)
            else:
                expected_nav=D(curve_by_day[target['date']]['equity'])
            assert D(target['nav'])==expected_nav
            positive={s:D(w) for s,w in target['weights'].items() if D(w)>0}
            budget=sum((expected_nav*w for w in positive.values()),D(0))
            price={s:close[s,target['date']] for s in positive}
            theoretical={s:expected_nav*w for s,w in positive.items()}
            expected={s:int(theoretical[s]//price[s]) for s in positive}
            available=budget-sum(price[s]*expected[s] for s in positive)
            if mode=='tracking_rounding':
                eligible=[]
                for s in positive:
                    distance=theoretical[s]-expected[s]*price[s]
                    gain=2*distance*price[s]-price[s]*price[s]
                    if gain>0:eligible.append((gain,s))
                for gain,s in sorted(eligible,key=lambda row:(-row[0],row[1])):
                    if price[s]<=available:
                        expected[s]+=1;available-=price[s]
            assert expected==target['target_quantities']
            assert abs(available-D(target['unused_target_budget']))<D('1e-20')
            for s,px in price.items():assert px==D(target['closes'][s])
        if summary['status'] == 'COMPLETE_MODELED_SCREEN':
            navs = [D(10000)] + [D(r['equity']) for r in rows]
            peak, dd = navs[0], D(0)
            for nav in navs:
                peak = max(peak, nav); dd = max(dd, 1 - nav / peak)
            assert abs(float(navs[-1] / navs[0] - 1) - summary['metrics']['total_return']) < 1e-12
            assert abs(float(dd) - summary['metrics']['max_drawdown']) < 1e-12
        if summary['strategy'] in ['SPY_full_monthly', 'QQQ_full_monthly']:
            folder = 'execution_qqq_repair_v2' if summary['strategy'].startswith('QQQ') else 'execution'
            prior = HERE.parent / 'financial_factor_expansion_20261105_v1' / folder / (native_key + '__' + summary['strategy'].lower()) / 'daily_curve.json'
            native = read(prior)
            assert len(native) == len(rows) == 939
            deviations = [abs(D(a['nav']) - D(b['equity'])) for a, b in zip(native, rows)]
            assert max(deviations) < D('1e-8'), (path.name, max(deviations))
            benchmarks.append({'account': path.stem, 'native_source': str(prior), 'native_source_sha256': sha(prior),
                'sessions': len(rows), 'maximum_nav_difference_usd': str(max(deviations)), 'scope': 'Benchmark_path_only_not_corporate_action_engine_parity'})
        write(journal_dir / (path.stem + '_journal.json'), journal)
        totals.append({'account': path.stem, 'source_sha256': sha(path), 'sessions_checked': len(rows),
            'fills_checked': len(account['fills']), 'target_decisions_checked': len(account['targets']), 'residual_cash_completion_verified':True, 'journal_events': len(journal), 'max_cash_or_nav_difference_usd': str(max_difference)})
    assert len(totals) == len(expected_accounts)
    result = {'status': 'PASS_INDEPENDENT_FUNDING_ACCOUNT_ARITHMETIC_COMPLETE_AND_PARTIAL_PATHS',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'verification_code_sha256': sha(__file__),
        'accounts': totals, 'benchmark_parity': benchmarks,
        'journal_role': 'Independent reconstruction of daily cash, share counts, receivables, split fractions and modeled cash/stock merger consideration; does not import screen.py.',
        'candidate_rule_recomputed_independently':True, 'source_quality_or_native_corporate_action_parity_claimed': False, 'orders_enabled': False}
    write(journal_dir / 'verification.json', result)
    print({'status': result['status'], 'accounts': len(totals),
        'daily_states': sum(x['sessions_checked'] for x in totals), 'fills': sum(x['fills_checked'] for x in totals),
        'native_benchmark_paths': len(benchmarks)})


if __name__ == '__main__':
    with localcontext() as context:
        context.prec = 40
        parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path,required=True)
        run(parser.parse_args().results)
