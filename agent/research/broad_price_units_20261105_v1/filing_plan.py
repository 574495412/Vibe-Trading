"""Select original event disclosures by fixed date windows, not economic results."""
from datetime import date, datetime, timedelta, timezone
from .inventory import HERE, AUDIT, LIFE, read, save, sha
from ..broad_universe_source_audit_20261105_v1.financial_coverage import metadata_rows


def run():
    leads = read(HERE / 'action_leads.json')['events']
    anchors = read(AUDIT / 'anchor_security_links_v2.json')['members']
    old_events = {e['symbol']: e for e in read(LIFE / 'lifecycle_events.json')['events']}
    source_paths = set()
    missing_archives = {}
    jobs = {}
    candidates = {}
    for event in leads:
        symbol = event['symbol']
        when = date.fromisoformat(event['date'])
        first, last = when - timedelta(days=90), min(date(2026, 11, 5), when + timedelta(days=30))
        cik = anchors[symbol]['issuer_cik'] or anchors[symbol]['historical_snapshot_cik']
        folder = AUDIT / 'sec_raw' / cik
        old_event = old_events.get(symbol)
        if old_event and old_event.get('new_issuer_cik') and event['date'] > old_event['effective_date']:
            cik = old_event['new_issuer_cik']
            folder = LIFE / 'successor_raw' / cik
        path = folder / 'submissions.json'
        source_paths.add(path)
        meta = read(path)
        rows = metadata_rows(meta['filings']['recent'])
        for historical in meta['filings'].get('files', []):
            if historical['filingTo'] < first.isoformat() or historical['filingFrom'] > last.isoformat():
                continue
            history_path = folder / historical['name']
            if not history_path.exists():
                missing_archives[historical['name']] = {'cik': cik,
                    'url': 'https://data.sec.gov/submissions/' + historical['name'],
                    'range': [historical['filingFrom'], historical['filingTo']]}
                continue
            source_paths.add(history_path)
            rows.extend(metadata_rows(read(history_path)))
        unique = {r['accessionNumber']: r for r in rows}
        selected = [r for r in unique.values() if r['form'] in {'8-K', '8-K/A', '6-K', '6-K/A'}
            and first.isoformat() <= r['filingDate'] <= last.isoformat()]
        event_key = symbol + '__' + event['date']
        candidates[event_key] = []
        for filing in selected:
            key = cik + '__' + filing['accessionNumber']
            job = jobs.setdefault(key, {'cik': cik, 'labels': [], 'event_keys': [], 'filing': filing,
                'url': f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{filing["accessionNumber"].replace("-", "")}/{filing["primaryDocument"]}'})
            if symbol not in job['labels']:
                job['labels'].append(symbol)
            if event_key not in job['event_keys']:
                job['event_keys'].append(event_key)
            candidates[event_key].append(key)
    save(HERE / 'filing_capture_plan.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'selection': 'All 8-K/8-K-A/6-K/6-K-A in each observed action date minus90 through plus30 calendar days, capped at capture date; no result-based selection.',
        'event_candidates': candidates, 'jobs': jobs, 'missing_archives': missing_archives,
        'source_files': {str(p): sha(p) for p in sorted(source_paths)},
        'action_leads_sha256': sha(HERE / 'action_leads.json'), 'code_sha256': sha(__file__),
        'source_candidates_do_not_prove_action_semantics': True,
        'workers': 3, 'minimum_request_start_interval_seconds': .4, 'orders_enabled': False})
    print({'events': len(leads), 'original_filing_candidates': len(jobs),
        'missing_archives': list(missing_archives),
        'no_filing_candidates': [k for k, v in candidates.items() if not v]})


if __name__ == '__main__':
    run()
