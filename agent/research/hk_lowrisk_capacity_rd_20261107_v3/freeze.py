"""Freeze follow-on hypotheses before examining new account returns."""
from common import HERE, PRIOR, read, save, sha

p = read(PRIOR/'protocol.json')
p.update(version=3, objective='Low volatility / risk-adjusted momentum: native constrained execution and observed-state replay',
    factor_ids=['core_low_volatility_63','core_risk_adjusted_momentum_252_21'],
    policies=['lowvol','riskadj','blend','tilt'],
    cohorts={'expanded50':p['cohorts']['expanded50']},
    rules={'lowvol':'Registry core_low_volatility_63 only',
           'riskadj':'Registry core_risk_adjusted_momentum_252_21 only',
           'blend':'Equal cross-sectional percentile ranks of lowvol63 and riskadj252_21 at all horizons',
           'tilt':'Observed ETF2800 state from previous close: trend lowvol/riskadj 25/75; range50/50; risk75/25. No fitted weights.'},
    analysis='5 horizons x2 nonoverlapping offsets x4 scores x7(all/train/replay/trend/range/risk/2026)=280 native factor_analysis calls; common coverage of these two factors, label exclusions unchanged.',
    native_accounts='160 primary (5 horizons x4 policies x2 costs x2 claims x2 halt marks)+4 ETF controls+65 exact prior UNKNOWN recipe replays with last halt mark=229 attempts; repair replays are engineering evidence, not a searched strategy pool.',
    execution='Partial native board-lot deltas capped at0.1% previous UNION session volume. No limit increase. Day remainder cancelled; recompute only at next scheduled rebalance. No daily drift retry. Terminal liquidation must fit remaining daily cap or fail.',
    suspension='Evidenced2007 halt2024-04-02, lasttrade2024-03-28; observed resumption announcement2025-01-21. No fills while halted; carry quantity. Last-observed or zero marks are scenarios, not fair-value certification. First resumed day has no previous-session volume and no fills; no advance knowledge of resumption.',
    halt_marks=['last','zero'],
    data_contract='Reuse exact frozen v2 nominal quotes and economic TRI, no synthetic bars. Main pool has strict common two-factor coverage. Repair replays reuse exact v2 score fields and bridges. Fees, cash, settlement, lots, events unchanged.',
    stage_attribution='Net native daily returns tagged by previous-close observed ETF2800 state. Sum log returns and geometric products across noncontiguous dates are attribution, not independently tradable stage portfolios. Preserve transitions and costs; no stage-reset liquidation.',
    independent_oos=False,prior_campaign=PRIOR.name,prior_protocol_sha256=sha(PRIOR/'protocol.json'),
    prior_results_sha256=sha(PRIOR/'results.json'),repair_keys=[r['key'] for r in read(PRIOR/'results.json')['accounts'] if not r['complete']])
p['limitations'] += ['Follow-on candidates selected after v2 results; not independent confirmation',
    'Main score coverage now uses just the two owning factors; not same7-factor coverage as old horizon policy',
    'Capacity cap is a daily research constraint, not demonstrated order-book fillability',
    'Suspended marks bound valuation scenarios only; real fair value and broker action delivery remain uncertain']
assert len(p['repair_keys'])==65
assert not (HERE/'protocol.json').exists()
save(HERE/'protocol.json',p)
