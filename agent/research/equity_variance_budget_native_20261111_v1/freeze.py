"""Freeze pre-window and causal variance budget comparisons before evaluation."""
from datetime import datetime, timezone
from pathlib import Path

from common import HERE, read, save, sha

RESEARCH=HERE.parent


def record(path):
    path=Path(path)
    return dict(path=str(path),sha256=sha(path))


def main():
    assert not (HERE/'protocol.json').exists()
    prior=RESEARCH/'equity_risk_weights_native_20261111_v1'
    residual=RESEARCH/'equity_residual_volatility_native_20261111_v1'
    early_file=RESEARCH/'early_corporate_actions_followup_20261111_v1/summary.json'
    early=read(early_file)
    usmeta=RESEARCH/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1/candidate_inputs.json'
    us_inputs=read(usmeta)['acceleration_filing']['extra_input_hashes']
    spy=next(Path(p) for p in us_inputs if p.endswith('/inputs/SPY.US.csv'))
    assert sha(spy)==us_inputs[str(spy)]
    hkmeta=RESEARCH/'crypto_equity_causal_dividend_features_20261110_v23/features_prepared.json'
    hkfolder=Path(read(hkmeta)['features_path'])
    inputs={name:record(path) for name,path in {
        'early_prepared':early['frozen_inputs'],
        'recent_prepared':prior/'runtime/inputs_corrected/prepared.json',
        'hk_prepared':residual/'runtime/inputs_v5/prepared.json',
        'early_results':early_file,
        'recent_results':prior/'results.json',
        'hk_results':residual/'results.json',
        'recent_seal':prior/'completion.json',
        'source_us_spy':spy,
        'source_us_metadata':usmeta,
        'source_hk_metadata':hkmeta,
        'source_hk_cash_reinvestment':hkfolder/'cash_reinvestment_feature.csv',
        'source_hk_segments':hkfolder/'segments.csv',
        'source_hk_closures':residual/'hk_closures.json',
    }.items()}
    assert inputs['early_prepared']['sha256']==early['frozen_inputs_sha256']
    cohorts={}
    for cohort,market,prepared,score,budget,k in (
        ('US_early','US','early_prepared','combined',1.,10),
        ('US_recent','US','recent_prepared','baseline',1.,10),
        ('HK','HK','hk_prepared','baseline_total',.8,3)):
        item=read(inputs[prepared]['path'])['markets'][market]
        cfg=read(item['base_config'])
        assert sha(item['base_config'])==item['base_config_sha256']
        cohorts[cohort]=dict(market=market,prepared_input=prepared,score_policy=score,budget=budget,top_k=k,
                            start=cfg['evaluation_start_date'],end=cfg['end_date'],capital=cfg['initial_cash'],
                            replay_split={'US_early':'2022-01-01','US_recent':'2025-01-01','HK':'2024-01-01'}[cohort],
                            decisions=len(item['calendars']['monthly']['decisions']),
                            policies=['full','constant','adaptive'])
    save(HERE/'protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        version='0.1.18',inputs=inputs,cohorts=cohorts,
        references=[
            'https://amoreira2.github.io/alan-moreira.github.io/VolPortfolios_published.pdf',
            'https://www.lehigh.edu/~xuy219/research/COWY.pdf',
            'https://lbsresearch.london.edu/id/eprint/3716/1/The%20Journal%20of%20Finance%20-%202024%20-%20DeMIGUEL%20-%20A%20Multifactor%20Perspective%20on%20Volatility%E2%80%90Managed%20Portfolios.pdf',
            'https://github.com/kkg98/volatility-managed-portfolios',
        ],
        costs=['standard','stress'],claim_scenarios=['gross','zero'],native_account_horizons=['monthly'],
        replacement_limit=1,policy_overrides={},policies={
            'full':'Frozen original stock ranks and full original target budget',
            'constant':'Same stock ranks, constant exposure multiplier calibrated using 12 preceding decision months',
            'adaptive':'Same ranks; exposure multiplier 0.5 + 0.5 * min(1, previous 12-month median variance / current complete month variance)',
        },
        variance=dict(estimator='ddof=1 sample variance of daily local-currency total-return-compatible ETF returns within each completed month',
                      benchmark_us='SPY.US',benchmark_hk='2800.HK',
                      normalization='median of preceding 12 complete monthly variance values, excluding current formation month',
                      floor=.5,ceiling=1.,constant_calibration='arithmetic mean of 12 complete adaptive values immediately before first evaluated decision',
                      execution='end-of-session inputs, official next market session execution',
                      missing='Reject missing or nonpositive formation variance or incomplete reference; no silent carry',
                      design='Prespecified local no-leverage partial scaling inspired by volatility-managed portfolios'),
        economic=dict(controls=['full','constant'],strictly_positive_cagr_delta=True,
                      drawdown_no_worse_than_control=True,require_both_costs_and_cash_marks=True),
        uncertainty=dict(main_months=6,sensitivity_months=[3,12],draws=100000,seed=20261111,
                         primary_claim='zero',local_comparisons=12),
        limitations=['Previously observed distinct research windows and inherited fixed cohorts',
                     'Risk sizing overlay reuses registered stock scores',
                     'HK and US ETF marks are local benchmark proxies',
                     'Native realized positions depend on fees, lots, settlement and holdings',
                     'No independent prospective evidence'],
        independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),
         before_adaptive_and_constant_budget_calculation=True))
    print('FROZEN',sha(HERE/'protocol.json'))


if __name__=='__main__':
    main()
