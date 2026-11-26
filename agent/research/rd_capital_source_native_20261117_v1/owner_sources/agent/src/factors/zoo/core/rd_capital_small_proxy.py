"""Five observed R&D vintages/assets in the native proxy's smallest tertile."""
import numpy as np
import pandas as pd

__alpha_meta__={
    'id':'core_rd_capital_small_proxy','nickname':'五年研发资本／资产（小市值代理分组）',
    'theme':['growth','quality'],
    'formula_latex':r'(XRD_t+.8XRD_{t-12m}+.6XRD_{t-24m}+.4XRD_{t-36m}+.2XRD_{t-48m})/AT_t\mid tercile(MVEproxy_t)=1',
    'columns_required':['fund:rdcap_rd','fund:rdcap_rd_lag12m','fund:rdcap_rd_lag24m','fund:rdcap_rd_lag36m','fund:rdcap_rd_lag48m','fund:rdcap_assets','fund:rdcap_market_proxy'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':252,'min_warmup_bars':0,'stage':'research',
    'notes':'Pinned OpenSourceAP RDcap positive five-calendar-year R&D weights and smallest size-tertile kernel. '
            'Native annual_rd_capital_inputs owns exact separately dated SEC annual snapshots,actual close acceptance+1h,550day age,USD and latest missing no older rescue. '
            'All five R&D inputs must be observed;source missing-as-zero is not supported. Current positive assets required. '
            'Size tertiles use pandas qcut q3 duplicates-drop over all valid supplied fixed2022US495 reported-share market proxies before R&D/selection masking,not whole-market CRSPmve_c. '
            'Reported shares times nominal quotes are a dated source-checked proxy,not certified current aggregate company market cap. '
            'Local monthly price-only diagnostics/Top10 differ from source June12month VWtwo-tail portfolios. '
            'Related to failed singleyear RDmarket factor,not automatically a new independent alpha. No GPL source implementation imported or executed.'
}


def compute(panel):
    rd=[panel['fund:rdcap_rd'+('_lag'+str(lag)+'m'if lag else '')].astype(float)for lag in [0,12,24,36,48]]
    assets=panel['fund:rdcap_assets'].astype(float)
    cap=panel['fund:rdcap_market_proxy'].astype(float)
    cap=cap.where(np.isfinite(cap)&cap.gt(0))
    def tertile(row):
        valid=row.dropna()
        if valid.empty:return row*np.nan
        return (pd.qcut(valid,q=3,labels=False,duplicates='drop')+1).reindex(row.index)
    size=cap.apply(tertile,axis=1)
    numerator=sum(weight*value.where(np.isfinite(value))for weight,value in zip([1.,.8,.6,.4,.2],rd,strict=True))
    return numerator.div(assets.where(np.isfinite(assets)&assets.gt(0))).where(size.eq(1))
