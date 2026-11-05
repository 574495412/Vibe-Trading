"""Source-only completion of GE/FDX distribution accounting; no signal changes."""
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from .register import HERE, read, save, sha


def run():
    source = HERE.parent / 'high_quality_factors/data/public_backfill_20261104/johnbrick/prices.parquet'
    expected = 'e60bb63c211ebcfa5f147d0e1436a7f7152175094d54b9cae4405b856392eaeb'
    assert sha(source) == expected
    table = pd.read_parquet(source, filters=[('ticker', 'in', ['GEV', 'FDXF'])])
    assert table.stock_splits.eq(0).all(), 'Child nominal price basis needs separate split work'
    quotes = {s: {} for s in ['GEV', 'FDXF']}
    for r in table.itertuples():
        day = str(r.date.date())
        quotes[r.ticker][day] = {k: str(getattr(r, k)) for k in ['open', 'high', 'low', 'close', 'volume']}
    save(HERE / 'distribution_child_quotes.json', {'source': str(source), 'source_sha256': expected,
        'source_commit': 'ff536718ed12efa736b751e66cc8067d4a0d6de8', 'quotes': quotes,
        'adjusted_close_not_used': True, 'price_unit_limit': 'Publisher nominal OHLC; package has no later split events for either child.'})
    base = HERE.parent / 'broad_price_units_20261105_v1/exhibit_text'
    ge = base / '0000040545__0000040545-24-000040__ex991spinapprovalpressrele.htm.txt'
    fdx = base / '0001048911__0001104659-26-060233__tm2520565d14_ex99-4.htm.txt'
    # Confirm source wording, then bind the reviewed ratios explicitly.
    assert 'for every four shares' in ge.read_text()
    assert 'for every two shares' in fdx.read_text()
    save(HERE / 'distribution_screen_amendment.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'reason': 'Complete first-screen accounts stopped on material GE/FDX child assets; source-bound accounting repair, not a strategy change.',
        'history_already_seen': 'Completed MQ/RQ and benchmarks from screen_v1; affected MLR/M/R accounts stopped at GE2024-04-02. No full-window returns for affected accounts viewed.',
        'unchanged': ['signals', 'target_weights', 'universe', 'costs', 'topK', 'evaluation_thresholds', 'window'],
        'events': [{'symbol': 'GE', 'date': '2024-04-02', 'child': 'GEV', 'ratio': '0.25', 'source': str(ge), 'source_sha256': sha(ge)},
                   {'symbol': 'FDX', 'date': '2026-06-01', 'child': 'FDXF', 'ratio': '0.5', 'source': str(fdx), 'source_sha256': sha(fdx)}],
        'entitlement': 'Regular-way parent shares held entering distribution session carry the distribution; record date alone does not exclude due-bill buyers.',
        'distribution_model': 'Unselected child assets marked at distribution-day close, modeled liquidated at following session opening less declared slippage and max(1,proportional fee); proceeds settle on native T+2/T+1 schedule. Includes fractional component as cash-equivalent. Assumes delivery by that next open; not actual broker execution. Child exposure included in gross while held.',
        'cash_merger_extension': 'JNPR40/share is fixed gross nonspendable receivable from source-bound legal/halt date, treated as SEE. No invented cash availability.',
        'sensitivity': 'Previously registered unresolved_cash_zero case additionally gives child assets zero value and proceeds. Both paths retained; this severe stress is not a tax or price estimate.',
        'included_portfolios': ['momentum_low_risk', 'M_only_common', 'M_all_known', 'R_only_common'],
        'sources': {str(p): sha(p) for p in [ge, fdx, HERE / 'distribution_child_quotes.json', HERE / 'screen_policy.json',
            HERE / 'screen_v1/summary.json', HERE / 'screen_audit/verification.json', HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json']},
        'orders_enabled': False, 'native_execution_verified': False})
    print({'child_rows': len(table), 'amendment_sha256': sha(HERE / 'distribution_screen_amendment.json')})


if __name__ == '__main__':
    run()
