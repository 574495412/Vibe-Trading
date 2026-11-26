"""Local HK annual-statement input contract for the native factor registry.

This prepares ROA/asset growth only. Row/column interpretation needs a reviewed
source extraction; matching PDF text is evidence integrity, not an automated
accounting opinion or historical publication-vintage certification.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import re
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

import numpy as np
import pandas as pd

FIELDS = ('consolidated_profit_after_tax', 'total_assets', 'previous_total_assets')
COLUMNS = ('fund:roa', 'fund:asset_growth')
ROLES = {'row', 'column_header', 'unit_header', 'scope_header'}
SCALES = {1, 1000, 1000000, 1000000000}
UNIT_CURRENCY = {'HKD': r'HK\$|Hong Kong Dollar', 'USD': r'US\$|US dollars', 'CNY': r'RMB|Renminbi'}
UNIT_SCALE = {1000: r'thousand|\$000', 1000000: r'million|\$m\b', 1000000000: r'billion|\$bn\b'}


def _clock(value: Any) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError('Timezone-aware source/decision timestamp required')
    return stamp.tz_convert('UTC')


def _plain(text: str) -> str:
    return ' '.join(text.split())


def display_number(value: str) -> Decimal | None:
    """Parse a financial-table token, keeping dash/blank as unknown, never zero."""
    if not isinstance(value, str):
        raise ValueError('Financial display token must be a string')
    token = value.strip()
    if token in {'', '-', '–', '—', 'N/A', 'n/a'}:
        return None
    if not re.fullmatch(r'(?:-?\d+(?:,\d{3})*(?:\.\d+)?|\(\d+(?:,\d{3})*(?:\.\d+)?\))', token):
        raise ValueError('Malformed or ambiguous financial display token')
    negative = token.startswith('(')
    number = Decimal(token.strip('()').replace(',', ''))
    return -number if negative else number


def validate_hk_annual_statement(statement: Mapping[str, Any], *,
                                 page_texts: Mapping[int, str], observed_sha256: str) -> dict:
    """Bind reviewed annual fields to one PDF, exact source pages and units.

    Missing fields are legitimate UNKNOWN. Supplied but conflicting/incorrect
    evidence is rejected, rather than silently rescuing another extraction.
    ``classification`` is a reviewed content classification, not merely the
    HKEX Final Results search tag. Nonfinancial notices do not create fields;
    correction_unknown explicitly invalidates a latest financial snapshot.
    """
    row = dict(statement)
    if not re.fullmatch(r'\d{4}\.HK', str(row.get('symbol', ''))):
        raise ValueError('Exact HK symbol required')
    if not re.fullmatch(r'\d+', str(row.get('news_id', ''))):
        raise ValueError('Exact HKEX NEWS_ID required')
    if (not re.fullmatch(r'[a-f0-9]{64}', observed_sha256)
            or row.get('source_sha256') != observed_sha256):
        raise ValueError('Observed PDF digest mismatch')
    url = urlparse(str(row.get('document_url', '')))
    if url.scheme != 'https' or url.hostname != 'www1.hkexnews.hk' or not url.path.startswith('/listedco/listconews/') or not url.path.endswith('.pdf'):
        raise ValueError('Original HKEX PDF URL required')
    released = _clock(row.get('release_utc'))
    classification = row.get('classification')
    if classification not in {'annual_financial', 'nonfinancial', 'correction_unknown'}:
        raise ValueError('Reviewed annual document classification required')
    if row.get('source_review_status') != 'reviewed':
        raise ValueError('Unreviewed extraction is not an admitted statement')
    if classification == 'nonfinancial':
        if row.get('fields') or row.get('period_start') is not None or row.get('period_end') is not None:
            raise ValueError('Administrative notice must not invent financial fields or a fiscal period')
        return {**row, 'available_at': (released + pd.Timedelta(hours=1)).isoformat(),
                'validated_evidence_count': 0, 'input_contract': 'hk_annual_v1',
                'historical_vintage_certified': False,
                'ratios': dict.fromkeys(COLUMNS), 'unknown_reasons': ['nonfinancial']}
    start, end = date.fromisoformat(row['period_start']), date.fromisoformat(row['period_end'])
    if not 330 <= (end - start).days + 1 <= 400 or end >= released.date():
        raise ValueError('Complete annual period must precede publication')
    prior_end = (start - timedelta(days=1)).isoformat()
    evidence_checked = 0
    values = {}
    for name in FIELDS:
        field = row.get('fields', {}).get(name)
        if field is None:
            values[name] = None
            continue
        if classification != 'annual_financial':
            raise ValueError('Nonfinancial/unknown corrections cannot carry admitted fields')
        if field.get('scope') != 'consolidated' or field.get('currency') not in {'HKD', 'CNY', 'USD'}:
            raise ValueError('Consolidated scope and explicit supported currency required')
        if type(field.get('scale')) is not int or field['scale'] not in SCALES:
            raise ValueError('Explicit supported integer scale required')
        expected_start = start.isoformat() if name == FIELDS[0] else None
        expected_end = prior_end if name == FIELDS[2] else end.isoformat()
        if field.get('start') != expected_start or field.get('end') != expected_end:
            raise ValueError('Field is not the declared same-report annual/comparative period')
        evidence = field.get('evidence', [])
        if {e.get('role') for e in evidence} != ROLES:
            raise ValueError('Require row/year-column/unit/consolidation-header evidence')
        year_headers = ' '.join(e['quote'] for e in evidence if e['role'] == 'column_header')
        if not re.search(r'(?<!\d)' + expected_end[:4] + r'(?!\d)', year_headers):
            raise ValueError('Chosen column year missing from its source evidence')
        unit_headers = ' '.join(e['quote'] for e in evidence if e['role'] == 'unit_header')
        if not re.search(UNIT_CURRENCY[field['currency']], unit_headers, re.I):
            raise ValueError('Declared field currency absent from unit evidence')
        if field['scale'] > 1 and not re.search(UNIT_SCALE[field['scale']], unit_headers, re.I):
            raise ValueError('Declared field scale absent from unit evidence')
        if field['scale'] == 1 and re.search(r'million|billion|thousand|\$m\b|\$bn\b|\$000', unit_headers, re.I):
            raise ValueError('Unscaled field conflicts with scaled source units')
        number = display_number(field.get('display_value'))
        for item in evidence:
            page, quote = item.get('page'), item.get('quote')
            if type(page) is not int or page < 1 or not isinstance(quote, str) or not _plain(quote):
                raise ValueError('Exact one-based page and nonempty source excerpt required')
            if page not in page_texts or _plain(quote) not in _plain(page_texts[page]):
                raise ValueError('Reviewed excerpt not found on the bound PDF page')
            if item['role'] == 'row' and field['display_value'].strip() not in quote:
                raise ValueError('Financial row excerpt does not contain display token')
            evidence_checked += 1
        values[name] = None if number is None else number * field['scale']
    output = {**row, 'available_at': (released + pd.Timedelta(hours=1)).isoformat(),
              'validated_evidence_count': evidence_checked, 'input_contract': 'hk_annual_v1',
              'historical_vintage_certified': False,
              'ratios': dict.fromkeys(COLUMNS), 'unknown_reasons': []}
    if classification != 'annual_financial':
        output['unknown_reasons'].append(classification)
        return output
    assets, previous, profit = (values[k] for k in ('total_assets', 'previous_total_assets', 'consolidated_profit_after_tax'))
    if assets is None or assets <= 0:
        output['unknown_reasons'].append('missing_or_nonpositive_current_assets')
        return output
    fields = row.get('fields', {})
    if profit is None:
        output['unknown_reasons'].append('missing_annual_consolidated_profit')
    elif fields[FIELDS[0]]['currency'] != fields['total_assets']['currency']:
        output['unknown_reasons'].append('profit_assets_currency_mismatch')
    else:
        output['ratios']['fund:roa'] = float(profit / assets)
    if previous is None or previous <= 0:
        output['unknown_reasons'].append('missing_or_nonpositive_comparative_assets')
    elif fields[FIELDS[2]]['currency'] != fields['total_assets']['currency']:
        output['unknown_reasons'].append('current_comparative_assets_currency_mismatch')
    else:
        output['ratios']['fund:asset_growth'] = float(assets / previous - 1)
    if any(value is not None and not np.isfinite(value) for value in output['ratios'].values()):
        raise ValueError('Finite Decimal ratios overflow native float inputs')
    return output


def hk_annual_snapshot_panel(statements: Sequence[Mapping[str, Any]], *,
                             decision_clocks: pd.Series,
                             max_period_end_age_days: int = 550) -> tuple[pd.DataFrame, list[dict]]:
    """Expand one issuer's latest known whole statement; never fill invalid fields.

    Same-clock duplicate financial statements are unknown unless independently
    reconciled upstream into one reviewed financial extraction. A new annual
    statement for an older fiscal period cannot regress the selected year.
    """
    if type(max_period_end_age_days) is not int or max_period_end_age_days < 1:
        raise ValueError('Positive integer statement age limit required')
    if not decision_clocks.index.is_unique or not decision_clocks.index.is_monotonic_increasing:
        raise ValueError('Unique ascending decision rows required')
    clocks = [_clock(value) for value in decision_clocks]
    if any(a >= b for a, b in zip(clocks, clocks[1:])):
        raise ValueError('Strictly ascending decision clocks required')
    symbols = {r.get('symbol') for r in statements}
    ids = [r.get('news_id') for r in statements]
    if len(symbols) > 1 or len(ids) != len(set(ids)):
        raise ValueError('One issuer and unique NEWS_IDs required')
    for row in statements:
        if row.get('input_contract') != 'hk_annual_v1':
            raise ValueError('Use source-validated annual statements')
        if _clock(row['available_at']) != _clock(row['release_utc']) + pd.Timedelta(hours=1):
            raise ValueError('Availability must equal exact publication plus one hour')
    records = [r for r in statements if r['classification'] != 'nonfinancial']
    panel = pd.DataFrame(np.nan, index=decision_clocks.index, columns=COLUMNS)
    audit = []
    for index, now in zip(decision_clocks.index, clocks):
        eligible = [r for r in records if _clock(r['available_at']) <= now]
        detail = dict(decision=str(index), asof=now.isoformat(), selected_news_ids=[], status='unknown_no_statement')
        if eligible:
            latest_year = max(r['period_end'] for r in eligible)
            eligible = [r for r in eligible if r['period_end'] == latest_year]
            latest_clock = max(_clock(r['available_at']) for r in eligible)
            selected = [r for r in eligible if _clock(r['available_at']) == latest_clock]
            detail['selected_news_ids'] = [r['news_id'] for r in selected]
            age = (now.date() - date.fromisoformat(latest_year)).days
            detail['period_end_age_days'] = age
            if len(selected) > 1:
                detail['status'] = 'unknown_same_clock_annual_conflict'
            elif not 0 <= age <= max_period_end_age_days:
                detail['status'] = 'unknown_stale_statement'
            elif selected[0]['classification'] == 'correction_unknown':
                detail['status'] = 'unknown_latest_correction'
            else:
                values = selected[0]['ratios']
                for column in COLUMNS:
                    if values[column] is not None:
                        panel.loc[index, column] = values[column]
                detail.update(status='partial_or_complete', unknown_reasons=selected[0]['unknown_reasons'])
        audit.append(detail)
    return panel, audit
