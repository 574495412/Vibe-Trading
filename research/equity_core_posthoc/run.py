"""Offline historical ARK-cohort account diagnostics; never connects to a broker.

The research has seen the full price history. It is not an independent test or
reproduction of any prior frozen account. Prices/actions and financial vintages
are not independently certified; absent data must not be manufactured.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from src.factors.zoo.core import (momentum_252_21, momentum_reversal_252_21, negaccr, cashflow_quality,
                                 cfo_improvement_assets, quality_profitability, quality_compound)

ROOT = Path(__file__).resolve().parent
PIT = Path('/Users/chrise/GitHub/TradingAgents/data/research/equity_pit_20261026_v001')
START = '2023-01-03'
END = '2024-06-26'
ANCHOR = '2022-12-30'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs():
    identities = json.loads((PIT / 'identities.json').read_text())
    annual = json.loads((PIT / 'annual.json').read_text())
    manifest = json.loads((PIT / 'prices/manifest.json').read_text())
    symbols = sorted(x['symbol'] for x in identities)
    if len(symbols) != 10 or set(symbols) != set(manifest['symbols']):
        raise ValueError('frozen ten-member cohort required')
    cal = pd.read_csv(PIT / 'prices/signal_sessions.csv', index_col='date', parse_dates=True).index
    cal = cal[(cal <= pd.Timestamp(END))]
    if not cal.is_unique or not cal.is_monotonic_increasing:
        raise ValueError('invalid session calendar')
    prices = {}
    for symbol in symbols:
        entry = manifest['symbols'][symbol]
        path = PIT / 'prices' / entry['signal_file']
        if sha(path) != entry['signal_sha256']:
            raise ValueError(f'price hash changed: {symbol}')
        original = pd.read_csv(path, index_col='date', parse_dates=True)
        observed = original.loc[:END].loc[lambda f: f['close'].notna()]
        if observed[['dividend', 'split']].isna().any().any():
            raise ValueError(f'unknown historical action: {symbol}')
        after_anchor = original.loc[ANCHOR:]
        if after_anchor['split'].isna().any() or (after_anchor['split'] != 0).any():
            raise ValueError(f'unknown or reported later split: {symbol}')
        account_file = PIT / 'prices' / entry['file']
        if sha(account_file) != entry['sha256']:
            raise ValueError(f'account price hash changed: {symbol}')
        account = pd.read_csv(account_file, index_col='date', parse_dates=True).loc[ANCHOR:END]
        reference = original.loc[ANCHOR:END, ['open', 'close']]
        if not account.index.equals(reference.index) or not np.allclose(
                account[['open', 'close']], reference, rtol=0, atol=1e-10):
            raise ValueError(f'account and signal prices differ: {symbol}')
        if 'vendor_file' in entry:
            vendor_path = PIT / 'prices' / entry['vendor_file']
            if sha(vendor_path) != entry['vendor_sha256']:
                raise ValueError(f'vendor hash changed: {symbol}')
            vendor = pd.read_csv(vendor_path)
            vendor.index = pd.to_datetime(vendor['vendor_timestamp'].str[:10])
            future = vendor.loc[ANCHOR:, 'Stock Splits']
            if future.isna().any() or (future != 0).any():
                raise ValueError(f'unknown or reported later vendor split: {symbol}')
            quotes = vendor.loc[ANCHOR:END, ['Open', 'Close']]
            if not quotes.index.equals(reference.index) or not np.allclose(
                    quotes.to_numpy(), reference.to_numpy(), rtol=0, atol=1e-10):
                raise ValueError(f'vendor and signal prices differ: {symbol}')
        frame = original.reindex(cal)
        # Source series are split-adjusted; split event flags must not be applied a second time.
        # This cohort reports zero dividends; unknown or nonzero actions block this narrow replay.
        required = frame.loc[ANCHOR:END]
        if required[['open', 'close', 'volume', 'dividend', 'split']].isna().any().any():
            raise ValueError(f'missing account prices/actions: {symbol}')
        if (required[['open', 'close', 'volume']] <= 0).any().any():
            raise ValueError(f'invalid prices: {symbol}')
        if (required['split'] != 0).any() or (required['dividend'] != 0).any():
            raise ValueError(f'unsupported account-window action: {symbol}')
        historical = frame.loc[:END]
        if (historical['dividend'].dropna() != 0).any():
            raise ValueError(f'unhandled signal-window dividend: {symbol}')
        prices[symbol] = frame
    return symbols, identities, annual, cal, prices


def values_for_filing(company, accession, period):
    tags = company.get('facts', {}).get('us-gaap', {})
    names = {'cfo': 'NetCashProvidedByUsedInOperatingActivities',
             'income': 'NetIncomeLoss', 'assets': 'Assets'}
    out = {}
    for field, tag in names.items():
        matches = []
        for v in tags.get(tag, {}).get('units', {}).get('USD', []):
            if v.get('accn') != accession or v.get('end') != period:
                continue
            if field == 'assets':
                if v.get('start') is not None:
                    continue
            else:
                if not v.get('start'):
                    continue
                duration = (pd.Timestamp(v['end']) - pd.Timestamp(v['start'])).days
                if not 330 <= duration <= 400:
                    continue
            matches.append(v)
        # Two different duration starts could both be yearly; reject instead of choosing.
        unique = {(v.get('start'), v['val']) for v in matches}
        if len(unique) != 1:
            return None
        out[field] = next(iter(unique))
    if out['cfo'][0] != out['income'][0] or out['assets'][1] <= 0:
        return None
    result = {field: value for field, (_, value) in out.items()}

    def optional(tag_names, *, point=False, previous=False):
        matches = set()
        for tag in tag_names:
            for item in tags.get(tag, {}).get('units', {}).get('USD', []):
                if item.get('accn') != accession:
                    continue
                end = pd.Timestamp(item['end'])
                gap = (pd.Timestamp(period) - end).days
                if (not previous and gap != 0) or (previous and not 330 <= gap <= 400):
                    continue
                start = item.get('start')
                if point:
                    if start is not None:
                        continue
                elif not start or not 330 <= (end - pd.Timestamp(start)).days <= 400:
                    continue
                # Current duration fields must correspond to the CFO fiscal period.
                if not point and not previous and start != out['cfo'][0]:
                    continue
                matches.add((start, item['end'], item['val']))
        return next(iter(matches))[2] if len(matches) == 1 else None

    result['cash'] = optional(['CashAndCashEquivalentsAtCarryingValue'], point=True)
    result['liabilities'] = optional(['Liabilities'], point=True)
    for nonnegative in ('cash', 'liabilities'):
        if result[nonnegative] is not None and result[nonnegative] < 0:
            result[nonnegative] = None
    result['previous_cfo'] = optional(['NetCashProvidedByUsedInOperatingActivities'], previous=True)
    result['operating_income'] = optional(['OperatingIncomeLoss'])
    result['revenue'] = optional(['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues',
                                  'SalesRevenueNet'])
    return result


def score_panels(symbols, identities, annual, cal, prices):
    idx = cal.tz_localize('UTC')
    close = pd.DataFrame({s: prices[s]['close'].to_numpy() for s in symbols}, index=idx)
    # Vendor pre-adjusted splits; absence of dividends is required above.
    momentum = momentum_252_21.compute({'close': close, 'cash_dividend': close * 0,
                                       'split_ratio': close * 0 + 1})
    reversal = momentum_reversal_252_21.compute({'close': close})
    fields = {x: pd.DataFrame(np.nan, index=idx, columns=symbols) for x in
              ['cfo', 'income', 'assets', 'cash', 'liabilities', 'previous_cfo', 'operating_income', 'revenue', 'gross_profitability']}
    available = pd.DataFrame({s: pd.Series(pd.NaT, index=idx, dtype='datetime64[ns, UTC]') for s in symbols})
    detail = []
    for identity in identities:
        symbol, cik = identity['symbol'], identity['cik']
        source = PIT / 'raw' / f'CIK{cik}-facts.json'
        receipt = json.loads(source.with_name(source.name + '.receipt.json').read_text())
        if sha(source) != receipt['sha256']:
            raise ValueError(f'SEC companyfacts hash changed: {symbol}')
        company = json.loads(source.read_text())
        candidates = []
        for row in annual:
            if row['cik'] != cik:
                continue
            filing = values_for_filing(company, row['accession'], row['period_end'])
            if filing is not None:
                # Existing independently checked gross-profitability is same-accession.
                filing['gross_profitability'] = row['gross_profitability'] if row['status'] == 'available' else None
            candidates.append((pd.Timestamp(row['available_at']), row['period_end'], row['accession'], filing))
            detail.append({'symbol': symbol, 'accession': row['accession'], 'period_end': row['period_end'],
                           'available_at': row['available_at'], 'usable_same_filing_annual': filing is not None,
                           'missing_fields': sorted(k for k, v in (filing or {}).items() if v is None)})
        for timestamp in idx:
            # 16:05 Eastern, conservatively after half-day closes too.
            decision = timestamp.tz_localize(None).tz_localize('America/New_York') + pd.Timedelta(hours=16, minutes=5)
            decision = decision.tz_convert('UTC')
            known = [v for v in candidates if v[0] <= decision]
            if not known:
                continue
            chosen = max(known, key=lambda x: (x[1], x[0], x[2]))
            available_at, _, _, filing = chosen
            if filing is None or decision - available_at > pd.Timedelta(days=550):
                continue
            available.loc[timestamp, symbol] = available_at
            for field in fields:
                if filing[field] is not None:
                    fields[field].loc[timestamp, symbol] = filing[field]
    # Decision timestamps are 16:05 ET, not the midnight labels on the daily panel.
    decision_index = pd.DatetimeIndex([t.tz_localize(None).tz_localize('America/New_York')
                                      + pd.Timedelta(hours=16, minutes=5) for t in idx]).tz_convert('UTC')
    for value in fields.values():
        value.index = decision_index
    available.index = decision_index
    quality = negaccr.compute({'fund:cfo': fields['cfo'], 'fund:net_income': fields['income'],
                               'fund:total_assets': fields['assets'], 'available_at': available})
    cashflow = cashflow_quality.compute({'fund:cfo': fields['cfo'], 'fund:cash': fields['cash'],
                                         'fund:total_assets': fields['assets']})
    improvement = cfo_improvement_assets.compute({'fund:cfo': fields['cfo'],
        'fund:previous_cfo': fields['previous_cfo'], 'fund:total_assets': fields['assets'], 'available_at': available})
    profitability = quality_profitability.compute({'fund:roa': fields['income'] / fields['assets'],
        'fund:gross_profitability': fields['gross_profitability'],
        'fund:operating_income': fields['operating_income'], 'fund:revenue': fields['revenue']})
    compound = quality_compound.compute({'fund:roa': fields['income'] / fields['assets'],
        'fund:gross_profitability': fields['gross_profitability'], 'fund:cfo': fields['cfo'],
        'fund:total_assets': fields['assets'], 'fund:accruals': (fields['income'] - fields['cfo']) / fields['assets'],
        'fund:leverage': fields['liabilities'] / fields['assets']})
    for score in (quality, cashflow, improvement, profitability, compound):
        score.index = idx
    return {'momentum': momentum, 'momentum_reversal': reversal, 'negaccr': quality, 'cashflow_quality': cashflow,
            'cfo_improvement': improvement, 'profitability': profitability, 'compound_proxy': compound}, detail


def account(symbols, cal, prices, scores, mode, cost):
    sessions = [d for d in cal if pd.Timestamp(START) <= d <= pd.Timestamp(END)]
    previous = pd.Timestamp(ANCHOR)
    cash, positions, unsettled = 10000.0, {s: 0 for s in symbols}, []
    navs, trades, selections = [], [], []
    pending = None
    for i, day in enumerate(sessions):
        # Release sale proceeds only on the third subsequent session.
        due = [v for release, v in unsettled if release <= i]
        cash += sum(due)
        unsettled = [(release, v) for release, v in unsettled if release > i]
        if pending is None and i == 0:
            pending = previous
        if pending is not None:
            decision = pending
            oldnav = 10000.0 if i == 0 else navs[-1]['exit_reserve_nav']
            if mode == 'equal':
                selected = symbols
                budgets = {s: 0.8 / len(symbols) for s in selected}
            else:
                row = scores[mode].loc[decision.tz_localize('UTC')].dropna()
                selected = sorted(row.index, key=lambda s: (-row[s], s))[:5] if len(row) >= 5 else []
                budgets = {s: 0.8 / 5 for s in selected}
            desired = {s: math.floor(oldnav * budgets.get(s, 0) / float(prices[s].loc[decision, 'close'])) for s in symbols}
            selections.append({'decision': str(decision.date()), 'fill_day': str(day.date()),
                               'symbols': selected, 'target_budget': sum(budgets.values())})
            for s in symbols:
                sell = max(0, positions[s] - desired[s])
                if sell:
                    price = float(prices[s].loc[day, 'open'])
                    proceeds = sell * price * (1 - cost)
                    unsettled.append((i + 3, proceeds)); positions[s] -= sell
                    trades.append({'day': str(day.date()), 'symbol': s, 'quantity': -sell, 'open': price,
                                   'gross': sell * price, 'cost': sell * price * cost})
            for s in symbols:
                buy = max(0, desired[s] - positions[s])
                price = float(prices[s].loc[day, 'open'])
                buy = min(buy, math.floor((cash + 1e-10) / (price * (1 + cost))))
                if buy:
                    cash -= buy * price * (1 + cost); positions[s] += buy
                    trades.append({'day': str(day.date()), 'symbol': s, 'quantity': buy, 'open': price,
                                   'gross': buy * price, 'cost': buy * price * cost})
            if cash < -1e-7 or any(v < 0 for v in positions.values()):
                raise AssertionError('cash or holdings negative')
            pending = None
        mv = sum(positions[s] * float(prices[s].loc[day, 'close']) for s in symbols)
        balance = cash + sum(v for _, v in unsettled)
        navs.append({'day': str(day.date()), 'cash': cash, 'receivables': sum(v for _, v in unsettled),
                     'market_value': mv, 'exit_reserve_nav': balance + mv * (1-cost),
                     **positions})
        if i + 1 < len(sessions) and sessions[i+1].month != day.month:
            pending = day
    values = [10000.0] + [r['exit_reserve_nav'] for r in navs]
    peak, dd = values[0], 0.0
    for v in values:
        peak = max(peak, v); dd = max(dd, 1 - v / peak)
    rets = np.diff(np.asarray(values)) / np.asarray(values[:-1])
    elapsed = (sessions[-1] - sessions[0]).days + 1
    return {'strategy': mode, 'start': START, 'end': END, 'cost_per_side': cost,
            'initial': 10000.0, 'end_exit_reserve_nav': values[-1],
            'total_return': values[-1]/10000 - 1, 'cagr': (values[-1]/10000)**(365/elapsed)-1,
            'daily_close_mdd': dd, 'sharpe_252': float(rets.mean()/rets.std(ddof=1)*math.sqrt(252)),
            'trade_count': len(trades), 'pending_receivables': navs[-1]['receivables'],
            'final_marked_holdings': navs[-1]['market_value'],
            'final_open_positions': sum(v > 0 for v in positions.values())}, navs, trades, selections


def write_csv(path, rows):
    if rows:
        with path.open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)


def main():
    symbols, identities, annual, cal, prices = inputs()
    scores, detail = score_panels(symbols, identities, annual, cal, prices)
    out = ROOT / 'result'; out.mkdir(exist_ok=True)
    result = []
    for mode in ('equal', 'momentum', 'momentum_reversal', 'negaccr', 'cashflow_quality', 'cfo_improvement', 'profitability', 'compound_proxy'):
        for cost in (0.0005, 0.0015):
            metric, navs, trades, selections = account(symbols, cal, prices, scores, mode, cost)
            result.append(metric)
            label = f'{mode}_{int(cost*10000)}bp'
            write_csv(out / f'{label}_nav.csv', navs)
            write_csv(out / f'{label}_trades.csv', trades)
            write_csv(out / f'{label}_selections.csv', selections)
    audit = {'rows': detail, 'counts': dict(Counter('usable' if d['usable_same_filing_annual'] else 'unknown' for d in detail))}
    (out/'filing_coverage.json').write_text(json.dumps(audit, indent=2, allow_nan=False)+'\n')
    provenance = {str(path):sha(path) for path in [PIT/'annual.json', PIT/'identities.json', PIT/'prices/manifest.json', PIT/'prices/signal_sessions.csv']}
    for ident in identities:
        path=PIT/'raw'/f"CIK{ident['cik']}-facts.json"; provenance[str(path)] = sha(path)
    result_doc = {'scope': 'post-hoc, conditional offline account, not the original research account and not live',
                  'symbols': symbols, 'input_sha256': provenance,
                  'factor_sha256': {name:sha(Path(module.__file__)) for name,module in [('momentum',momentum_252_21),('momentum_reversal',momentum_reversal_252_21),('negaccr',negaccr),('cashflow_quality',cashflow_quality),('cfo_improvement',cfo_improvement_assets),('profitability',quality_profitability),('compound_proxy',quality_compound)]},
                  'selection': 'monthly close, five highest finite scores at 16% each; fewer than five holds all cash; equal benchmark 8% per stock',
                  'negaccr': 'consolidated NetIncomeLoss, not parent-only income; CFO, income and assets share accession, USD and fiscal year; available after filing plus one hour; latest filing unknown blocks older fallback; 550-day freshness',
                  'profitability_roa_assumption': 'consolidated annual NetIncomeLoss divided by same-filing period-end Assets, not average-assets ROA; a conditional proxy',
                  'compound_proxy_assumptions': 'post-hoc sensitivity with same-filing accruals=(consolidated NetIncomeLoss-CFO)/Assets and leverage=Liabilities/Assets; these choices are input proxies, not a reproduction of the original study',
                  'execution': 'next session open, signed integer shares, all-in cost per side 5 or 15bp, sales settle after three subsequent sessions, no retries until next rebalance',
                  'valuation': 'daily close NAV includes unsettled sale proceeds and estimated cost to exit every open position; no forced terminal sale',
                  'limits': ['narrow 2022 disclosed ARK cohort, EXAS common coverage ends 2024-06-26; not full-market or survivorship-free',
                             'source prices corporate actions and historical SEC extraction vintage not independently certified',
                             'split-adjusted signal prices, no dividends and no account-window splits required; not a corporate action engine',
                             'no capacity, detailed commission, taxes, spread history, auction fills, genuine brokerage settlement or live execution',
                             'same historical data repeatedly examined; post-hoc experiment, not independent out-of-sample'],
                  'results': result}
    (out/'result.json').write_text(json.dumps(result_doc, indent=2, allow_nan=False)+'\n')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__': main()
