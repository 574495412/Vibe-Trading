"""Point-in-time DEI shares and fixed six/eighteen-month source endpoints.

Local SEC adaptation; not exact CRSP monthly shares/cfacshr or a return model.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import math

import pandas as pd
import exchange_calendars as xcals

FORMS = {'10-K','10-K/A','10-Q','10-Q/A','20-F','20-F/A','40-F','40-F/A'}


def _clock(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError('Explicit aware source/decision clock required')
    return stamp


def index_dei_share_facts(companyfacts):
    result = {}
    tag = companyfacts.get('facts',{}).get('dei',{}).get('EntityCommonStockSharesOutstanding',{})
    for unit, rows in tag.get('units',{}).items():
        for row in rows:
            result.setdefault(row.get('accn'),[]).append(dict(row,unit=unit))
    return result


def select_reported_dei_shares(filings, index, *, asof, freshness_days=183):
    """Select latest known report first; its absent/conflicting shares invalidate.

    Whole-entity DEI point facts only, never GAAP weighted averages or float.
    Fact filing date must bind to the selected original filing date.
    """
    now = _clock(asof)
    if type(freshness_days) is not int or freshness_days < 1:
        raise ValueError('Positive share freshness bound required')
    available = []
    for filing in filings:
        if filing.get('form') not in FORMS or not filing.get('reportDate'):
            continue
        known = _clock(filing['acceptanceDateTime']) + pd.Timedelta(hours=1)
        if known <= now:
            available.append((filing['reportDate'], known, filing['accessionNumber'], filing))
    if not available:
        return dict(status='UNKNOWN', reason='no_available_report')
    period, known, accession, filing = max(available,key=lambda r:r[:3])
    base = dict(accession=accession, form=filing['form'], report_date=period,
                available_at=known.isoformat(), filed_date=filing['filingDate'])
    points = [r for r in index.get(accession,[]) if r.get('start') is None]
    if not points:
        return dict(base,status='UNKNOWN',reason='latest_report_has_no_entitywide_DEI_shares')
    if any(not r.get('end') or not period <= r['end'] <= filing['filingDate']
           or r.get('form') != filing['form'] or r.get('filed') != filing['filingDate'] for r in points):
        return dict(base,status='UNKNOWN',reason='invalid_cover_date_form_or_filing_binding')
    latest = max(r['end'] for r in points)
    rows = [r for r in points if r['end']==latest]
    if any(r['unit']!='shares' for r in rows):
        return dict(base,status='UNKNOWN',reason='wrong_share_unit')
    try:
        values = {Decimal(str(r['val'])) for r in rows}
        valid = len(values)==1 and all(v.is_finite() and v>0 and v==int(v) for v in values)
    except (KeyError,InvalidOperation,ValueError,OverflowError):
        valid = False
    if not valid:
        return dict(base,status='UNKNOWN',reason='conflicting_or_invalid_shares')
    age = (now.date()-date.fromisoformat(latest)).days
    if not 0 <= age <= freshness_days:
        return dict(base,status='UNKNOWN',reason='stale_or_future_share_observation')
    value = next(iter(values))
    try:
        representable = math.isfinite(float(value)) and float(value)>0
    except (OverflowError,ValueError):
        representable = False
    if not representable:
        return dict(base,status='UNKNOWN',reason='unrepresentable_shares')
    return dict(base,status='AVAILABLE_REPORTED_SHARES',reason=None,observation_date=latest,
                age_days=age,value=str(value),unit='shares',tag='dei:EntityCommonStockSharesOutstanding',source_rows=rows)


def share_issuance_endpoints(snapshots, events_by_symbol, *, months, symbols):
    """Native source6/18calendar-month endpoints, never a compressed valid-row lag.

    No adjustment-factor substitute: any evidenced unit event crossing the two
    original observation dates through the later endpoint makes the pair unknown.
    Unknown unreported issuance and incomplete event coverage are not certified.
    """
    index = pd.DatetimeIndex(months)
    if (index.tz is not None or not index.is_unique or not index.is_monotonic_increasing
            or len(index)<19 or len(set(symbols))!=len(symbols)):
        raise ValueError('Unique ordered naive monthly dates/symbols required')
    periods = index.to_period('M')
    if not all(b-a==1 for a,b in zip(periods.asi8[:-1],periods.asi8[1:])):
        raise ValueError('Consecutive calendar months required')
    calendar=xcals.get_calendar('XNYS',start=str((index[0]-pd.Timedelta(days=40)).date()),
                                end=str((index[-1]+pd.Timedelta(days=40)).date()))
    clocks={}
    for day in index:
        month=day.to_period('M')
        expected=calendar.sessions_in_range(month.start_time,month.end_time.normalize())[-1].tz_localize(None)
        if day!=expected:
            raise ValueError('Actual XNYS month-end observations required')
        clocks[day]=calendar.session_close(day)+pd.Timedelta(minutes=5)
    older = pd.DataFrame(float('nan'),index=index,columns=symbols)
    newer = older.copy(); ledger=[]
    for i, day in enumerate(index):
        for symbol in symbols:
            row=dict(decision=str(day.date()),symbol=symbol,known=False,reason='source_lag_warmup')
            if i>=18:
                a,b=index[i-18],index[i-6]
                first=snapshots.get(symbol,{}).get(str(a.date()));last=snapshots.get(symbol,{}).get(str(b.date()))
                row.update(older_endpoint=str(a.date()),newer_endpoint=str(b.date()))
                if not first or not last or first['status']!='AVAILABLE_REPORTED_SHARES' or last['status']!='AVAILABLE_REPORTED_SHARES':
                    row['reason']='unknown_original_endpoint'
                else:
                    for record, endpoint in [(first,a),(last,b)]:
                        if (_clock(record['available_at'])>clocks[endpoint] or record['unit']!='shares'
                                or record['tag']!='dei:EntityCommonStockSharesOutstanding'
                                or not record['report_date']<=record['observation_date']<=record['filed_date']<=endpoint.strftime('%Y-%m-%d')
                                or not 0<=(endpoint.date()-date.fromisoformat(record['observation_date'])).days<=183):
                            raise ValueError('Original share snapshot failed endpoint contract')
                    start=min(first['observation_date'],last['observation_date'])
                    crossing=[e for e in events_by_symbol.get(symbol,[]) if start<=e['session']<=str(b.date())]
                    if crossing:
                        row.update(reason='known_unit_event_crosses_source_pair',unit_events=crossing)
                    else:
                        va,vb=Decimal(first['value']),Decimal(last['value'])
                        if any(not v.is_finite() or v<=0 or v!=int(v) for v in [va,vb]):
                            raise ValueError('Positive integer disclosed shares required')
                        older.at[day,symbol]=float(va);newer.at[day,symbol]=float(vb)
                        row.update(known=True,reason=None,older_value=str(va),newer_value=str(vb),
                                   older_observation=first['observation_date'],newer_observation=last['observation_date'],
                                   older_accession=first['accession'],newer_accession=last['accession'])
            ledger.append(row)
    return dict(older=older,newer=newer,ledger=ledger,source_lags=[6,18],
                CRSP_equivalence=False,historical_API_vintage_certified=False)
