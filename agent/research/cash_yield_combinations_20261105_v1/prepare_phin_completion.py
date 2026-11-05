"""Source-bound completion of the BWA distribution; no candidate changes."""
from datetime import datetime, timezone
from decimal import Decimal
from .register import HERE, read, save, sha


def run():
    raw = read(HERE / 'phin_capture/yahoo.json')['chart']['result'][0]
    full = read(HERE / 'phin_capture/yahoo_full.json')['chart']['result'][0]
    assert raw['meta']['symbol'] == full['meta']['symbol'] == 'PHIN'
    assert raw['meta']['currency'] == full['meta']['currency'] == 'USD'
    assert not full.get('events', {}).get('splits')
    quotes = {}
    for i, t in enumerate(raw['timestamp']):
        day = datetime.fromtimestamp(t, timezone.utc).date().isoformat()
        if day not in ['2023-07-05', '2023-07-06']: continue
        j = full['timestamp'].index(t)
        row = {k: str(raw['indicators']['quote'][0][k][i]) for k in ['open', 'high', 'low', 'close', 'volume']}
        assert all(Decimal(v).is_finite() and Decimal(v) > 0 for v in row.values())
        assert all(Decimal(row[k]) == Decimal(str(full['indicators']['quote'][0][k][j])) for k in row)
        quotes[day] = row
    assert len(quotes) == 2 and quotes['2023-07-05']['close'] == '36.75'
    assert not [e for e in full.get('events', {}).get('dividends', {}).values()
                if '2023-07-05' <= datetime.fromtimestamp(e['date'], timezone.utc).date().isoformat() <= '2023-07-06']
    units = HERE.parent / 'broad_price_units_20261105_v1'
    filings = read(units / 'filing_capture_summary.json')['results']
    records = [r for r in filings if r['key'] in ['0000908255__0001628280-23-021988', '0000908255__0001104659-23-079180']]
    assert len(records) == 2 and all(sha(r['file']) == r['sha256'] for r in records)
    pre_text = units / 'filing_text/0000908255__0001628280-23-021988.txt'
    text = pre_text.read_text()
    for phrase in ['five shares', 'July 3, 2023', 'July 5, 2023', 'right to receive']:
        assert phrase in text
    source = {'pre_distribution_filing': next(r for r in records if '021988' in r['key']),
              'completion_filing': next(r for r in records if '079180' in r['key']),
              'pre_distribution_text': str(pre_text), 'pre_distribution_text_sha256': sha(pre_text)}
    amendment = read(HERE / 'distribution_screen_amendment.json')
    amendment['events'].append({'symbol': 'BWA', 'date': '2023-07-05', 'child': 'PHIN', 'ratio': '0.2',
        'legal_distribution_at': '2023-07-03T17:00:00-04:00', 'record_date': '2023-06-23',
        'regular_way_first_session': '2023-07-05', 'model_liquidation_session': '2023-07-06',
        'entitlement': 'Regular-way parent sales throughJuly3include the distribution right; model entitlement follows holdings carried intoJuly5before new trades.',
        'source': source,
        'assumptions': 'Delivery available byJuly6open and fractional-claim cash equivalent at that opening, with costs and sale settlement. Actual broker delivery/cash-in-lieu timestamp unknown.'})
    amendment['current_scope'] = 'Complete one frozen candidate and two operating-cash-yield controls after initial BWA stop'
    amendment['new_candidate_returns_viewed'] = True
    amendment['first_attempts_preserved'] = True
    sources = {str(HERE / ('phin_capture/' + name)): sha(HERE / ('phin_capture/' + name))
               for name in ['yahoo.json', 'yahoo_full.json', 'yahoo.receipt.json', 'yahoo_full.receipt.json']}
    sources.update({r['file']: r['sha256'] for r in records}); sources[str(pre_text)] = sha(pre_text)
    amendment['sources'].update(sources)
    child = read(HERE / 'distribution_child_quotes.json'); child['quotes']['PHIN'] = quotes
    child['PHIN_source_note'] = 'Pinned GitHub SP500 package has noPHIN rows. Direct Yahoo chart OHLC used; overlapping narrow/full captures match and no published splits. July5close36.75 agrees with pinned package spinoff metadata. Nasdaq historical endpoint returned no rows; not a second independent OHLC verification.'
    child['PHIN_sources'] = sources
    save(HERE / 'distribution_child_quotes_v2.json', child)
    amendment['child_quotes_sha256'] = sha(HERE / 'distribution_child_quotes_v2.json')
    save(HERE / 'distribution_screen_amendment_v2.json', amendment)
    policy = read(HERE / 'screen_policy.json')
    policy.update(registered_at_utc=datetime.now(timezone.utc).isoformat(),
        role='BWA_SOURCE_COMPLETION_OF_FROZEN_SCREEN', no_new_candidate_returns_viewed=False,
        hypotheses_or_targets_changed=False, previous_partial_and_quality_results_already_seen=True)
    for name in ['distribution_child_quotes_v2.json', 'distribution_screen_amendment_v2.json', 'screen_v1/summary.json', 'screen_audit/verification.json']:
        policy['sources'][str(HERE / name)] = sha(HERE / name)
    save(HERE / 'screen_policy_v2.json', policy)
    print({'policy_sha256': sha(HERE / 'screen_policy_v2.json'), 'PHIN_quotes': quotes,
           'candidate_rules_or_targets_changed': False})


if __name__ == '__main__': run()
