"""Authenticated SEC inputs adapted to the native post-availability window owner."""
from pathlib import Path
import sys
import pandas as pd
from common import HERE, ROOT, read, save, sha

def build_post_manifest(reference, output):
    sys.path.insert(0, str(ROOT / 'agent'))
    from backtest.loaders.filing_windows import admitted_filing_windows
    import exchange_calendars as xcals
    study = HERE.parent
    index = study / 'quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json'
    provenance = read(index)['sources']
    submissions = {Path(p).parent.name: Path(p) for p in provenance if p.endswith('/submissions.json')}
    members = read(study / 'high52_momentum_native_20261106_v1/protocol.json')['issuer_members']
    identities = {names[0] + '.US': cik for cik, names in members.items() if len(names) == 1}
    calendar = xcals.get_calendar('XNYS', start='2020-01-01', end='2026-10-01')
    schedule = calendar.schedule.loc['2022-10-01':'2026-09-30']
    closes = schedule.close
    decisions = schedule.close.reindex(reference.index)
    assert decisions.notna().all()
    successor = {}
    lineage = study / 'broad_security_lifecycle_20261105_v1'
    receipts = read(lineage / 'successor_capture.json')['results']
    hashes = {str(index): sha(index)}
    for e in read(lineage / 'lifecycle_events.json')['events']:
        if e['kind'] != 'HOLDING_COMPANY_SUCCESSION':
            continue
        s = e['symbol'] + '.US'
        assert identities[s] == e['historical_issuer_cik']
        assert e['consideration']['stock']['shares_per_old_share'] == '1'
        assert sha(e['source']['file']) == e['source']['sha256']
        receipt, = [r for r in receipts if r['expected_cik'] == e['new_issuer_cik'] and r['file'].endswith('/submissions.json')]
        assert receipt['status'] == 'CAPTURED_IDENTITY_MATCH' and receipt['response_cik'] == e['new_issuer_cik']
        provenance[receipt['file']] = receipt['sha256']
        successor[s] = (calendar.session_open(e['effective_date']), e['new_issuer_cik'], Path(receipt['file']))
        hashes[e['source']['file']] = e['source']['sha256']
    hashes.update({str(lineage / p): sha(lineage / p) for p in ['successor_capture.json', 'lifecycle_events.json']})

    def records(path, cik):
        assert sha(path) == provenance[str(path)], path
        hashes[str(path)] = sha(path)
        root = read(path)['filings']
        blocks = [root['recent']]
        for shard in root.get('files', []):
            p = path.parent / shard['name']
            if str(p) in provenance:
                assert sha(p) == provenance[str(p)]
                hashes[str(p)] = sha(p)
                blocks.append(read(p))
        seen = {}
        for block in blocks:
            fields = [block[k] for k in ['form', 'items', 'accessionNumber', 'acceptanceDateTime', 'reportDate']]
            for form, items, accession, accepted, reported in zip(*fields, strict=True):
                if form != '8-K' or '2.02' not in (items or '').split(',') or not accepted or not reported:
                    continue
                assert accession not in seen or seen[accession] == (accepted, reported)
                seen[accession] = accepted, reported
        result = []
        for accession, (accepted, reported) in seen.items():
            time = pd.Timestamp(accepted)
            if pd.isna(time) or time.tzinfo is None:
                continue
            result.append({'accession': accession, 'release_utc': time.tz_convert('UTC').isoformat(), 'report_date': reported, 'issuer_cik': cik})
        return result

    chosen, totals = {}, {'records': 0, 'chosen': 0, 'symbols': len(reference.columns)}
    for symbol in reference.columns:
        rows = records(submissions[identities[symbol]], identities[symbol])
        if symbol in successor:
            effective, cik, path = successor[symbol]
            rows = [r for r in rows if pd.Timestamp(r['release_utc']) + pd.Timedelta(hours=1) < effective]
            rows += [r for r in records(path, cik) if pd.Timestamp(r['release_utc']) + pd.Timedelta(hours=1) >= effective]
        lookup = {r['accession'].replace('-', ''): r for r in rows}
        assert len(lookup) == len(rows)
        adapted = [{'stock_code': symbol, 'news_id': key, 'language': 'en', 'release_utc': r['release_utc']} for key, r in lookup.items()]
        result = admitted_filing_windows(adapted, session_closes=closes, decision_clocks=decisions)
        totals['records'] += len(rows)
        for w in result['chosen']:
            if pd.isna(reference.at[w['decision'], symbol]):
                continue
            r = lookup[w['news_id']]
            assert all(calendar.session_close(s) >= pd.Timestamp(w['available_at']) for s in w['sessions'])
            chosen.setdefault(symbol, []).append({'decision': w['decision'], 'sessions': w['sessions'], 'window_close_utc': w['window_close_utc'], 'known_at': w['available_at'], 'accession': r['accession'], 'report_date': r['report_date'], 'issuer_cik': r['issuer_cik']})
            totals['chosen'] += 1
    save(output, chosen)
    return chosen, hashes, totals
