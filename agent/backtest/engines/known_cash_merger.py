"""Opt-in US cash-only merger principal with unconfirmed payment.

The caller supplies public completion/amount evidence and a timezone-aware
availability model no later than the processing session's US open. This does
not certify historical source vintages, broker receipts or cash availability.
"""
from datetime import date, datetime, time, timezone
import math
from zoneinfo import ZoneInfo


def validate_known_cash_merger(event: dict, *, us_cash_account: bool) -> None:
    if (not us_cash_account or event.get('us_known_cash_merger_contract') is not True
            or event.get('kind') != 'merger' or event.get('child')
            or event.get('contingent_right') or event.get('us_contingent_merger_contract')
            or event.get('pay_date', 'not_explicit') is not None
            or event.get('payment_status') != 'unconfirmed'
            or event.get('cash_currency') != 'USD'):
        raise ValueError('known cash merger requires US cash-only principal, explicit unconfirmed payment and USD')
    for key in ['date', 'legal_date', 'last_trade_date']:
        value = event.get(key)
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError('known cash merger requires ISO legal/trading/processing dates')
    if not event['last_trade_date'] < event['date'] or not event['last_trade_date'] <= event['legal_date'] <= event['date']:
        raise ValueError('known cash merger has conflicting legal/trading/processing dates')
    for key in ['source', 'completion_source', 'cash_amount_source', 'cash_entitlement_id', 'availability_source', 'availability_model']:
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise ValueError('known cash merger requires identity and explicit amount/completion/clock evidence')
    amount = event.get('amount')
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
        raise ValueError('known cash merger principal must be finite and positive')
    if event.get('completion_confirmed') is not True:
        raise ValueError('announced acquisition is not evidence of completed cash entitlement')
    try:
        known = datetime.fromisoformat(event['completion_available_at'].replace('Z', '+00:00'))
    except (KeyError, ValueError, AttributeError) as exc:
        raise ValueError('known cash merger requires timezone-aware completion availability') from exc
    if known.tzinfo is None:
        raise ValueError('known cash merger availability must be timezone-aware')
    local = known.astimezone(ZoneInfo('America/New_York'))
    opening = datetime.combine(date.fromisoformat(event['date']), time(9, 30), ZoneInfo('America/New_York'))
    if local > opening or local.date() < date.fromisoformat(event['legal_date']):
        raise ValueError('completion availability cannot cancel an earlier session-open order')


def entitlement(event: dict, quantity: float, session: str) -> dict:
    if isinstance(quantity, bool) or not math.isfinite(quantity) or quantity <= 0:
        raise ValueError('known cash entitlement requires a positive finite held quantity')
    amount = quantity * event['amount']
    if not math.isfinite(amount):
        raise ValueError('nonfinite known cash entitlement')
    return {'cash_entitlement_id': event['cash_entitlement_id'], 'symbol': event['symbol'],
        'legal_date': event['legal_date'], 'processing_date': session, 'parent_quantity': quantity,
        'cash_per_share': event['amount'], 'principal_amount': amount, 'cash_currency': 'USD',
        'payment_status': 'unconfirmed', 'payment_date': None, 'payment_verified': False,
        'spendable_cash': 0.0, 'interest_accrued': 0.0, 'source': event['source'],
        'completion_source': event['completion_source'], 'cash_amount_source': event['cash_amount_source'],
        'completion_available_at': event['completion_available_at'],
        'availability_model': event['availability_model'], 'availability_source': event['availability_source'],
        'historical_source_vintage_certified': False}
