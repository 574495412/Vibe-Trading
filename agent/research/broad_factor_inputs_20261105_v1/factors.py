"""Issuer accounting research inputs. No registry, price, portfolio or order hooks.

Ratios are not valuations or return forecasts. Latest-filing selection and raw
source authentication live in the separately audited SEC input adapter.
"""
from datetime import date, datetime, timedelta
import math

FORMULAS = {
    'Q': 'min(CFO_t, parent_NI_t) / Assets_t',
    'I': '-(Assets_t - Assets_t_1) / Assets_t_1',
    'C': '(CFO_t - CFO_t_1) / Assets_t',
    'F': '(CFO_t - PPandE_cash_capex_t) / Assets_t',
    'S': '(CFO_t - stock_based_compensation_t) / Assets_t',
    'G': 'GrossProfit_t / Assets_t',
    'O': 'OperatingIncomeLoss_t / Assets_t',
    'D': 'min(CFO_t, parent_NI_t, CFO_t_1, parent_NI_t_1, CFO_t_2, parent_NI_t_2) / Assets_t',
}


def compute(annual, asof):
    """Eight signed ratios; missing/late/conflicting inputs remain None."""
    empty = {name: None for name in FORMULAS}
    if asof.tzinfo is None: raise ValueError('Aware decision time required')
    available = datetime.fromisoformat(annual['available_at'])
    if available.tzinfo is None: raise ValueError('Aware availability time required')
    if available > asof or (asof - available).days > 550 or annual['annual_start_conflict']:
        return empty
    f = annual['fields']; end = annual['period_end']; acc = annual['accession']

    def value(key, expected_end, expected_start=None, instant=False):
        row = f.get(key, {})
        if row.get('status') != 'AVAILABLE' or row.get('unit') != 'USD' or row.get('end') != expected_end:
            return None
        if not row.get('source_rows') or any(r.get('accn') != acc for r in row['source_rows']): return None
        start = row.get('start')
        if instant:
            if start is not None: return None
        elif (not start or not 330 <= (date.fromisoformat(expected_end)-date.fromisoformat(start)).days+1 <= 400
              or (expected_start is not None and start != expected_start)):
            return None
        n = float(row['value'])
        return n if math.isfinite(n) else None

    assets = value('assets', end, instant=True)
    if assets is None or assets <= 0: return empty
    start = annual['annual_start']
    current = {k:value(k, end, start) for k in ('cfo','income','capex','share_compensation','gross_profit','operating_income')}
    cfo, income = current['cfo'], current['income']
    out = dict(empty)
    if cfo is not None and income is not None: out['Q'] = min(cfo, income)/assets
    if cfo is not None and current['capex'] is not None and current['capex'] >= 0:
        out['F'] = (cfo-current['capex'])/assets
    if cfo is not None and current['share_compensation'] is not None:
        out['S'] = (cfo-current['share_compensation'])/assets
    for factor, key in [('G','gross_profit'), ('O','operating_income')]:
        if current[key] is not None: out[factor] = current[key]/assets
    if start:
        end1 = (date.fromisoformat(start)-timedelta(days=1)).isoformat()
        assets1 = value('previous_assets', end1, instant=True)
        cfo1 = value('previous_cfo', end1)
        income1 = value('previous_income', end1, f.get('previous_cfo',{}).get('start'))
        if assets1 is not None and assets1 > 0: out['I'] = -(assets-assets1)/assets1
        if cfo is not None and cfo1 is not None: out['C'] = (cfo-cfo1)/assets
        if all(v is not None for v in (cfo,income,cfo1,income1)):
            end2 = (date.fromisoformat(f['previous_cfo']['start'])-timedelta(days=1)).isoformat()
            cfo2 = value('two_year_prior_cfo', end2)
            income2 = value('two_year_prior_income', end2, f.get('two_year_prior_cfo',{}).get('start'))
            if cfo2 is not None and income2 is not None:
                out['D'] = min(cfo,income,cfo1,income1,cfo2,income2)/assets
    return {k:v if v is not None and math.isfinite(v) else None for k,v in out.items()}
