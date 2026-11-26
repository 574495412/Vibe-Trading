"""Literal parent net income in the annual filing selected for common equity.

This is a local SEC adapter for source annual NI, not Compustat replication.
No older filing, quarterly summation, continuing-income or EPS substitute.
"""
from datetime import date
import math
import pandas as pd
from backtest.loaders.annual_filing_inputs import _clock, _number

TAG = 'NetIncomeLoss'


def index_annual_net_income_facts(companyfacts):
    index = {}
    node = companyfacts.get('facts', {}).get('us-gaap', {}).get(TAG, {})
    for unit, rows in node.get('units', {}).items():
        for row in rows:
            index.setdefault((row.get('accn'), row.get('end'), row.get('form')), []).append(
                dict(row, tag=TAG, unit=unit))
    return index


def annual_net_income_snapshot(selected, index, *, asof, max_age_days=550):
    """Same selected annual, exact USD flow, signed finite amount; never fill."""
    now = _clock(asof)
    out = dict(status='UNKNOWN', reason='no_selected_annual', value=None, source_rows=[])
    if type(max_age_days) is not int or max_age_days < 1:
        raise ValueError('Positive annual age required')
    if not selected.get('accession'):
        return out
    out.update({key: selected[key] for key in ['accession', 'period_end', 'filed', 'form', 'available_at']})
    if (_clock(selected['available_at']) > now
            or now - _clock(selected['available_at']) > pd.Timedelta(days=max_age_days)
            or selected['form'] not in {'10-K', '10-K/A'}
            or selected['period_end'] > str(now.date()) or selected['filed'] > str(now.date())):
        return dict(out, reason='unsupported_or_unavailable_selected_annual')
    visible = []
    for row in index.get((selected['accession'], selected['period_end'], selected['form']), []):
        try:
            if not row.get('filed') or date.fromisoformat(row['filed']) > now.date():
                continue
            if not row.get('start'):
                continue
            length = (date.fromisoformat(row['end']) - date.fromisoformat(row['start'])).days + 1
            if not 330 <= length <= 400:
                continue
        except (TypeError, ValueError):
            return dict(out, reason='invalid_annual_income_period')
        visible.append(row)
    if not visible:
        return dict(out, reason='missing_literal_annual_net_income')
    usd = [row for row in visible if row['unit'] == 'USD']
    out['source_rows'] = usd
    if not usd:
        return dict(out, reason='wrong_income_unit')
    if len({row['start'] for row in usd}) != 1:
        return dict(out, reason='conflicting_annual_start')
    values = [_number(row.get('val')) for row in usd]
    if any(value is None or row['filed'] != selected['filed']
           for row, value in zip(usd, values, strict=True)):
        return dict(out, reason='invalid_value_or_filing_date')
    if len(set(values)) != 1:
        return dict(out, reason='conflicting_annual_net_income')
    value = values[0]
    try:
        valid = math.isfinite(float(value)) and not (float(value) == 0 and value != 0)
    except (ValueError, OverflowError):
        valid = False
    if not valid:
        return dict(out, reason='unrepresentable_annual_net_income')
    return dict(out, status='KNOWN_ANNUAL_NET_INCOME',
                reason='same_selected_annual_literal_net_income',
                value=str(value), annual_start=usd[0]['start'])
