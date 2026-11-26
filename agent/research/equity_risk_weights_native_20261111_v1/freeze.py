"""Freeze risk allocation and the isolated historical accounting comparison."""
from datetime import datetime, timezone

from common import HERE, read, save, sha


def main():
    assert not (HERE/'protocol.json').exists()
    prior=HERE.parent/'equity_residual_volatility_native_20261111_v1'
    original=read(prior/'protocol.json')
    inputs={name:dict(path=str(p),sha256=sha(p)) for name,p in {
        'prior_results':prior/'results.json',
        'prior_diagnostics':prior/'screen_summary.json',
        'prior_completed':prior/'completion.json',
        'prior_prepared':prior/'runtime/inputs_v5/prepared.json',
        'prior_us_total_volatility':prior/'runtime/inputs_v4/US/total.csv',
        'prior_hk_total_volatility':prior/'runtime/inputs_v4/HK/total.csv',
    }.items()}
    markets={}
    for m,rule in original['markets'].items():
        markets[m]={**rule,'policies':['baseline','inverse_risk']}
    save(HERE/'protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        local_version=original['local_version'],base_commit=original['base_commit'],
        inputs=inputs,source_contracts=original['source_contracts'],markets=markets,
        native_account_horizons=['monthly'],costs=original['costs'],claim_scenarios=original['claim_scenarios'],
        factor_ids_by_market={m:[f for f in ids if f!='core_equity_residual_volatility_monthly']
                             for m,ids in original['factor_ids_by_market'].items()},
        policies={
            'baseline':'Existing common-pool score and actual-holdings dropout, equal targets',
            'inverse_risk':'Same score and dropout, 50% equal allocation and 50% inverse prior-month daily total-volatility allocation',
            'residual':'Original residual control, replay to reconcile confirmed unpaid merger principal',
            'baseline_residual':'Original base plus residual risk ranks, replay to reconcile known principal',
            'baseline_total':'Original base plus total risk ranks, replay to reconcile known principal',
        },
        replacement_limit=1,policy_overrides={},references=[
            'https://www.pm-research.com/content/iijpormgmt/36/4/60',
            'https://doi.org/10.3905/jpm.2010.36.4.060',
            'https://github.com/dcajasn/Riskfolio-Lib',
        ],
        risk_weight=dict(estimate='Prior study Registry negative prior complete calendar-month total daily volatility, made positive',
                         weight='budget * (0.5/K + 0.5 * (1/sigma_i)/sum(1/sigma))',
                         missing_or_nonpositive='Abort on selected-name risk unknown, never silently omit',
                         clock='Explicit decision date at prior actual market close, target at next open',
                         score_weighting='Preserve all pre-existing common-eligible scores; risk does not enter rank',
                         rationale='Prespecified shrinkage from inverse volatility to equal weights limits concentration'),
        accounting=dict(tickers=['ATVI.US','JNPR.US','HOLX.US','SEE.US'],
                        in_scope='Original gross/zero, both costs, three affected policies; preserve old results',
                        known_fixed_payment_date='Unknown; principal enters NAV only and remains locked',
                        source_clock='Exact completed SEC timestamp or original issuer wire by native open; record direct source clock and one-hour sensitivity',
                        contingent='HOLX separate nontransferable CVR, zero mark main and contractual $3 ceiling sensitivity'),
        economic=dict(require_all_four=True,candidate='inverse_risk',control='baseline',
                      higher_cagr=True,drawdown_no_worse=True,replay_return_no_worse=True),
        uncertainty=dict(main_months=6,sensitivity_months=[3,12],draws=100000,seed=20261111,local_family=4,primary_claim='zero'),
        limitations=['Local native portfolio allocation overlay on fixed historical factor scores',
                     'Both market windows are already observed and distinct',
                     'Retrospective risk inputs, actual settlement only if evidenced',
                     'Frozen weights and periods, preserve missing and failed comparisons'],
        independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_economic_results=True))
    print('FROZEN',sha(HERE/'protocol.json'))


if __name__=='__main__':
    main()
