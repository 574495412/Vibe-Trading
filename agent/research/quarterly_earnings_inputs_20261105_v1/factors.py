"""Same-filing seasonal quarterly changes, scaled by current positive assets."""
from decimal import Decimal

FORMULAS = {'EQ': '(parent_net_income_current_quarter-parent_net_income_year_ago_quarter)/current_assets',
            'SQ': '(revenue_current_quarter-revenue_year_ago_quarter)/current_assets'}


def compute(record, state):
    output = dict.fromkeys(FORMULAS)
    if state['stale_period_end'] or state['lifecycle_exclusion']:
        return output
    if not record['assets_positive_and_unique']:
        return output
    assets = Decimal(record['assets']['value'])
    if not assets.is_finite() or assets <= 0:
        return output
    for key, field in [('EQ', 'parent_income'), ('SQ', 'revenue')]:
        pair = record['fields'][field]
        if pair['status'] != 'SAME_FILING_QUARTER_PAIR_AVAILABLE':
            continue
        current, previous = Decimal(pair['current']['value']), Decimal(pair['prior']['value'])
        if current.is_finite() and previous.is_finite():
            output[key] = str((current - previous) / assets)
    return output
