"""Freeze annual daily D1 and one fixed blend before new outcomes."""
from pathlib import Path
from datetime import datetime,timezone
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    base=STUDIES/'us_factor_holding_horizons_native_20261111_v1';legacy=read(STUDIES/'us_pre2021_alpha158_compact_native_20261111_v1/protocol.json')
    inputs={'sources':HERE/'sources.json','early_close':legacy['inputs']['early_close']['path'],'later_manifest':legacy['inputs']['later_manifest']['path'],
        'french_receipt':STUDIES/'multisource_factor_rd_20261106_v1/market_source.json',
        'input_owner':ROOT/'agent/backtest/loaders/price_delay_inputs.py','factor_owner':ROOT/'agent/src/factors/zoo/core/equity_price_delay.py',
        'market_reader':ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py','native_combination':ROOT/'agent/src/quantlib/combination.py',
        'native_registry':ROOT/'agent/src/factors/registry.py','native_factor_tool':ROOT/'agent/src/tools/factor_analysis_tool.py',
        'tests':ROOT/'agent/tests/test_price_delay_inputs.py','registry_tests':ROOT/'agent/tests/factors/test_core_registry.py'}
    src=read(HERE/'sources.json')
    for i,x in enumerate(src['files']):assert sha(x['path'])==x['sha256'];inputs['source_'+str(i)]=x['path']
    receipt=read(inputs['french_receipt']);assert sha(receipt['path'])==receipt['sha256'];inputs['french_daily']=receipt['path']
    cohorts={}
    for c in ['early','later']:
        inputs[c+'_prepared']=base/'runtime'/f'inputs_{c}/prepared.json'
        inputs[c+'_accounts']=base/'runtime'/f'accounts_{c}_v1/per_account_audits.json'
        inputs[c+'_label_source']=legacy['inputs'][c+'_panels_diagnostics/all/returns.csv']['path']
        rules=dict(read(base/'protocol.json')['cohorts'][c]);rules.update(policies=['full','common','augmented']);cohorts[c]=rules
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py','prepare.py']:inputs[name]=HERE/name
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_factor_or_net_account_results=True,
        inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in inputs.items()},cohorts=cohorts,
        policies={'full':'Exact original fixed3-factor score on its original eligibility',
            'common':'Exact original score on annual-D1 observable eligibility;separate coverage control',
            'augmented':'75%common original score percentile plus25%positive D1 percentile through native explicit combination'},
        factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return','core_equity_price_delay'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},
        annual_contract='Full actual XNYS July1-June30 daily stock return less FrenchRF, unrestricted market excess0..4 session lags plusintercept, restrictedcontemporaneous plusintercept, same rows. July decision first admits that year;new unknown invalidates prior annualestimate. No rolling windows or sign search.',
        security_history='Same original disclosed-history contract;CARR/OTIS before2020-04-03 andVNT before2020-10-09 unavailable,no new issuance source fetch',
        signal_direction='Positive PriceDelayRsq follows fixed SignalDoc Sign1 and12-month source portfolio horizon',
        fixed_coefficients=dict(common=.75,delay=.25),prediction_contract='Original next-month conditional publisher-reference labels and same existing all/train/replay/year splits;common baseline,mix and rawD1 masks explicit',
        predictive_gate=dict(ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,both_windows_required=True),
        economic=dict(candidate='augmented',controls=['full','common'],require_higher_CAGR=True,require_drawdown_no_worse=True,both_costs_both_windows_required=True),
        references=[src['files'][0]['url'],'https://doi.org/10.1093/rfs/hhi023'],
        source_difference='OpenSourceAP daily individual-stock D1 rather than its paper two-stage measure. Source partial-observation fits replaced by strict full-year coverage;current publisher stock proxies rather than CRSP;fixed505/multifactor/cash account not published long-short return replication.',
        limitations=['All histories previously observed;no independent OOS','Current publisher reference and French202609 vintage,not historical feed certification','Annual scores repeat monthly;only3early/5later fit versions,not69independent annual samples',
            'Known securities stop original eligibility on original dates;unresolved actually held events remain native failures','Source calendar/data/identity and conditional forward-label limits persist','Same-lookback strict coverage may select different stocks;common-only control must separate it from delay ranking','SourceGPLv2 code is read-only reference;no GPL implementation copied or executed'],
        no_rescue='No alternative delays,windows,directions,weights,asset exclusions or post-result repairs to strategy logic',
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,source_captures=3,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_factor_or_account_results=True,native_account_attempts=12,new_economic_factors=1,fixed_weight_search=False))
    print('FROZEN annual positive D1 and fixed75/25 blend;3policies x2windows x2costs=12 native accounts')

if __name__=='__main__':main()
