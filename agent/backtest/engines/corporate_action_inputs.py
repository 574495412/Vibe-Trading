"""Keep publisher price adjustments separate from shareholder entitlements.

This adapter is explicitly for input lists whose `split` entries came from
vendor adjustment histories. It must not be applied to arbitrary legal actions.
"""
from copy import deepcopy
import math


def resolve_vendor_split_events(events, admitted_splits=None):
    """Replace price-only factors with declared actions or a fail-closed event.

    Existing integer-forward ratios retain the previously declared research
    model. Noninteger/reverse splits require an explicit entitlement contract.
    A distribution for the same parent/session consumes the price adjustment:
    the parent share count must not also be multiplied by that adjustment.
    """
    admitted_splits = admitted_splits or {}
    distributions = {(e['symbol'], e['date']) for e in events if e['kind'] == 'distribution'}
    output, audit = [], []
    for original in events:
        e = deepcopy(original)
        if e['kind'] != 'split':
            output.append(e)
            continue
        key = (e['symbol'], e['date'])
        ratio = float(e['ratio'])
        if not math.isfinite(ratio) or ratio <= 0:
            raise ValueError('Invalid vendor adjustment factor')
        if key in admitted_splits:
            contract = admitted_splits[key]
            if contract['kind'] != 'split' or not contract.get('source'):
                raise ValueError('Explicit split entitlement and source required')
            e = dict(contract, symbol=e['symbol'], date=e['date'], priority=0)
            resolution = 'EXPLICIT_SPLIT_CONTRACT'
        elif key in distributions:
            audit.append({'original': original, 'resolution': 'PRICE_ONLY_DISTRIBUTION_FACTOR_REMOVED'})
            continue
        elif ratio >= 2 and ratio.is_integer():
            e['entitlement_basis'] = 'declared_integer_forward_split_research_model'
            resolution = 'INTEGER_FORWARD_MODEL_RETAINED'
        else:
            e = {'symbol': e['symbol'], 'date': e['date'], 'kind': 'unsupported',
                 'source': e.get('source'), 'reason': 'PRICE_FACTOR_HAS_NO_SHARE_ENTITLEMENT',
                 'vendor_price_factor': ratio}
            resolution = 'UNKNOWN_ENTITLEMENT_FAIL_CLOSED'
        audit.append({'original': original, 'resolution': resolution})
        output.append(e)
    return output, audit
