"""Immutable daily public capture feeding the native HK paper SignalEngine.

Extend the sealed economic index with unadjusted Tencent bars and observed Yahoo
cash dividends. Unknown actions or unexplained cross-vendor returns stop release.
No prices are forward filled, and no historical account is simulated here.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd
import requests

from .hk_horizon_signal import scores, SignalEngine
from .longbridge_paper_runtime import save, stamp


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def capture(root, release, day, calendar):
    root = Path(root)
    folder = root / 'horizon_inputs' / day
    output = folder / 'bundle.json'
    if output.exists():
        result = json.loads(output.read_text())
        if result['history_hashes'] != release['history_hashes']:
            raise ValueError('HK_CAPTURE_HISTORY_BINDING_CHANGED')
        if any(sha(p) != h for p, h in result['input_hashes'].items()):
            raise ValueError('HK_HORIZON_INPUT_CHANGED')
        result.update(path=str(output), source_sha256=sha(output))
        return result
    folder.mkdir(parents=True, exist_ok=True)
    base = Path(release['history_directory'])
    cutoff = pd.Timestamp(release['history_cutoff'])
    index = calendar.index[(calendar.index > cutoff) & (calendar.index <= day)]
    economic = pd.read_csv(base / 'total_return.csv', index_col=0, parse_dates=True)
    economic = economic.loc[:cutoff, release['cohort'] + ['2800.HK']]
    records = {}

    def fetch(url, name, params):
        path = folder / name
        receipt = path.with_suffix('.receipt.json')
        if path.exists() and receipt.exists():
            saved = json.loads(receipt.read_text())
            if sha(path) != saved['sha256']:
                raise ValueError('HK_CAPTURE_BYTES_CHANGED')
            if saved['status'] == 200:
                return json.loads(path.read_text())
        response = requests.get(url, params=params, headers={'User-Agent': 'Mozilla/5.0'}, timeout=20)
        path.write_bytes(response.content)
        save(receipt, {'url': response.url, 'status': response.status_code, 'received_at': stamp(), 'sha256': sha(path)})
        response.raise_for_status()
        return response.json()

    def one(symbol):
        # The sealed issuer merger contract removed this security in January.
        if symbol == '0011.HK':
            return symbol, pd.Series(np.nan, index=index), {}, 'SEALED_CASH_MERGER_DELISTED'
        sec = 'hk' + symbol[:-3].zfill(5)
        obj = fetch('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get', symbol+'.nominal.json',
                    {'param': f'{sec},day,{cutoff.date()},{day},640,'})
        if obj.get('code') != 0:
            raise ValueError('HK_NOMINAL_RESPONSE_INVALID')
        frame = pd.DataFrame([r[:6] for r in obj['data'][sec]['day']],
                             columns=['date', 'open', 'close', 'high', 'low', 'volume']).set_index('date').astype(float)
        frame.index = pd.to_datetime(frame.index)
        if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
            raise ValueError('HK_CAPTURE_ORDER_INVALID')
        original = pd.read_csv(base / (symbol+'.csv'), index_col=0, parse_dates=True)
        if cutoff not in frame.index or abs(frame.loc[cutoff, 'close']/original.loc[cutoff, 'close']-1) > .005:
            raise ValueError('HK_CAPTURE_ANCHOR_PRICE_CHANGED:'+symbol)
        vendor = fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+symbol, symbol+'.actions.json',
                       {'period1': int(pd.Timestamp(cutoff, tz='UTC').timestamp()),
                        'period2': int(pd.Timestamp(day, tz='UTC').timestamp())+86400,
                        'interval': '1d', 'events': 'div,splits', 'includeAdjustedClose': 'true'})
        item = vendor['chart']['result'][0]
        if item['meta']['currency'] != 'HKD' or item['meta']['symbol'] != symbol:
            raise ValueError('HK_VENDOR_IDENTITY_INVALID')
        def date(epoch):
            return pd.Timestamp(epoch, unit='s', tz='UTC').tz_convert('Asia/Hong_Kong').normalize().tz_localize(None)
        events = item.get('events', {})
        if any(date(e['date']) > cutoff for e in events.get('splits', {}).values()):
            raise ValueError('HK_NEW_CORPORATE_ACTION_REVIEW_REQUIRED:'+symbol)
        cash = pd.Series(0., index=frame.index)
        for e in events.get('dividends', {}).values():
            d = date(e['date'])
            if d > cutoff:
                if d not in cash.index:
                    raise ValueError('HK_DIVIDEND_WITHOUT_NOMINAL_BAR')
                cash.at[d] += float(e['amount'])
        prices = frame.close.where(frame.volume.gt(0))
        growth = (prices+cash).div(prices.shift(1)).reindex(index)
        # A missing session must remain missing for the rolling factors.
        series = growth.cumprod()*economic[symbol].iloc[-1]
        series = series.where(growth.notna())
        observed = pd.DatetimeIndex([date(t) for t in item['timestamp']])
        adj = pd.Series(item['indicators']['adjclose'][0]['adjclose'], index=observed)
        v = pd.Series(item['indicators']['quote'][0]['volume'], index=observed)
        reference = adj.pct_change(fill_method=None).where(v.gt(0) & v.shift(1).gt(0))
        gaps = (growth-1-reference.reindex(index)).abs()
        if gaps.gt(.0075).any():
            raise ValueError('HK_UNEXPLAINED_NEW_RETURN_ADJUSTMENT:'+symbol)
        if pd.Timestamp(day) not in frame.index or not frame.loc[day, 'volume'] > 0:
            raise ValueError('HK_MEMBER_QUOTE_MISSING_OR_SUSPENDED:'+symbol)
        bar = {k: float(frame.loc[day, k]) for k in ['open', 'high', 'low', 'close', 'volume']}
        if not 0 < bar['low'] <= min(bar['open'], bar['close']) <= max(bar['open'], bar['close']) <= bar['high']:
            raise ValueError('HK_BAD_NOMINAL_BAR')
        return symbol, series, bar, 'CAPTURED'

    with ThreadPoolExecutor(max_workers=4) as pool:
        for symbol, series, bar, state in pool.map(one, economic.columns):
            records[symbol] = (series, bar, state)
    economic = pd.concat([economic, pd.DataFrame({s: r[0] for s, r in records.items()}, index=index)])
    factor, states = scores(economic[release['cohort']], economic['2800.HK'])
    if pd.isna(states.loc[day]):
        raise ValueError('HK_MARKET_STATE_UNKNOWN')
    panel = SignalEngine().generate_target_panel({s: pd.DataFrame({'score_tilt': factor[s],
        'decision_full_63_0': (factor.index == pd.Timestamp(day)).astype(int)}, index=factor.index) for s in release['cohort']})
    weights = panel.loc[day]; weights = weights[weights.gt(0)].to_dict()
    if len(weights) != 5:
        raise ValueError('HK_TOO_FEW_COMMON_FACTOR_MEMBERS')
    economic.to_csv(folder / 'economic_index.csv', index_label='date')
    save(output, {'day': day, 'known_at': stamp(), 'forecast_sealed': True, 'top_k': 5,
        'strategy': release['strategy'], 'state': str(states.loc[day]), 'weights': weights,
        'bars': {s: {day: r[1]} for s, r in records.items() if r[1]},
        'members': {s: r[2] for s, r in records.items()},
        'input_hashes': {str(p): sha(p) for p in folder.iterdir() if p.is_file() and p != output},
        'history_hashes': release['history_hashes'], 'historical_source_vintage_certified': False})
    result = json.loads(output.read_text()); result.update(path=str(output), source_sha256=sha(output))
    return result
