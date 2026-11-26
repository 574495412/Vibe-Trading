"""Freeze cross-market low residual volatility hypotheses and account terms."""
from datetime import datetime, timezone
import subprocess

from common import HERE, ROOT, read, save, sha

US = HERE.parent/'industry_peer_native_20261111_v1/runtime/inputs_v4/prepared.json'
HK = HERE.parent/'hk_annual_quality_native_20261111_v1/runtime/inputs_v1/prepared.json'
COMMIT = '9f053398c4995651d822e90d81526d0644c6f3e5'
REFERENCES = [
    f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/Signals/pyCode/Predictors/ZZ0_RealizedVol_IdioVol3F_ReturnSkew3F.py',
    'https://www.nber.org/system/files/working_papers/w10852/w10852.pdf',
    'https://www0.gsb.columbia.edu/faculty/rhodrick/Ang%20Hodrick%20Xing%20%20Zhang%202009%20JFE.pdf',
    'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html',
]
POLICIES = {
    'baseline': 'US M/A/F baseline re-ranked on common eligible pool; HK 252–21-session momentum',
    'residual': 'Percentile of negative previous-month residual volatility',
    'baseline_residual': 'Half baseline score and half negative residual volatility percentile',
    'baseline_total': 'Half baseline score and half negative total volatility percentile on identical observations',
    'benchmark': 'Native cash account holding the market benchmark ETF',
}
FACTORS = {
    'US': ['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return',
           'core_equity_residual_volatility_monthly','core_equity_total_volatility_monthly'],
    'HK': ['core_momentum_252_21','core_equity_residual_volatility_monthly','core_equity_total_volatility_monthly'],
}


def main():
    assert not (HERE/'protocol.json').exists()
    paths = {
        'US': US,
        'HK': HK,
        'us_total_return': HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',
        'us_momentum_admission': HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/factors/MOM.csv',
        'us_nonordinary_mask': HERE.parent/'residual_ff3_native_20261111_v1/runtime/inputs_v4/nonordinary_action_mask.json',
        'us_labels': HERE.parent/'residual_ff3_native_20261111_v1/runtime/inputs_v4/monthly/monthly_return.csv',
        'us_ff_daily_receipt': HERE.parent/'multisource_factor_rd_20261106_v1/market_source.json',
        'hk_features': HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23/features_prepared.json',
        'filing_events': HERE.parent/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1/filing_event_manifest.json',
        'filing_inputs': HERE.parent/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1/candidate_inputs.json',
        'filing_helper': HERE.parent/'topk_dropout_native_20261106_v1/filing_response.py',
    }
    inputs={name:dict(path=str(path),sha256=sha(path)) for name,path in paths.items()}
    source_contracts={}
    for market in ('US','HK'):
        item=read(paths[market])['markets'][market]
        cfg=read(item['base_config'])
        assert sha(item['base_config'])==item['base_config_sha256'] and sha(item['bridge'])==item['bridge_sha256']
        source_contracts[market]=dict(start=cfg['evaluation_start_date'],end=cfg['end_date'],
            capital=cfg['initial_cash'],source_config_sha256=item['base_config_sha256'],
            source_bridge_sha256=item['bridge_sha256'],calendar=item['calendars']['monthly'],
            costs={k:cfg[k] for k in (('us_commission','us_minimum_fee','slippage_us') if market=='US'
                                      else ('hk_all_in_fee_bps','hk_minimum_fee','slippage_hk'))})
    save(HERE/'protocol.json',dict(
        frozen_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        local_version='0.1.18',references=REFERENCES,inputs=inputs,source_contracts=source_contracts,
        factor_ids_by_market=FACTORS,factor_ids=sorted(set(FACTORS['US']+FACTORS['HK'])),
        markets={'US':dict(top_k=10,budget=1.,replay_split='2025-01-01',benchmark='SPY.US',policies=list(POLICIES)),
                 'HK':dict(top_k=3,budget=.8,replay_split='2024-01-01',benchmark='2800.HK',policies=list(POLICIES))},
        native_account_horizons=['monthly'],costs=['standard','stress'],claim_scenarios=['gross','zero'],
        policies=POLICIES,policy_overrides={'benchmark':dict(top_k=1,budget=1.)},
        replacement_limit=1,
        risk_definition=dict(
            US='Daily total-return-compatible stock return minus French RF; OLS intercept plus Mkt-RF, SMB, HML',
            HK='Daily action-aware stock and 2800.HK total-return-compatible series in HKD; OLS intercept plus ETF return',
            measurement='Previous complete calendar month; n>=15, every market session required, no zero fill, reject nonordinary action month and singular designs',
            availability='Formation month t-1 used on last actual session of month t; current data vintage, historical release timestamps not certified',
            residual='Negative sample standard deviation (n-1) of daily regression residuals',
            total='Negative sample standard deviation (n-1) of identical dependent returns',
            predictor_causality='Complete month lag plus perturb future stock and factor inputs; independently compare each OLS result',
        ),
        labels='Adjacent month-end action-aware total return; frozen US censored labels and native HK dividend_holding_labels',
        prediction=dict(ic_mean=.03,ir=.5,positive_ratio=.55,min_count=12,require_all_train_replay=True,
                        primary=['residual','baseline_residual']),
        economic=dict(candidate='baseline_residual',control=['baseline','baseline_total','benchmark'],
                      require_positive_cagr_delta_all_controls=True,require_drawdown_no_worse_than_baseline=True,
                      maximum_drawdown=.30,require_replay_above_baseline=True,require_both_costs_and_claims=True),
        uncertainty=dict(primary_claim='zero',comparisons=12,main_months=6,sensitivity_months=[3,12],
                         draws=100000,seed=20261111,gross_sensitivity_if_equity_differs=True),
        limitations=['Fixed historical cohorts and retrospective French data vintage',
                     'Hong Kong ETF regression is a local single-factor proxy',
                     'Historical replay, no independent validation',
                     'Prior contract controls inherited, equal frozen component weights',
                     'Preserve unknowns and failed results without tuning sign, timing or weights'],
        independent_oos=False,production_eligible=False,no_rescue=True))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),
         frozen_before_new_factor_or_account_results=True))
    print('FROZEN',sha(HERE/'protocol.json'))


if __name__=='__main__':
    main()
