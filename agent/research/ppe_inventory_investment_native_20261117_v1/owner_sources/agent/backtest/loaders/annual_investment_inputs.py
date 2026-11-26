"""Native exact annual stock balances for PPE/inventory investment research.

No cash-capex or net-PPE proxy, comparative-year shortcut, missing zero or
account math. Current CompanyFacts are not certified historical vintages.
"""
from datetime import date
import math

import numpy as np
import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock, _number
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings

TAGS = {'gross_ppe': 'PropertyPlantAndEquipmentGross',
        'inventory': 'InventoryNet', 'assets': 'Assets'}


def index_annual_investment_facts(companyfacts):
    index = {}
    for field, tag in TAGS.items():
        for unit, rows in companyfacts.get('facts', {}).get('us-gaap', {}).get(tag, {}).get('units', {}).items():
            for row in rows:
                key = (field, row.get('accn'), row.get('end'), row.get('form'))
                index.setdefault(key, []).append(dict(row, tag=tag, unit=unit))
    return index


def _point(rows, selected, now):
    visible = []
    for row in rows:
        try:
            if row.get('filed') and date.fromisoformat(row['filed']) <= now.date():
                visible.append(row)
        except (ValueError, TypeError):
            continue
    points = [r for r in visible if r.get('start') is None]
    usd = [r for r in points if r['unit'] == 'USD']
    values = [_number(r.get('val')) for r in usd]
    status = 'missing' if not visible else 'not_point' if not points else 'wrong_unit' if not usd else 'known'
    if usd and any(v is None or r.get('filed') != selected['filed']
                   or r.get('accn') != selected['accession'] or r.get('form') != selected['form']
                   or r.get('end') != selected['period_end'] for r, v in zip(usd, values, strict=True)):
        status = 'invalid_value_or_source_identity'
    elif len(set(values)) > 1:
        status = 'conflict'
    value = values[0] if status == 'known' else None
    if value is not None:
        try:
            valid = math.isfinite(float(value)) and not (float(value) == 0 and value != 0)
        except (ValueError, OverflowError):
            valid = False
        if not valid:
            status, value = 'unrepresentable', None
    return dict(status=status, value=str(value) if value is not None else None,
                unit='USD', end=selected['period_end'], source_rows=usd)


def annual_investment_snapshot(filings, index, *, asof, max_age_days=550):
    """Select latest annual year/version, then literal same-filing USD points.

    Point balances require the exact annual report year-end, not a flow's
    start date. Signed/zero reported balances remain observed values. Missing
    latest fields never search older filings, aliases or a comparative year.
    """
    now = _clock(asof)
    if type(max_age_days) is not int or max_age_days < 1:
        raise ValueError('Positive annual availability age required')
    empty = dict(status='UNKNOWN', reason='no_known_annual', fields={},
                 gross_ppe=None, inventory=None, assets=None)
    known = [r for r in filings if _clock(r['available_at']) <= now
             and r['period_end'] <= str(now.date()) and r['filed'] <= str(now.date())]
    if not known:
        return empty
    selected = max(known, key=lambda r: (r['period_end'], r['available_at'], r['accession']))
    out = dict(empty, **selected)
    if now - _clock(selected['available_at']) > pd.Timedelta(days=max_age_days):
        return dict(out, reason='stale_latest_annual')
    if selected['form'] not in {'10-K', '10-K/A'}:
        return dict(out, reason='unsupported_latest_annual_form')
    out['fields'] = {field: _point(index.get((field, selected['accession'], selected['period_end'], selected['form']), []), selected, now)
                     for field in TAGS}
    out.update({field: value['value'] for field, value in out['fields'].items()})
    out.update(status='KNOWN_FIELDS' if all(v['status'] == 'known' for v in out['fields'].values()) else 'PARTIAL_OR_UNKNOWN',
               reason='same_selected_annual_literal_points')
    return out


def investment_one_year_inputs(snapshots, decisions):
    """Bind exact calendar-year observations on a complete XNYS month grid."""
    if not isinstance(snapshots, dict) or set(snapshots) != set(TAGS):
        raise ValueError('Explicit gross PPE, inventory and assets panels required')
    first = snapshots['gross_ppe']
    if (not isinstance(first, pd.DataFrame) or first.empty or not first.columns.is_unique
            or any(not isinstance(v, pd.DataFrame) or not v.index.equals(first.index)
                   or not v.columns.equals(first.columns) for v in snapshots.values())):
        raise ValueError('Exact unique financial panel axes required')
    for index in [first.index, decisions]:
        if (not isinstance(index, pd.DatetimeIndex) or index.empty or index.tz is not None
                or not index.is_unique or not index.is_monotonic_increasing or not index.equals(index.normalize())):
            raise ValueError('Ordered unique naive monthly observations required')
    months = first.index.to_period('M')
    if not months.is_unique or len(months) > 1 and not np.all(np.diff(months.asi8) == 1):
        raise ValueError('Complete uncompressed month grid required')
    import exchange_calendars as xcals
    cal = xcals.get_calendar('XNYS', start=months[0].start_time-pd.Timedelta(days=7),
                            end=months[-1].end_time.normalize()+pd.Timedelta(days=7))
    expected = pd.DatetimeIndex([cal.sessions_in_range(m.start_time, m.end_time.normalize())[-1] for m in months])
    if not expected.equals(first.index) or not decisions.isin(first.index).all():
        raise ValueError('Exact completed XNYS month-end snapshots required')
    result = {}
    for field, values in snapshots.items():
        source = values.copy()
        source.index = months
        for lag in [0, 12]:
            selected = source.reindex(decisions.to_period('M')-lag)
            selected.index = decisions
            result['fund:investment_'+field+('_lag12m' if lag else '')] = selected
    return result
