"""A local public-disclosure reporting-entity count characteristic."""
import numpy as np

__alpha_meta__ = {
    'id': 'core_sec_insider_buyer_count',
    'nickname': 'Admitted SEC reporting-entity buyers',
    'theme': ['sentiment'],
    'formula_latex': r'\log(1+N_{i,t}^{\mathrm{admitted\ buyers}})',
    'columns_required': ['close'],
    'extras_required': ['admitted_insider_buyers'],
    'universe': ['equity_us'], 'frequency': ['1M'],
    'min_warmup_bars': 0, 'decay_horizon': 21, 'stage': 'research',
    'notes': 'Local positive count hypothesis. N counts unique single-reporting CIK original Form4 coded-P buyers under the frozen native input contract. The patterned input uses rolling three-year coded-P/S nonroutine timing; its ablation includes routine buyers on the same finite mask. CIK may be an organization;codes include private transactions and nonderivative classes are issuer-wide. Not authenticated opportunistic people or paper open-market replication. Joint,invalid,unclassified and amended inputs stay unknown;zero means no qualifying original purchase under complete archive coverage. No currency or monetary amounts used;modeled filing-date clocks do not certify historical first-seen.'
}


def compute(panel):
    count = panel['admitted_insider_buyers']
    valid = np.isfinite(count) & count.ge(0) & count.eq(count.round())
    return np.log1p(count.where(valid))
