"""Pre-return correctness amendment: remove price-factor share fabrication."""
from datetime import datetime, timezone
import sys

import pandas as pd

from common import HERE, ROOT, RESEARCH as R, read, save, sha

sys.path.insert(0, str(ROOT / 'agent'))
from backtest.engines.corporate_action_inputs import resolve_vendor_split_events  # noqa: E402


def main():
    assert not (HERE / 'runtime/main_v1').exists(), 'Amendment must precede account results'
    p = read(HERE / 'protocol.json')
    events = list(p['events'])
    hon_url = 'https://www.honeywell.com/us/en/news/press-releases/2025/10/honeywell-completes-spin-off-of-solstice-advanced-materials'
    hon_file = HERE / 'sources/HON.html'
    assert 'one share of Solstice common stock for every four shares' in (HERE / 'sources/HON.txt').read_text()
    events.append({'symbol': 'HON.US', 'date': '2025-10-30', 'kind': 'distribution',
                   'child': 'SOLS.US', 'ratio': .25, 'source': hon_url,
                   'source_sha256': sha(hon_file),
                   'model': '12:01am distribution; delivery bysession model; incrementalchild liquidation nextopen includingfraction as cash-equivalent'})
    wrb = {'kind': 'split', 'ratio': 1.5,
           'source': 'https://ir.berkley.com/news/news-details/2024/W--R--Berkley-Corporation-Declares-Special-Dividend-Increases-Regular-Quarterly-Cash-Dividend-9-1-and-Announces-3-For-2-Stock-Split/default.aspx',
           'entitlement_basis': 'issuer three-for-two additional shares issued July10; exsessionJuly11',
           'source_read': 'Original issuer release via web indexed text; local HTML fetch challenged'}
    events, audit = resolve_vendor_split_events(events, {('WRB.US', '2024-07-11'): wrb})
    source = R / 'high_quality_factors/data/public_backfill_20261104/johnbrick/prices.parquet'
    prior = read(R / 'cash_yield_combinations_20261105_v1/distribution_child_quotes_v3.json')
    assert sha(source) == prior['source_sha256']
    child = pd.read_parquet(source, filters=[('ticker', '==', 'SOLS')])
    assert not child.empty and child.stock_splits.eq(0).all()
    child = child.set_index('date').sort_index().loc['2025-10-30':p['end']]
    assert {'2025-10-30', '2025-10-31'} <= {str(d.date()) for d in child.index}
    path = HERE / 'inputs/SOLS.US.csv'
    child[['open','high','low','close','volume']].to_csv(path)
    out = {
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': sha(HERE / 'protocol.json'),
        'reason': 'Correctness amendment before any new account returns. No strategy selection/parameters changed. Vendor price factors are not share entitlements.',
        'events': events, 'audit': audit,
        'source_hashes': {str(hon_file): sha(hon_file), str(source): sha(source)},
        'child_quote': {'symbol': 'SOLS.US', 'path': str(path), 'sha256': sha(path), 'source_commit': prior['source_commit'], 'price_unit_contract': 'Yahoo published OHLC, no split history in capturedseries; providerbasis assumption, not exchange-certified'},
        'dividend_date_findings': [
            {'symbol': 'ETN', 'publisher_date': '2025-11-05', 'retained_account_date': '2025-11-06', 'amount': 1.04, 'monthly_yield_unchanged': True},
            {'symbol': 'MKTX', 'publisher_date': '2024-08-12', 'retained_account_date': '2024-08-21', 'amount': .74, 'monthly_yield_unchanged': True,
             'source': 'https://investor.marketaxess.com/news/news-details/2024/MarketAxess-Reports-Second-Quarter-2024-Financial-Results/default.aspx'},
            {'symbol': 'K', 'date': '2023-10-02', 'publisher_dividend': 3.67, 'classification': 'spinoff, not cash dividend; unresolved childquote -> native unsupported; inputNPY unitmask alreadyexcludeswindow',
             'source': 'https://newsroom.kellanova.com/2023-10-02-KELLANOVA%2C-FORMERLY-KELLOGG-COMPANY%2C-ANNOUNCES-COMPLETION-OF-THE-SEPARATION-OF-ITS-NORTH-AMERICAN-CEREAL-BUSINESS'},
        ],
        'orders_submitted': 0,
    }
    assert any(e['symbol'] == 'MKTX.US' and e['date'] == '2024-08-21' and e['kind'] == 'dividend' for e in events)
    save(HERE / 'execution_contract.json', out)
    print({'removed_price_only_factors': sum(a['resolution']=='PRICE_ONLY_DISTRIBUTION_FACTOR_REMOVED' for a in audit),
           'unsupported_entitlements': sum(a['resolution']=='UNKNOWN_ENTITLEMENT_FAIL_CLOSED' for a in audit),
           'SOLS_rows': len(child)})


if __name__ == '__main__':
    main()
