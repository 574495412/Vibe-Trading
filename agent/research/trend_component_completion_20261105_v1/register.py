"""Finish the already-frozen trend controls with source-bound WRK treatment."""
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from ..broad_cash_combinations_20261105_v1.register import read, save, sha

HERE = Path(__file__).resolve().parent
TREND = HERE.parent / 'broad_trend_combinations_20261105_v1'


def run():
    save(HERE / 'protected_before.json', read(TREND / 'protected_before.json'))
    price_source = HERE.parent / 'high_quality_factors/data/public_backfill_20261104/johnbrick/prices.parquet'
    assert sha(price_source) == 'e60bb63c211ebcfa5f147d0e1436a7f7152175094d54b9cae4405b856392eaeb'
    rows = pd.read_parquet(price_source, filters=[('ticker', '=', 'SW'), ('date', '>=', pd.Timestamp('2024-07-08')), ('date', '<=', pd.Timestamp('2024-07-09'))])
    assert len(rows) == 2 and rows.volume.gt(0).all() and rows.stock_splits.eq(0).all()
    save(HERE / 'SW_quotes.json', {'source': str(price_source), 'source_sha256': sha(price_source),
        'scope': 'Post-combination Smurfit Westrock only. Never substitute earlier SW series for WRK.',
        'quotes': {str(r.date.date()): {k: str(getattr(r, k)) for k in ['open', 'high', 'low', 'close', 'volume']} for r in rows.itertuples()}})
    lifecycle = HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json'
    event = next(e for e in read(lifecycle)['events'] if e['symbol'] == 'WRK')
    assert event['consideration']['fixed_cash_usd_per_share'] == '5.00'
    assert event['consideration']['stock']['shares_per_old_share'] == '1'
    sources = [TREND / p for p in ['screen_completion.json', 'screen_spinoff_v2.py', 'formation/decisions.json', 'protocol.json',
        'screen_policy.json', 'distribution_screen_amendment.json', 'screen_spinoff_v2/summary.json']]
    sources += [HERE / 'SW_quotes.json', HERE / 'WRK_clock_source.json', lifecycle,
        HERE.parent / 'execution_diagnostics_20261105_v1/evaluation.json']
    save(HERE / 'protocol.json', {
        'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'role': 'COMPLETE_ORIGINAL_FROZEN_SINGLE_FACTOR_CONTROLS_NOT_NEW_CANDIDATES',
        'history_seen': 'Original composites failed; execution diagnostic did not close gap. M/R controls previously stopped at WRK2024-07-05; complete control returns have not been viewed.',
        'names': ['M_only_common', 'M_all_known', 'R_only_common'],
        'costs': read(TREND / 'protocol.json')['costs'], 'cases': ['standard', 'unresolved_cash_zero'],
        'WRK': {'terms': '$5 gross nonspendable cash receivable plus1SW per oldWRK',
            'clock': 'Issuer precompletion timetable and July5 announcement place scheme effectiveness at17:00NewYork July5, after ordinary market close. Retain last WRK closing quote July5; convert before first post-completion session July8. No use of unrelated pre-merger SW price series.',
            'liquidation': 'Mark SW July8 close, modeled liquidation July9 opening with original costs and T+1 sale settlement. Actual broker delivery unknown; first-screen approximation, not native execution.',
            'cash': 'Fixed5 gross remains nonspendable because actual cash-availability evidence is absent.',
            'stress': 'Existing zero-unresolved-assets stress also values WRK cash and SW consideration atzero.'},
        'unchanged': ['signals', 'universe', 'target_weights', 'topK', 'decision_dates', 'normal_and_double_costs', 'original_DAY_execution'],
        'comparison': 'Compare completed M/R controls with frozen composites and same-cost SPY/QQQ. Rejection of original composites remains fixed. No new combination can be selected using these returns and then described as unseen validation.',
        'source_bound_lifecycle': event, 'sources': {str(p): sha(p) for p in sources},
        'candidate_discovery_count_increment': 0, 'orders_enabled': False})
    print({'control_scenarios': 12, 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__':
    run()
