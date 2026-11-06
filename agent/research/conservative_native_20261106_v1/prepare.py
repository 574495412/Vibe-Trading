"""Admit common inputs, native price bridge and independent quarterly targets."""
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE, RESEARCH as R, read, save, sha


def ranked(pool, values):
    """Independent descending average ranks including genuine ties."""
    return {c: 1 + sum(values[x] > values[c] for x in pool)
            + (sum(values[x] == values[c] for x in pool) - 1) / 2 for c in pool}


def select_targets(pool, values):
    n = math.ceil(len(pool) * .1)
    half = sorted(pool, key=lambda c: (-values['LOWVOL'][c], c))[:math.ceil(len(pool) / 2)]
    mr, nr = ranked(half, values['MOM']), ranked(half, values['NPY'])
    ordered = sorted(half, key=lambda c: ((mr[c] + nr[c]) / 2, c))
    targets = {'CF100': ordered[:100] if len(half) >= 100 else [],
               'CF10P': ordered[:n], 'COMMON_EQ': pool}
    for f in ['LOWVOL', 'MOM', 'NPY']:
        targets[f + '10P'] = sorted(pool, key=lambda c: (-values[f][c], c))[:n]
    return targets, half, {c: -(mr[c] + nr[c]) / 2 for c in half}


def main():
    p = read(HERE / 'protocol.json')
    execution = read(HERE / 'execution_contract.json')
    assert execution['protocol_sha256'] == sha(HERE / 'protocol.json')
    p['events'] = execution['events']
    receipt = read(HERE / 'input_receipt.json')
    for path, digest in receipt['files'].items():
        assert sha(path) == digest
    prior = read(R / 'earnings_factor_rd_20261106_v1/formation/decisions.json')
    life = read(R / 'quarterly_earnings_inputs_20261105_v1/features.json')
    dates = pd.to_datetime([d for d in prior if p['warmup_start'] <= d < p['end']])
    quarters = dates[dates.month.isin([3, 6, 9, 12])]
    values = {name: pd.read_csv(HERE / 'inputs' / (name + '.csv'), index_col=0, parse_dates=True) for name in ['LOWVOL', 'MOM', 'NPY']}
    members = p['issuer_members']
    raw = pd.read_parquet(R / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet')
    prices = {}
    old = read(R / 'native_factor_migration_20261106_v1/protocol.json')
    for m in old['price_manifest']:
        assert sha(m['path']) == m['sha256']
        prices[m['symbol'][:-3]] = pd.read_csv(m['path'], index_col=0, parse_dates=True)[['open', 'high', 'low', 'close', 'volume']].loc[p['warmup_start']:p['end']]
    for s, g in raw.groupby('historical_symbol'):
        if s in prices:
            continue
        assert not g.error.notna().any(), s
        g = g[(g.date >= p['warmup_start']) & (g.date <= p['end'])]
        f = g.set_index(pd.to_datetime(g.date))[[f'nominal_candidate_{x}' for x in ['open', 'high', 'low', 'close']]].astype(float)
        f.columns = ['open', 'high', 'low', 'close']
        f['volume'] = 0.
        prices[s] = f
    etf = read(R / 'factor_etf_combinations_20261105_v1/data.json')
    for s in ['SPY', 'QQQ', 'MTUM', 'QUAL']:
        f = pd.DataFrame.from_dict(etf['prices'][s], orient='index').astype(float)
        f.index = pd.to_datetime(f.index)
        prices[s] = f.sort_index().loc[p['warmup_start']:p['end']]
    child = execution['child_quote']
    assert sha(child['path']) == child['sha256']
    prices['SOLS'] = pd.read_csv(child['path'], index_col=0, parse_dates=True)
    common = pd.DataFrame(False, index=quarters, columns=sorted(members))
    combo = pd.DataFrame(index=quarters, columns=common.columns, dtype=float)
    qdecisions, reasons = {}, {}
    for day in quarters:
        label = str(day.date())
        counts = {}
        for c, ss in members.items():
            reason = 'multiple_classes' if len(ss) != 1 else None
            if reason is None and life[label].get(c, {}).get('source_state', {}).get('lifecycle_exclusion'):
                reason = 'lifecycle'
            if reason is None and any(pd.isna(frame.loc[day, c]) for frame in values.values()):
                reason = 'factor_unknown'
            if reason is None and not all(s in prices and day in prices[s].index and np.isfinite(prices[s].loc[day, 'close']) and prices[s].loc[day, 'close'] > 0 for s in ss):
                reason = 'current_quote_unknown'
            common.loc[day, c] = reason is None
            counts[reason or 'eligible'] = counts.get(reason or 'eligible', 0) + 1
        pool = sorted(common.columns[common.loc[day]])
        targets, half, ranks = select_targets(pool, {k: f.loc[day].to_dict() for k, f in values.items()})
        allocations = {k: {'weights': {members[c][0]: 1 / len(chosen) for c in chosen}} for k, chosen in targets.items()}
        for c, score in ranks.items():
            combo.loc[day, c] = score
        qdecisions[label] = {'common': pool, 'lowvol_half': half, 'allocations': allocations}
        reasons[label] = counts
    decisions = {}
    for day in dates:
        label = str(day.date())
        last = max(d for d in qdecisions if d <= label)
        d = qdecisions[last]
        allocations = dict(d['allocations'])
        for name in ['SPY', 'MTUM', 'QQQ', 'INCUMBENT']:
            allocations[name] = {'weights': {'QUAL': .5, 'MTUM': .5} if name == 'INCUMBENT' else {name: 1.}}
        decisions[label] = {'execution_session': prior[label]['execution_session'], 'quarter_decision': last, 'allocations': allocations}
    save(HERE / 'inputs/decisions.json', decisions)
    save(HERE / 'inputs/quarter_decisions.json', qdecisions)
    close = pd.read_csv(HERE / 'inputs/close.csv', index_col=0, parse_dates=True)
    future = pd.DataFrame(index=quarters, columns=common.columns, dtype=float)
    missing = []
    for i, day in enumerate(quarters):
        end = quarters[i+1] if i+1 < len(quarters) else pd.Timestamp(p['end'])
        for c in common.columns[common.loc[day]]:
            s = members[c][0]
            material = any(e['symbol'] == s + '.US' and str(day.date()) < e['date'] <= str(end.date()) and e['kind'] not in {'split', 'dividend'} for e in p['events'])
            ret = close.loc[end, c] / close.loc[day, c] - 1
            if material or not np.isfinite(ret):
                missing.append({'date': str(day.date()), 'issuer': c, 'reason': 'material_action_or_missing_endpoint'})
            else:
                future.loc[day, c] = ret
    fdir = HERE / 'inputs/factors'
    fdir.mkdir(exist_ok=True)
    for name, frame in values.items():
        frame.reindex(quarters).where(common).to_csv(fdir / (name + '.csv'))
    combo.to_csv(fdir / 'COMPOSITE.csv')
    future.to_csv(fdir / 'returns.csv')
    common.to_csv(fdir / 'common.csv')
    # Contemporaneous component dependence, not an economic-result gate.
    correlations = {}
    for a, b in [('NPY', 'MOM'), ('NPY', 'LOWVOL'), ('MOM', 'LOWVOL')]:
        x, y = [values[k].reindex(quarters).where(common).rank(axis=1, pct=True) for k in [a,b]]
        mask = x.notna() & y.notna()
        correlations[a + '_' + b] = {'rank_correlation': float(np.corrcoef(x.to_numpy()[mask.to_numpy()], y.to_numpy()[mask.to_numpy()])[0,1]), 'duplicate': False, 'scope': 'distinct component definitions; not new global alpha claim'}
    stock_symbols = sorted({members[c][0] for d in qdecisions.values() for c in d['common']})
    needed = set(stock_symbols) | {'SPY', 'MTUM', 'QUAL', 'QQQ'}
    needed |= {e['child'][:-3] for e in p['events'] if e.get('child') and e['symbol'][:-3] in needed}
    sym_cik = {s: c for c, ss in members.items() if len(ss) == 1 for s in ss}
    sessions = xcals.get_calendar('XNYS', start='2020-01-01', end='2027-01-01').sessions
    daily = sessions[(sessions >= p['warmup_start']) & (sessions <= p['end'])]
    manifest = []
    for s in sorted(needed):
        assert s in prices, ('missing successor price', s)
        f = prices[s].copy()
        c = sym_cik.get(s) if s in stock_symbols else None
        feats = pd.DataFrame(index=quarters)
        for name, frame in values.items():
            feats['score_' + name] = frame[c].reindex(quarters) if c else np.nan
        feats['eligible'] = common[c].astype(float) if c else 0.
        feats = feats.reindex(daily).ffill().reindex(f.index)
        for k in feats:
            f[k] = feats[k]
        f['issuer_key'] = int(c) if c else 0
        f['eligible'] = f.eligible.fillna(0)
        f.index.name = 'date'
        path = HERE / 'inputs/prices' / (s + '.US.csv')
        path.parent.mkdir(exist_ok=True)
        f.to_csv(path)
        manifest.append({'symbol': s + '.US', 'path': str(path), 'sha256': sha(path)})
    save(HERE / 'prepared.json', {
        'price_manifest': manifest, 'stock_symbols': stock_symbols,
        'protocol_sha256': sha(HERE / 'protocol.json'), 'input_receipt_sha256': sha(HERE / 'input_receipt.json'),
        'execution_contract_sha256': sha(HERE / 'execution_contract.json'),
        'decision_sha256': sha(HERE / 'inputs/decisions.json'),
        'factor_hashes': {str(x): sha(x) for x in fdir.glob('*.csv')},
        'common_counts': {d: len(v['common']) for d,v in qdecisions.items()},
        'eligibility_reasons': reasons, 'label_missing': missing, 'correlations': correlations,
        'quarterly_dates': [str(d.date()) for d in quarters],
        'future_label_contract': 'nextquarter gross adjustedprice returns; material actions missing; not account returns',
    })
    print({'pool_range': [int(common.sum(axis=1).min()), int(common.sum(axis=1).max())], 'quarters': len(quarters), 'prices': len(manifest), 'correlations': correlations})


if __name__ == '__main__':
    main()
