"""Annual sales over admitted reported-share market proxy; research only."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_annual_sales_market_proxy',
    'nickname': '年度销售额／披露股数市值代理',
    'theme': ['value'],
    'formula_latex': r'SALE_{annual}/(N_{reported,splitrolled}P_{nominal})',
    'columns_required': ['fund:annual_sales', 'fund:reported_market_proxy'],
    'universe': ['equity_us'], 'frequency': ['1d'], 'decay_horizon': 21,
    'min_warmup_bars': 0, 'stage': 'research',
    'notes': 'Positive pinned OpenSourceAP SP arithmetic. Native annual_operating_inputs '
        'owns exact selected SEC annual USD revenue/330-400day interval/accession/form/filed '
        'and acceptance+1h clocks. Missing latest sales never zero or an older-report fallback. '
        'Finite reported signed sales retained,including zero. Native industry_peer_inputs '
        'admits dated single-security DEI shares/known integer split rolling/nominal price binding. '
        'Denominator is a reported-share proxy,not exact current CRSP company MVE. '
        'Related to existing CN fund_ps_ttm valuation,whose negative-zscore PS and data '
        'contract differ;not proof of a new independent economic mechanism or alpha. '
        'Not source Compustat/CRSP portfolio replication or validated stock alpha.'
}


def compute(panel):
    sales = panel['fund:annual_sales'].astype(float)
    cap = panel['fund:reported_market_proxy'].astype(float)
    return sales.div(cap.where(np.isfinite(cap) & cap.gt(0))).where(np.isfinite(sales))
