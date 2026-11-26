"""Negative source6/18month share growth on admitted reported-share pairs."""
import numpy as np

__alpha_meta__ = {
    'id':'core_neg_share_issuance_1y','theme':['value'],
    'formula_latex':r'-(S_{t-6}/S_{t-18}-1)',
    'columns_required':['fund:share_issue_older','fund:share_issue_newer'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,
    'decay_horizon':21,'stage':'research',
    'notes':'Pinned OpenSourceAPShareIss1Y uses percentage growth of shrout*cfacshr at6/18calendar lags;'
            'SignalDoc incorrectly says divide. Native sec_share_issuance supplies explicit lagged'
            'pre-window SECDEI point-share observations with clocks/latest-report invalidation.'
            'Known crossing unit events stayUNKNOWN;no CFACSHR proxy or weighted-average shares.'
            'Reported stale snapshots are not contemporaneous CRSP shares. Related to oldNPY24m,'
            'not declared independent alpha;research only,source12monthportfolio differs from'
            'local next-month screening. No cash dividends enter this factor.',
}


def compute(panel):
    older=panel['fund:share_issue_older'].astype(float)
    newer=panel['fund:share_issue_newer'].astype(float)
    known=np.isfinite(older)&older.gt(0)&np.isfinite(newer)&newer.gt(0)
    return -(newer/older-1).where(known)
