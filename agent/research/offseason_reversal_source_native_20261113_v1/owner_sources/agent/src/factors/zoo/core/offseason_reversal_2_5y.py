"""Research-only local price-return adaptation, not the paper's portfolio."""
from src.quantlib.offseason_reversal import negative_offseason_reversal as compute

__alpha_meta__ = {
    'id':'core_offseason_reversal_2_5y','nickname':'非同月长期反转（2–5年）',
    'theme':['reversal'],
    'formula_latex':r'-\operatorname{mean}_{\ell\in\{12,\ldots,59\},\;(\ell+1)\bmod12\ne0,\;R_{t-\ell}\mathrm{known}}R_{t-\ell}',
    'columns_required':['close'],
    'extras_required':['offseason_monthly_return','offseason_identity_clear','selection_eligible'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,
    'decay_horizon':21,'stage':'research',
    'notes':'Pinned OpenSourceAP MomOffSeason lag template,negative source metadata sign:44possible calendar lags12-58,excluding23/35/47/59. Native complete-month input keeps missing returns unknown instead of source fillna0;mean over available lag observations,not an invented minimum or compressed dates. Existing nonordinary identity boundaries invalidate the supplied formation span. Current fixed2022US495/price-only/cache-start2020/original monthly42decisions differ from NYSE/AMEX CRSP source;early evaluations have partial pre-cache lag support,not a certified full60month history. Distinct from existing three-year same-calendar-month momentum and MomRev extreme-quintile intersection. No GPL implementation imported or executed;no funded return or independent-alpha approval.'
}
