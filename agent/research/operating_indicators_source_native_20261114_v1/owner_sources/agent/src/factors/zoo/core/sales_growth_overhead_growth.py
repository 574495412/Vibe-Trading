"""Source positive sales-growth minus SG&A-growth calendar-lag definition."""
import numpy as np

__alpha_meta__={
    'id':'core_sales_growth_overhead_growth','nickname':'销售增长减管理销售费用增长',
    'theme':['quality','growth'],
    'formula_latex':r'(SALE/\overline{SALE}_{12,24}-1)-(SGA/\overline{SGA}_{12,24}-1);\ fallback\ lag12',
    'columns_required':['fund:annual_sales','fund:annual_sales_lag12m','fund:annual_sales_lag24m','fund:annual_sga','fund:annual_sga_lag12m','fund:annual_sga_lag24m'],
    'nullable_columns':['fund:annual_sales_lag24m','fund:annual_sga_lag24m'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Positive pinned OpenSourceAP GrSaleToGrOverhead;primary12/24calendar-month asof levels,source12month fallback when primaryNaN. '
        'Native annual_operating_inputs supplies exact reported same-filing annualUSDsales/fullSGA at each historical observation;not current comparative fiscal years. '
        'Missing values remain rawUNKNOWN;fallback is explicit source arithmetic,not observed24month data. '
        'Source SignalDoc warns nonmonotonic topquintile;all quintiles retained. Not original multivariate rank regression or June longshort replication.'
}

def compute(panel):
    names=__alpha_meta__['columns_required'];x=[panel[n].astype(float)for n in names]
    if any(not t.index.equals(x[0].index)or not t.columns.equals(x[0].columns)for t in x[1:]):raise ValueError('Operating growth inputs must have identical axes')
    sale,sale12,sale24,sga,sga12,sga24=x
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):
        mean_sale=.5*(sale12+sale24);mean_sga=.5*(sga12+sga24)
        primary=(sale-mean_sale)/mean_sale.where(mean_sale.ne(0))-(sga-mean_sga)/mean_sga.where(mean_sga.ne(0))
        fallback=(sale-sale12)/sale12.where(sale12.ne(0))-(sga-sga12)/sga12.where(sga12.ne(0))
    result=primary.where(primary.notna(),fallback)
    return result.where(np.isfinite(result))
