"""Opt-in parent-retaining US stock distribution, with unknown fractional cash.

Entitlement follows the prior cum-distribution close under explicitly sourced
due bills. Whole-share delivery and next-session sale are research assumptions,
not certified custody. This is not a parent-removing stock-merger contract.
"""
from datetime import date, datetime, time, timedelta
from fractions import Fraction
import re
from zoneinfo import ZoneInfo

from backtest.engines.stock_merger_cil import _stamp, stock_merger_entitlement


def validate_stock_distribution_cil(event, *, us_cash_account, whole_shares):
    if (not us_cash_account or not whole_shares
            or event.get('us_stock_distribution_cil_contract') is not True):
        raise ValueError('Stock distribution requires a native US whole-share cash account')
    if (event.get('kind') != 'distribution' or event.get('parent_retained') is not True
            or not isinstance(event.get('symbol'), str) or not event['symbol'].endswith('.US')
            or not isinstance(event.get('child'), str) or not event['child'].endswith('.US')
            or event['child'] == event['symbol']):
        raise ValueError('Stock distribution requires a retained US parent and distinct US child')
    if any(event.get(key) for key in (
            'us_known_cash_merger_contract', 'us_known_mixed_merger_cash_contract',
            'us_stock_merger_cil_contract', 'us_sourced_stock_successor_contract',
            'us_contingent_merger_contract', 'contingent_right')):
        raise ValueError('Stock distribution cannot be mixed with merger contracts')
    if (type(event.get('amount')) not in {int, float} or event['amount'] != 0
            or event.get('cash_currency') != 'USD' or event.get('payment_status') != 'unconfirmed'
            or event.get('pay_date', 'missing') is not None
            or event.get('actual_cash_amount', 'missing') is not None
            or event.get('fractional_proceeds_known') is not False
            or event.get('cash_fraction_policy') != 'cash_in_lieu_unknown_unpaid'):
        raise ValueError('Distribution fractional cash must be explicitly unknown, unpaid and unspendable')
    n, d = event.get('stock_ratio_numerator'), event.get('stock_ratio_denominator')
    if (type(n) is not int or type(d) is not int or min(n, d) <= 0
            or type(event.get('ratio')) not in {int, float} or event['ratio'] != float(Fraction(n, d))):
        raise ValueError('Exact positive rational distribution ratio required')
    fields = ['date', 'legal_date', 'record_date', 'entitlement_close_date',
              'due_bill_start', 'due_bill_end', 'due_bill_notice_publication_date']
    for key in fields:
        value = event.get(key)
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError('ISO distribution and due-bill dates required')
    if not (event['due_bill_notice_publication_date'] < event['record_date'] == event['due_bill_start']
            <= event['legal_date'] <= event['entitlement_close_date'] == event['due_bill_end'] < event['date']):
        raise ValueError('Distribution record, closing and cum/ex dates conflict')
    if event.get('entitlement_basis') != 'prior_cum_distribution_close_with_due_bills':
        raise ValueError('Distribution requires sourced transferable due-bill entitlement')
    if (event.get('completion_confirmed') is not True
            or event.get('broker_delivery_certified') is not False
            or event.get('stock_delivery_model') != 'effective_session_then_native_liquidation'):
        raise ValueError('Require completed distribution and explicitly modeled delivery')
    for key in ['source', 'completion_source', 'stock_entitlement_source', 'cash_fraction_source',
                'cash_entitlement_id', 'availability_source', 'availability_model', 'due_bill_source']:
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise ValueError('Distribution needs completion, exact ratio, due-bill and fractional-right sources')
    if event.get('completion_availability_basis') != 'sec_acceptance_exact':
        raise ValueError('Distribution completion currently requires exact SEC acceptance')
    accession = event.get('completion_sec_accession')
    match = re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/(\d+)/(\d{18})/[^/]+', event['completion_source'])
    if (not isinstance(accession, str) or not re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession)
            or not match or match[2] != accession.replace('-', '')):
        raise ValueError('Distribution requires matching original SEC completion accession')
    index = f'https://www.sec.gov/Archives/edgar/data/{match[1]}/{match[2]}/{accession}-index.html'
    if event['availability_source'] != index:
        raise ValueError('Distribution requires the matching SEC index clock source')
    for key in ['completion_clock_sha256', 'due_bill_notice_sha256']:
        if not isinstance(event.get(key), str) or not re.fullmatch(r'[0-9a-f]{64}', event[key]):
            raise ValueError('Frozen distribution clock and due-bill source hashes required')
    accepted = _stamp(event.get('completion_sec_accepted_at'))
    if (_stamp(event.get('completion_available_at')) != accepted
            or _stamp(event.get('completion_published_at')) != accepted):
        raise ValueError('Distribution completion availability must equal admitted SEC acceptance')
    local = accepted.astimezone(ZoneInfo('America/New_York'))
    opening = datetime.combine(date.fromisoformat(event['date']), time(9, 30), ZoneInfo('America/New_York'))
    if local > opening or local.date() < date.fromisoformat(event['legal_date']):
        raise ValueError('Distribution completion is not known by the ex-distribution open')
    if event.get('due_bill_notice_availability_basis') != 'publication_date_eod_plus_one_hour':
        raise ValueError('Explicit modeled due-bill notice clock required')
    published_eod = datetime.combine(date.fromisoformat(event['due_bill_notice_publication_date']),
                                    time(23, 59, 59, 999000), ZoneInfo('America/New_York'))
    notice = _stamp(event.get('due_bill_notice_available_at'))
    if (notice != published_eod + timedelta(hours=1)
            or notice >= datetime.combine(date.fromisoformat(event['due_bill_start']), time(), ZoneInfo('America/New_York'))):
        raise ValueError('Modeled due-bill notice must precede its entitlement period')


def stock_distribution_entitlement(event, quantity, session, quote, scenario):
    if (event.get('kind') != 'distribution' or event.get('parent_retained') is not True
            or event.get('us_stock_distribution_cil_contract') is not True):
        raise ValueError('Whole distribution arithmetic requires an explicit retained-parent event')
    # Reuse native exact rational/quote arithmetic without changing the event's
    # distribution kind or applying the merger validator/parent-removal path.
    receipt = stock_merger_entitlement(event, quantity, session, quote, scenario)
    receipt.update(parent_retained=True, parent_quantity_after=int(quantity),
                   entitlement_basis=event['entitlement_basis'], record_date=event['record_date'],
                   entitlement_close_date=event['entitlement_close_date'],
                   due_bill_start=event['due_bill_start'], due_bill_end=event['due_bill_end'],
                   due_bill_source=event['due_bill_source'],
                   due_bill_notice_available_at=event['due_bill_notice_available_at'],
                   due_bill_notice_availability_basis=event['due_bill_notice_availability_basis'],
                   due_bill_notice_sha256=event['due_bill_notice_sha256'],
                   cost_basis_model='unchanged_parent_and_zero_incremental_child_basis_not_tax_allocation')
    return receipt
