"""Source positive sales-growth minus inventory-growth research characteristic."""
import numpy as np

__alpha_meta__={
    'id':'core_sales_growth_inventory_growth','nickname':'销售增长减库存增长',
    'theme':['quality','growth'],
    'formula_latex':r'(SALE/mean(SALE_{12,24})-1)-(INV/mean(INV_{12,24})-1); fallback\ lag12',
    'columns_required':['fund:annual_sales','fund:annual_sales_lag12m','fund:annual_sales_lag24m',
        'fund:annual_inventory','fund:annual_inventory_lag12m','fund:annual_inventory_lag24m'],
    'nullable_columns':['fund:annual_sales_lag24m','fund:annual_inventory_lag24m'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Positive pinned OpenSourceAP GrSaleToGrInv Predictor;12/24calendar-month mean growth spread,12month fallback only where primary NaN. '
        'Native annual_sales_inventory requires same-filing annual revenue and literal USD InventoryNet point at each asof date;not source Compustat or source June annual longshort replication. '
        'Missing24month raw values stay unknown even when source fallback computes a score. No source code imported or executed. '
        'Sales/inventory imbalance differs from existing inventory-change/assets and sales/SGA;definition is not independent accepted alpha or account performance.'
}

def compute(panel):
    x=[panel[name].astype(float)for name in __alpha_meta__['columns_required']]
    if any(not y.index.equals(x[0].index) or not y.columns.equals(x[0].columns)for y in x[1:]):
        raise ValueError('Sales/inventory growth inputs must have identical axes')
    sales,sales12,sales24,inventory,inventory12,inventory24=x
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):
        sales_mean=(sales12+sales24)/2;inventory_mean=(inventory12+inventory24)/2
        primary=(sales-sales_mean)/sales_mean.where(sales_mean.ne(0))-(inventory-inventory_mean)/inventory_mean.where(inventory_mean.ne(0))
        fallback=(sales-sales12)/sales12.where(sales12.ne(0))-(inventory-inventory12)/inventory12.where(inventory12.ne(0))
    return primary.where(primary.notna(),fallback).replace([np.inf,-np.inf],np.nan)
