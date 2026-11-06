"""Source-linked monthly features; no portfolio return simulation."""
from collections import Counter
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE, ROOT, RESEARCH as R, read, save, sha

sys.path.insert(0, str(ROOT / 'agent'))
from research.reported_shares_inputs_20261105_v1.build import filings  # noqa: E402
from research.reported_shares_inputs_20261105_v1.shares import select  # noqa: E402
from src.factors.registry import Registry  # noqa: E402


def unit_admitted(snapshots, day, events):
    if len(snapshots) != 24 or any(r['status'] != 'AVAILABLE_REPORTED_SHARES' for r in snapshots):
        return False
    start = min(r['observation_date'] for r in snapshots)
    return not any(start <= e['session'] <= day for e in events)


def main():
    p = read(HERE / 'protocol.json')
    for path, digest in (p['input_sha256'] | p['factor_code_sha256']).items():
        assert sha(path) == digest, path
    schedule = xcals.get_calendar('XNYS', start='2020-01-01', end='2027-01-01').schedule
    sessions = schedule.loc['2020-01-01':p['end']].index
    months = pd.DatetimeIndex(pd.Series(sessions, index=sessions).groupby(sessions.to_period('M')).last())
    raw = pd.read_parquet(R / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet')
    pub = pd.read_parquet(R / 'broad_price_units_20261105_v1/release_subset.parquet')
    mapping = raw.groupby('historical_symbol').package_label.first().to_dict()
    members = p['issuer_members']
    cols = sorted(members)
    close, dy, shares = [pd.DataFrame(index=months, columns=cols, dtype=float) for _ in range(3)]
    unit = pd.DataFrame(False, index=months, columns=cols)
    stock_events = read(R / 'reported_shares_inputs_20261105_v1/price_events.json')
    sources = {}
    counts = Counter()
    pub_groups = {s: g.set_index('date').reindex(sessions) for s, g in pub.groupby('ticker')}
    for c in cols:
        ss = members[c]
        if len(ss) != 1:
            counts['multiple_listed_classes_issuer'] += 1
            continue
        s = ss[0]
        frame = pub_groups[mapping[s]]
        close[c] = frame.adj_close.reindex(months)
        dividends = frame.dividends.where(np.isfinite(frame.dividends) & frame.dividends.ge(0))
        monthdiv = dividends.groupby(sessions.to_period('M')).sum(min_count=1)
        complete = dividends.notna().groupby(sessions.to_period('M')).all()
        monthdiv = monthdiv.where(complete)
        trail = monthdiv.rolling(12, min_periods=12).sum()
        dy[c] = trail.to_numpy() / frame.close.reindex(months).to_numpy()
        folder = R / 'broad_universe_source_audit_20261105_v1/sec_raw' / c
        fs = filings(folder, sources)
        facts_path = folder / 'companyfacts.json'
        receipt = read(facts_path.with_name(facts_path.name + '.receipt.json'))
        assert receipt['status'] == 'CAPTURED' and sha(facts_path) == receipt['sha256']
        sources[str(facts_path)] = sha(facts_path)
        facts = read(facts_path)['facts'].get('dei', {}).get('EntityCommonStockSharesOutstanding', {}).get('units', {}).get('shares', [])
        snapshots = {}
        events = [e for e in stock_events if e['symbol'] == s]
        for i, day in enumerate(months):
            label = str(day.date())
            asof = pd.Timestamp(schedule.loc[day, 'close']) + pd.Timedelta(minutes=5)
            snap = select(fs, facts, asof.to_pydatetime())
            snapshots[label] = snap
            counts[snap['status'] + ':' + str(snap.get('reason'))] += 1
            if snap['status'] == 'AVAILABLE_REPORTED_SHARES':
                shares.loc[day, c] = float(snap['value'])
            window = [snapshots[str(d.date())] for d in months[max(0, i-23):i+1]]
            unit.loc[day, c] = unit_admitted(window, label, events)
        save(HERE / 'inputs/issuers' / (c + '.json'), {'symbol': s, 'snapshots': snapshots, 'unit_events': events})
    registry = Registry()
    values = {
        'LOWVOL': registry.compute(p['factor_ids']['LOWVOL'], {'close': close}),
        'MOM': registry.compute(p['factor_ids']['MOM'], {'close': close}),
        'NPY': registry.compute(p['factor_ids']['NPY'], {'fund:reported_shares': shares, 'fund:trailing_dividend_yield': dy}).where(unit),
    }
    checks = Counter()
    for c in cols:
        for i, day in enumerate(months):
            if pd.notna(values['LOWVOL'].loc[day, c]):
                prices = close[c].iloc[i-36:i+1].to_numpy()
                expected = -np.std(np.minimum(prices[1:] / prices[:-1] - 1, 5), ddof=0)
                assert abs(expected - values['LOWVOL'].loc[day, c]) < 1e-10
                checks['LOWVOL'] += 1
            if pd.notna(values['MOM'].loc[day, c]):
                assert abs(close[c].iloc[i-1] / close[c].iloc[i-12] - 1 - values['MOM'].loc[day, c]) < 1e-10
                checks['MOM'] += 1
            if pd.notna(values['NPY'].loc[day, c]):
                window = shares[c].iloc[i-23:i+1].to_list()
                expected = dy.loc[day, c] + 1 - window[-1] / (sum(window) / 24)
                assert abs(expected - values['NPY'].loc[day, c]) < 1e-10
                checks['NPY'] += 1
    for name, frame in {'close': close, 'dy': dy, 'shares': shares, 'unit': unit, **values}.items():
        path = HERE / 'inputs' / (name + '.csv')
        path.parent.mkdir(exist_ok=True)
        frame.to_csv(path)
    save(HERE / 'input_receipt.json', {
        'sources': sources, 'snapshot_counts': dict(counts), 'scalar_formula_checks': dict(checks),
        'files': {str(x): sha(x) for x in (HERE / 'inputs').glob('*.csv')},
        'issuer_file_hashes': {str(x): sha(x) for x in (HERE / 'inputs/issuers').glob('*.json')},
        'units': 'All24 same-unit reported snapshots or unknown, no estimated split normalization',
        'orders_submitted': 0,
    })
    print({'formula_checks': dict(checks), 'snapshots': dict(counts)}, flush=True)


if __name__ == '__main__':
    main()
