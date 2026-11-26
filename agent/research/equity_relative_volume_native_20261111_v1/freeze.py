"""Freeze the daily volume signal and exact portfolio contrast."""
from datetime import datetime,timezone
from pathlib import Path

from common import HERE,read,save,sha

REFERENCES=[
    'https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2014/04/9901.pdf',
    'https://doi.org/10.1111/0022-1082.00349',
    'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/VolumeTrend.py',
]


def main():
    prior=HERE.parent/'equity_variance_budget_native_20261111_v1'
    plan=read(prior/'protocol.json')
    assert not (HERE/'protocol.json').exists()
    volume=HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json'
    v=read(volume)
    assert sha(v['panel'])==v['panel_sha256']
    paths={
        'volume_receipt':volume,
        'us_volume':Path(v['panel']),
        'us_total_return':HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',
        'prior_results':prior/'results.json',
        'prior_completion':prior/'completion.json',
    }
    for name in ('source_hk_metadata','source_hk_cash_reinvestment','source_hk_segments','source_hk_closures'):
        item=plan['inputs'][name]
        assert sha(item['path'])==item['sha256']
        paths[name]=Path(item['path'])
    cohorts={}
    for name,rules in plan['cohorts'].items():
        prior_p=prior/'runtime'/f'inputs_{name}/prepared.json'
        paths[name]=prior_p
        cohorts[name]=dict(rules,policies=['baseline','volume_blend'])
    save(HERE/'protocol.json',dict(frozen_utc=datetime.now(timezone.utc).isoformat(),version='0.1.18',
        head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
        inputs={name:dict(path=str(path),sha256=sha(path)) for name,path in paths.items()},
        references=REFERENCES,cohorts=cohorts,native_account_horizons=['monthly'],costs=['standard','stress'],
        claim_scenarios=['gross','zero'],replacement_limit=1,policy_overrides={},
        policies={'baseline':'Original stock order reranked among exactly the common volume and base eligible pool',
                  'volume_blend':'75% rank of the original stock score plus 25% rank of daily relative share volume'},
        factor=dict(id='core_equity_relative_volume_50',direction='high',window=50,
            observation='Observed share volume of formation month end versus itself and previous 49 actual sessions',
            ties='average ranks',eligibility='Positive finite observations on all 50 sessions and no nonordinary action crossing',
            current_unadjusted='Cross-check source volume against every frozen overlapping execution quote; reject mismatched units',
            references='Gervais–Kaniel–Mingelgrin daily extreme-volume hypothesis; continuous percentile adaptation',
            label_horizons=['5_sessions','next_month_end'],primary_label='next_month_end'),
        economic=dict(controls=['baseline'],require_higher_cagr=True,drawdown_no_worse=True,both_costs_and_cash_marks=True),
        predictive=dict(ic_mean=.03,ir=.5,positive_ratio=.55,min_observations=8,
                        require_all_and_replay=True,components=['raw_relative_volume','volume_blend']),
        uncertainty=dict(main_months=6,sensitivity_months=[3,12],draws=100000,seed=20261111,
                         primary_claim='zero',local_comparisons=6),
        limitations=['Previously observed price data and frozen stock pools',
                     'Recent volume percentile is a long-only continuous adaptation, not the source paper portfolio',
                     'Base is recomputed on the same eligible pool as the blend',
                     'Observed month-end variation is not independent prospective evidence'],
        independent_oos=False,production_eligible=False,no_rescue=True))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),
         frozen_before_new_rank_analysis_or_returns=True))
    print('FROZEN',sha(HERE/'protocol.json'))


if __name__=='__main__':
    main()
