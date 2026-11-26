"""SEC revenue-per-basic-weighted-share adaptation;no analyst forecast input."""
from src.quantlib.revenue_surprise import monthly_revenue_surprise

__alpha_meta__={
    'id':'core_sec_drift_revenue_surprise','nickname':'SEC drift-adjusted revenue surprise',
    'theme':['growth'],'formula_latex':r'g_t=RPS_t-RPS_{t-12};u_t=g_t-mean(g_{t-3j});alpha_t=u_t/std_1(u_{t-3j}),j=1..8',
    'columns_required':['fund:quarter_revenue_per_basic_share'],'universe':['equity_us'],
    'frequency':['1M'],'decay_horizon':21,'min_warmup_bars':22,'stage':'research',
    'notes':'Independent pinned OpenSourceAP RevenueSurprise arithmetic,not copied/imported GPLcode. '
            'SEC quarterlyUSD revenue and same-filing basicweightedshares adapt Compustatrevtq/cshprq. '
            'Complete monthly grid;means/sampleSDskipmissing,min2priorinnovations,SD>1e-8. '
            'Sparse history is not8distinctannouncements. Native caller owns originalfiling/clock, '
            'singleclass,quarter/freshness and full recursiveunit-support admission. '
            'No actual-minus-analyst-consensus or funded return is computed.'}


def compute(panel):return monthly_revenue_surprise(panel['fund:quarter_revenue_per_basic_share'])
