"""Source negative Size characteristic on admitted reported market proxy."""
import numpy as np

__alpha_meta__={
    'id':'core_neg_log_reported_market_proxy','nickname':'披露股数市值代理负对数',
    'theme':['value'],'formula_latex':r'-\log(N_{reported,splitrolled}P_{nominal})',
    'columns_required':['fund:reported_market_proxy'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':252,
    'min_warmup_bars':0,'stage':'research',
    'notes':'Pinned OpenSourceAP Size rawlog mve_c with SignalDoc negative direction. '
        'Native industry_peer_inputs admits dated single-class DEI reported shares,183day age, '
        'known integer split rolling and exact same-session nominal quote. This is not exact '
        'contemporaneous CRSP market equity or a FamaFrench SMB return series. '
        'Existing academic_smb is a dollar-volume proxy,not this characteristic. '
        'Current fixed2022US495 and monthly next-month diagnostic differ from source June12month portfolios; '
        'metadata horizon is source-scale descriptive,not validated optimal holding time. '
        'Missing/nonpositive proxies remain unknown;no accepted stockalpha.'
}

def compute(panel):
    value=panel['fund:reported_market_proxy'].astype(float)
    return -np.log(value.where(np.isfinite(value)&value.gt(0)))
