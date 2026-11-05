"""Point-in-time reported share counts; never substitute weighted-average shares."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

FORMS = {'10-K', '10-K/A', '10-Q', '10-Q/A', '20-F', '20-F/A', '40-F', '40-F/A'}


def select(filings, facts, asof, freshness_days=183):
    if asof.tzinfo is None:
        raise ValueError('Aware decision time required')
    available = []
    for filing in filings:
        if filing['form'] not in FORMS or not filing.get('reportDate'):
            continue
        accepted = datetime.fromisoformat(filing['acceptanceDateTime'].replace('Z', '+00:00'))
        if accepted.tzinfo is None:
            raise ValueError('Aware acceptance time required')
        known_at = accepted + timedelta(hours=1)
        if known_at <= asof:
            available.append((filing['reportDate'], known_at, filing['accessionNumber'], filing))
    if not available:
        return {'status': 'UNKNOWN', 'reason': 'no_available_report'}
    period, known_at, accession, filing = max(available, key=lambda x: x[:3])
    base = {'accession': accession, 'form': filing['form'], 'report_date': period,
            'available_at': known_at.isoformat(), 'filed_date': filing['filingDate']}
    candidates = [r for r in facts if r.get('accn') == accession and r.get('start') is None]
    if not candidates:
        return {**base, 'status': 'UNKNOWN', 'reason': 'latest_report_has_no_entitywide_DEI_shares'}
    # Any inconsistent cover observation in the selected report is retained as unknown.
    if any(not r.get('end') or not period <= r['end'] <= filing['filingDate']
           or r.get('form') != filing['form'] for r in candidates):
        return {**base, 'status': 'UNKNOWN', 'reason': 'invalid_cover_date_or_form', 'source_rows': candidates}
    end = max(r['end'] for r in candidates)
    rows = [r for r in candidates if r['end'] == end]
    values = {Decimal(str(r['val'])) for r in rows}
    if len(values) != 1 or any(not v.is_finite() or v <= 0 or v != int(v) for v in values):
        return {**base, 'status': 'UNKNOWN', 'reason': 'conflicting_or_invalid_shares', 'source_rows': rows}
    age = (asof.date() - date.fromisoformat(end)).days
    if age < 0 or age > freshness_days:
        return {**base, 'status': 'UNKNOWN', 'reason': 'stale_or_future_share_observation',
                'observation_date': end, 'age_days': age}
    return {**base, 'status': 'AVAILABLE_REPORTED_SHARES', 'reason': None,
            'observation_date': end, 'age_days': age, 'value': str(next(iter(values))),
            'unit': 'shares', 'tag': 'dei:EntityCommonStockSharesOutstanding', 'source_rows': rows}


def roll_forward(record, day, symbol, events):
    """Apply only prior known integer-forward split model events to reported shares."""
    if record['status'] != 'AVAILABLE_REPORTED_SHARES':
        return {'status': 'UNKNOWN', 'reason': record['reason']}
    start = record['observation_date']; shares = Decimal(record['value']); used = []
    for event in events:
        if event['symbol'] != symbol or not start <= event['session'] <= day:
            continue
        if event['session'] == start:
            return {'status': 'UNKNOWN', 'reason': 'share_observation_on_action_date_clock_unknown'}
        if event['kind'] != 'INTEGER_FORWARD_SPLIT_MODEL':
            return {'status': 'UNKNOWN', 'reason': 'nonsimple_action_since_share_observation'}
        ratio = Decimal(event['ratio'])
        if not ratio.is_finite() or ratio < 2 or ratio != int(ratio):
            raise ValueError('Unexpected integer split model')
        shares *= ratio; used.append(event)
    return {'status': 'AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES', 'value': str(shares), 'events': used,
            'unreported_issuance_or_buybacks_after_observation_unknown': True}
