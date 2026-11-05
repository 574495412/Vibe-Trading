"""Complete source-grounded distribution inputs without changing frozen targets."""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import pandas as pd
import requests
from .register import HERE, read, save, sha


def capture(name, start, end):
    folder = HERE / 'remaining_distribution_capture'
    folder.mkdir(exist_ok=True)
    file = folder / (name + '.json')
    assert not file.exists()
    params = {'period1': int(pd.Timestamp(start, tz='UTC').timestamp()),
              'period2': int(pd.Timestamp(end, tz='UTC').timestamp()),
              'interval': '1d', 'events': 'div,splits'}
    requested = datetime.now(timezone.utc).isoformat()
    response = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/VGNT',
        params=params, headers={'User-Agent': 'Mozilla/5.0'}, timeout=45)
    file.write_bytes(response.content)
    save(folder / (name + '.receipt.json'), {'url': response.url, 'file': str(file),
        'sha256': sha(file), 'status': response.status_code, 'bytes': len(response.content),
        'requested_at_utc': requested, 'received_at_utc': datetime.now(timezone.utc).isoformat()})
    response.raise_for_status()
    raw = response.json()['chart']['result'][0]
    assert raw['meta']['symbol'] == 'VGNT' and raw['meta']['currency'] == 'USD'
    return raw


def run():
    assert not (HERE / 'screen_policy_v3.json').exists()
    package = HERE.parent / 'high_quality_factors/data/public_backfill_20261104/johnbrick/prices.parquet'
    assert sha(package) == 'e60bb63c211ebcfa5f147d0e1436a7f7152175094d54b9cae4405b856392eaeb'
    solv = pd.read_parquet(package, filters=[('ticker', '==', 'SOLV')])
    vgnt = pd.read_parquet(package, filters=[('ticker', '==', 'VGNT')])
    assert len(solv) and not len(vgnt) and not solv.stock_splits.ne(0).any()
    narrow = capture('vgnt_narrow', '2026-04-01', '2026-04-04')
    full = capture('vgnt_full', '2026-03-27', '2026-11-05')
    assert not full.get('events', {}).get('splits')
    quotes = {'SOLV': {}, 'VGNT': {}}
    for row in solv[solv.date.between('2024-04-01', '2024-04-02')].itertuples():
        assert row.dividends == row.stock_splits == 0
        quotes['SOLV'][row.date.date().isoformat()] = {
            key: str(getattr(row, key)) for key in ['open', 'high', 'low', 'close', 'volume']}
    for i, timestamp in enumerate(narrow['timestamp']):
        day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        if day not in ['2026-04-01', '2026-04-02']:
            continue
        j = full['timestamp'].index(timestamp)
        row = {key: str(narrow['indicators']['quote'][0][key][i])
               for key in ['open', 'high', 'low', 'close', 'volume']}
        assert all(Decimal(row[key]) == Decimal(str(full['indicators']['quote'][0][key][j])) for key in row)
        quotes['VGNT'][day] = row
    assert not [event for event in full.get('events', {}).get('dividends', {}).values()
                if '2026-04-01' <= datetime.fromtimestamp(event['date'], timezone.utc).date().isoformat() <= '2026-04-02']
    for rows in quotes.values():
        assert len(rows) == 2
        assert all(Decimal(value).is_finite() and Decimal(value) > 0
                   for row in rows.values() for value in row.values())
    units = HERE.parent / 'broad_price_units_20261105_v1'
    filings = read(units / 'filing_capture_summary.json')['results']
    exhibits = read(units / 'exhibit_capture_summary.json')['results']
    keys = {'MMM': ['0000066740__0000066740-24-000023', '0000066740__0000066740-24-000044'],
            'APTV': ['0001521332__0001521332-26-000022', '0001521332__0001193125-26-138225']}
    sources = {str(package): sha(package)}
    evidence = {}
    for symbol, identifiers in keys.items():
        records = [r for r in filings if r['key'] in identifiers]
        records += [r for r in exhibits if r['key'].startswith(identifiers[0] + '__')]
        assert len(records) == 3
        for record in records:
            assert sha(record['file']) == record['sha256']
            sources[record['file']] = record['sha256']
        evidence[symbol] = records
    for file in (HERE / 'remaining_distribution_capture').glob('*.json'):
        sources[str(file)] = sha(file)
    child = read(HERE / 'distribution_child_quotes_v2.json')
    child['quotes'].update(quotes)
    child['remaining_distribution_sources'] = sources
    child['remaining_distribution_scope'] = (
        'SOLV raw OHLC from pinned GitHub package, no subsequent published splits. VGNT absent there; '
        'direct Yahoo chart narrow/full OHLC agree, no published splits. Same-provider overlap is not independent price authentication.')
    save(HERE / 'distribution_child_quotes_v3.json', child)
    amendment = read(HERE / 'distribution_screen_amendment_v2.json')
    for parent, day, target, divisor, next_day in [
            ('MMM', '2024-04-01', 'SOLV', 4, '2024-04-02'),
            ('APTV', '2026-04-01', 'VGNT', 3, '2026-04-02')]:
        with localcontext() as context:
            context.prec = 40
            ratio = str(Decimal(1) / divisor)
        amendment['events'].append({'symbol': parent, 'date': day, 'child': target, 'ratio': ratio,
            'exact_ratio': {'numerator': 1, 'denominator': divisor},
            'regular_way_first_session': day, 'model_liquidation_session': next_day,
            'entitlement': 'Regular-way parent holdings carried into distribution session before new open orders.',
            'source': evidence[parent],
            'assumptions': 'As for earlier frozen distributions: next-session child disposal, fractional-claim cash equivalent, costs and settlement. Broker delivery and fractional-cash timestamp unverified.'})
    amendment['sources'].update(sources)
    amendment['child_quotes_sha256'] = sha(HERE / 'distribution_child_quotes_v3.json')
    amendment['current_scope'] = 'Complete APTV candidate and MMM controls after preserved v2 stops; no hypothesis change.'
    save(HERE / 'distribution_screen_amendment_v3.json', amendment)
    policy = read(HERE / 'screen_policy_v2.json')
    policy.update(registered_at_utc=datetime.now(timezone.utc).isoformat(),
        role='APTV_MMM_SOURCE_COMPLETION_OF_FROZEN_SCREEN',
        previous_partial_results_already_seen=True, hypotheses_or_targets_changed=False)
    for name in ['distribution_child_quotes_v3.json', 'distribution_screen_amendment_v3.json',
                 'screen_phin_v2/summary.json', 'screen_phin_audit/verification.json']:
        policy['sources'][str(HERE / name)] = sha(HERE / name)
    save(HERE / 'screen_policy_v3.json', policy)
    print({'policy_sha256': sha(HERE / 'screen_policy_v3.json'), 'quotes': quotes,
           'candidate_rules_or_targets_changed': False})


if __name__ == '__main__':
    run()
