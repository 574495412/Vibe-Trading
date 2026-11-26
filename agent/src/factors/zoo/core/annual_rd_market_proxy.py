"""Reported annualR&D over admitted reported-share market proxy;research only."""
import numpy as np
__alpha_meta__={
    'id':'core_annual_rd_market_proxy','nickname':'年度研发／披露股数市值代理',
    'theme':['value'],'formula_latex':r'XRD_{annual}/(N_{reported,splitrolled}P_{nominal})',
    'columns_required':['fund:annual_rd','fund:reported_market_proxy'],
    'universe':['equity_us'],'frequency':['1d'],'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
    'notes':'Positive pinned OpenSourceAP RD arithmetic;exact SECResearchAndDevelopmentExpense annualUSD,selectedaccession/period/clock. '
            'Denominator is existing dated whole-entity reported shares with known integer-unit rolling times nominalclose,not exact contemporaneous permcoMVE. '
            'Native annual_filing_inputs/industry_peer_inputs own admission. MissingRDneverzero;reported finite signedvalues retained. '
            'Not RDcap,RDSdirtysurplus,OrgCap,sourceCompustat or publishedportfolio replication.'
}
def compute(panel):
    rd=panel['fund:annual_rd'].astype(float);cap=panel['fund:reported_market_proxy'].astype(float)
    return rd.div(cap.where(np.isfinite(cap)&cap.gt(0))).where(np.isfinite(rd))
