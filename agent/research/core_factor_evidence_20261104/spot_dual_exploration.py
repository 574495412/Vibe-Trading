"""Post-hoc BTC/ETH 28/84 spot trend diagnostic; offline only.

Post-hoc hypothesis: the official 28/84-day trend scored on the last completed
candle; decision at 00:05 UTC on Monday/Wednesday/Thursday; fixed quantities
computed from previous close NAV and filled at the next day's open (+1 day in
stress). Uses 40% per positive trend, otherwise cash. Cash/positions carry
continuously, sales before purchases, proportional scaling if cash insufficient.
No volume cap, spreads beyond fixed slip, taxes, rounding, interest or real fills.
The daily open is a proxy, not a 00:05 quote. Data contain no fee schedule proof.
The accounting was copied into this separate exploration and checked against the
unchanged 28-day reference using the original factor before comparing results.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import pandas as pd

from src.factors.zoo.core.spot_dual_trend_28_84 import compute as dual_factor
from src.factors.zoo.core.spot_trend_28d import compute as single_factor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SYMBOLS = ('BTCUSDT', 'ETHUSDT')
DAY = 86_400_000
END = '2026-11-03'  # 2026-11-04 candle incomplete as of download


def load():
    series = {}
    hashes = {}
    for symbol in SYMBOLS:
        rows = []
        for path in sorted((ROOT / 'raw').glob(symbol + '_*.json')):
            hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            rows.extend(json.loads(path.read_text())['data'])
        rows.sort(key=lambda r: r[0])
        ts = [r[0] for r in rows]
        if (not ts or any(t % DAY for t in ts) or len(set(ts)) != len(ts)
                or any(b-a != DAY for a,b in zip(ts,ts[1:]))):
            raise ValueError(f'{symbol}: missing, duplicate or non-UTC-midnight daily candle')
        values = {}
        for r in rows:
            o,h,l,c,v = map(float, r[1:6])
            if not (all(math.isfinite(x) for x in (o,h,l,c,v)) and 0 < l <= min(o,c) <= max(o,c) <= h and v > 0):
                raise ValueError(f'{symbol}: invalid OHLCV at {r[0]}')
            if r[6] != r[0] + DAY - 1:
                raise ValueError(f'{symbol}: invalid candle end time')
            date = datetime.fromtimestamp(r[0]/1000,timezone.utc).date().isoformat()
            if date <= END:
                values[date] = {'open':o,'close':c,'volume':v}
        series[symbol] = values
    if set(series[SYMBOLS[0]]) != set(series[SYMBOLS[1]]):
        raise ValueError('different daily grids')
    return series,hashes


def date_before(day, n):
    return (datetime.fromisoformat(day).date()-timedelta(days=n)).isoformat()


def replay(data, start, *, fee, slip, delay, weekday, scores, fixed=False):
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise ValueError('extra delay must be a nonnegative integer')
    if isinstance(weekday, bool) or not isinstance(weekday, int) or not 0 <= weekday <= 6:
        raise ValueError('weekday must be an integer from 0 to 6')
    for name, value in (('fee', fee), ('slippage', slip)):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or not 0 <= value < 1):
            raise ValueError(f'{name} must be finite and in [0, 1)')
    dates = sorted(d for d in data[SYMBOLS[0]] if start <= d <= END)
    if not dates or dates[0] != start:
        raise ValueError('account start is unavailable')
    if len(dates) < 2:
        raise ValueError('at least two account days required for sample volatility')
    cash, qty, pending, trades, navs = 1000.0, dict.fromkeys(SYMBOLS,0.0), {}, [], []
    for day in dates:
        px = {s:data[s][day]['open'] for s in SYMBOLS}
        if fixed and day == dates[0]:
            pending[day] = {s:400 / px[s] for s in SYMBOLS}
        desired = pending.pop(day, None)
        if desired is not None:
            # Do not borrow: sell first, then scale purchases to cash available.
            for s in SYMBOLS:
                dq = min(0.0, desired[s] - qty[s])
                if dq:
                    execution = px[s]*(1-slip)
                    cash += -dq*execution*(1-fee)
                    qty[s] += dq
                    trades.append({'date':day,'symbol':s,'quantity':dq,'reference_open':px[s],'fill_price':execution,'fee':-dq*execution*fee})
            demand = {s:max(0.0,desired[s]-qty[s]) for s in SYMBOLS}
            needed = sum(demand[s]*px[s]*(1+slip)*(1+fee) for s in SYMBOLS)
            scale = min(1.0, cash/needed) if needed else 1.0
            for s in SYMBOLS:
                dq = demand[s]*scale
                if dq:
                    execution = px[s]*(1+slip)
                    cash -= dq*execution*(1+fee)
                    qty[s] += dq
                    trades.append({'date':day,'symbol':s,'quantity':dq,'reference_open':px[s],'fill_price':execution,'fee':dq*execution*fee})
            if cash < -1e-8 or min(qty.values()) < -1e-10:
                raise AssertionError('cash or holdings went negative')
        close_nav = cash + sum(qty[s]*data[s][day]['close'] for s in SYMBOLS)
        navs.append({'date':day,'nav':close_nav,'cash':cash,**qty})
        if fixed:
            continue
        decision = (datetime.fromisoformat(day).date()+timedelta(days=1))
        if decision.weekday() != weekday:
            continue
        past = date_before(day,28)
        if any(past not in data[s] for s in SYMBOLS):
            raise ValueError(f'insufficient history at {day}')
        # Closing t is available for decision t+1 00:05; fill at t+2 (+stress).
        target = {}
        for s in SYMBOLS:
            score = float(scores.loc[pd.Timestamp(day, tz="UTC"), s])
            if not math.isfinite(score):
                raise ValueError(f"unknown factor score for {s} on {day}")
            target[s] = (0.4 * close_nav / data[s][day]['close']) if score > 0 else 0.0
        execute = (decision+timedelta(days=1+delay)).isoformat()
        pending[execute] = target
    values = [1000.0] + [r['nav'] for r in navs]
    peak = values[0]
    dd = 0.0
    for value in values:
        peak = max(peak,value)
        dd = max(dd,1-value/peak)
    returns = [b/a-1 for a,b in zip(values, values[1:])]
    avg = sum(returns)/len(returns)
    vol = math.sqrt(sum((r-avg)**2 for r in returns)/(len(returns)-1))
    elapsed = (datetime.fromisoformat(dates[-1])-datetime.fromisoformat(dates[0])).days+1
    return {'initial_usdt':1000.0,'final_nav_usdt':values[-1], 'total_return':values[-1]/1000-1,
            'cagr':(values[-1]/1000)**(365/elapsed)-1,'max_daily_close_drawdown':dd,
            'daily_sharpe_zero_rf':avg/vol*math.sqrt(365) if vol else None,
            'start':start,'end':dates[-1], 'days':elapsed,'trade_count':len(trades),
            'fee':fee,'slippage':slip,'extra_delay_days':delay,'decision_weekday':weekday,
            'fixed_80_hold':fixed}, navs,trades



def factor_scores(data, compute=dual_factor):
    index = pd.DatetimeIndex(sorted(data[SYMBOLS[0]]), tz="UTC")
    close = pd.DataFrame({s: [data[s][d.date().isoformat()]["close"] for d in index]
                          for s in SYMBOLS}, index=index)
    return compute({"close": close})


def main():
    data, hashes = load()
    scores = factor_scores(data)
    baseline = json.loads((ROOT / "spot_results.json").read_text())
    baseline_by_name = {r["scenario"]: r for r in baseline["results"]}
    results = []
    for start in ("2020-01-01", "2025-01-01"):
        for label, fee, slip, delay in (("base", .001, .0003, 0), ("stress", .002, .0006, 1)):
            for weekday in (0, 2, 3):
                metric, nav, trades = replay(data, start, fee=fee, slip=slip,
                                             delay=delay, weekday=weekday, scores=scores)
                name = f"{start}_{label}_weekday{weekday}"
                benchmark = baseline_by_name[name]
                results.append({"scenario": name, "dual": metric,
                                "single_28d": {key: benchmark[key] for key in
                                    ("total_return", "cagr", "max_daily_close_drawdown", "daily_sharpe_zero_rf")}})
                for suffix, records in (("nav", nav), ("trades", trades)):
                    path = ROOT / f"dual_{name}_{suffix}.csv"
                    if records:
                        with path.open("w", newline="") as f:
                            writer = csv.DictWriter(f, fieldnames=records[0])
                            writer.writeheader()
                            writer.writerows(records)
    output = {"kind": "post_hoc_exploration_not_a_pre_registered_test_or_live_strategy",
              "factor": "core_spot_dual_trend_28_84", "source_data_sha256": hashes,
              "method": "official factor: positive 28- and 84-day trends; equal 40% per asset, "
                        "previous-close quantities, next UTC day open proxy, stress extra day",
              "limitations": ["same repeatedly viewed BTC/ETH history and Binance data as baseline",
                              "not independent validation, no actual fills, no volume caps or bid/ask history",
                              "drawdown is daily close only, not intraday or guaranteed loss bound",
                              "0.1% commission and 0.03% slippage per side assumptions, doubled in stress",
                              "baseline accounts overlap, weekday comparisons are sensitivity checks"],
              "results": results}
    (ROOT / "spot_dual_exploration.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
