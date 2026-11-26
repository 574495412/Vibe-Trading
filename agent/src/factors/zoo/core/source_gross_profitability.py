"""Pinned positive GP formula, with explicitly admitted nonfinancial SIC."""
import numpy as np

__alpha_meta__={
    'id':'core_source_gross_profitability','theme':['quality'],
    'formula_latex':r'(Revenue-COGS)/Assets\quad SIC<6000\;or\;SIC\ge7000',
    'columns_required':['fund:gp_sales','fund:gp_cogs','fund:gp_assets'],
    'extras_required':['gp_source_sic'],'universe':['equity_us'],'frequency':['1M'],
    'min_warmup_bars':0,'decay_horizon':252,'stage':'research',
    'notes':'Pinned OpenSourceAP GP positive source formula and SIC financial exclusion. Local same-accession SEC annual USD inputs,positive asset guard,anchored original SIC and monthly diagnostics differ from Compustat,June annual value-weighted quintiles/source12monthholding. Neither literalGrossProfit-only old auxiliary G nor whole profitability-quality blend. No missing cost zero or netprofit substitute;research definition not acceptedalpha.'
}


def compute(panel):
    sales,cogs,assets=[panel[k]for k in ['fund:gp_sales','fund:gp_cogs','fund:gp_assets']]
    sic=panel['gp_source_sic']
    valid=np.isfinite(sales)&np.isfinite(cogs)&np.isfinite(assets)&assets.gt(0)&np.isfinite(sic)&(sic.lt(6000)|sic.ge(7000))
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):value=(sales-cogs)/assets
    return value.where(valid&np.isfinite(value))
