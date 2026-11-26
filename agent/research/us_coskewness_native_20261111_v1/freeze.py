"""Freeze one source-direction coskewness blend before predictions or native accounts."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    old=read(STUDIES/'us_price_delay_native_20261111_v1/protocol.json')
    parent=STUDIES/'us_factor_holding_horizons_native_20261111_v1'
    continuous=STUDIES/'us_multifactor_continuous_native_20261111_v1'
    inputs={k:old['inputs'][k]['path'] for k in ('early_close','later_manifest','french_daily')}
    inputs.update(sources=HERE/'sources.json',input_owner=ROOT/'agent/backtest/loaders/coskew_inputs.py',
        factor_owner=ROOT/'agent/src/factors/zoo/core/equity_neg_coskewness_12m.py',
        market_reader=ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py',
        native_registry=ROOT/'agent/src/factors/registry.py',native_combination=ROOT/'agent/src/quantlib/combination.py',
        factor_tool=ROOT/'agent/src/tools/factor_analysis_tool.py',tests=ROOT/'agent/tests/test_coskew_inputs.py',
        registry_tests=ROOT/'agent/tests/factors/test_core_registry.py',tests_receipt=HERE/'tests.log')
    for i,item in enumerate(read(HERE/'sources.json')['files']):
        assert sha(item['path'])==item['sha256'];inputs[f'source_{i}']=item['path']
    cohorts={}
    for c in ('early','later'):
        inputs[c+'_prepared']=parent/f'runtime/inputs_{c}/prepared.json'
        inputs[c+'_accounts']=parent/f'runtime/accounts_{c}_v1/per_account_audits.json'
        inputs[c+'_label_source']=old['inputs'][c+'_label_source']['path']
        inputs[c+'_delay']=STUDIES/f'us_price_delay_native_20261111_v1/runtime/inputs_{c}/raw_delay.csv'
        for component in ('raw_momentum','raw_acceleration','raw_filing'):
            inputs[c+'_'+component]=read(parent/'protocol.json')['inputs'][c+'_'+component]['path']
        rules=dict(read(parent/'protocol.json')['cohorts'][c]);rules['policies']=['common','augmented'];cohorts[c]=rules
    inputs['continuous_prepared']=continuous/'runtime/inputs_continuous/prepared.json'
    inputs['continuous_accounts']=continuous/'runtime/accounts_continuous_v1/per_account_audits.json'
    rules=dict(read(continuous/'protocol.json')['cohorts']['continuous']);rules['policies']=['common','augmented'];cohorts['continuous']=rules
    for name in ('freeze.py','prepare.py','run_native.py','signal_engine.py','audit_cash.py','target_audit.py'):
        inputs[name]=HERE/name
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),
        before_new_factor_and_account_results=True,inputs={k:dict(path=str(p),sha256=sha(p)) for k,p in inputs.items()},
        cohorts=cohorts,policies={'full':'Original three-factor scores on original eligibility;cached completed native controls only',
        'common':'Unchanged original scores restricted to valid complete trailing-year coskewness inputs',
        'augmented':'Native explicit combination:75% common-score percentile plus25% negative coskewness percentile'},
        factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return','core_equity_neg_coskewness_12m'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},
        source_contract='OpenSourceAP CoskewACX:log stock excess and log market excess returns,complete trailing12 calendar months including decision month;demean both;negative normalized third cross moment. No CAPM residuals,not monthly60-month Harvey-Siddique measure.',
        source_difference='Strict complete XNYS windows rather than <=5 missing observations;publisher stock histories and French202609 market proxy instead of CRSP;fixed505/monthlyTop10/dropout1/no-dividend cash accounts rather than source annual long-short portfolio.',
        fixed_coefficients={'common':.75,'negative_coskewness':.25},source_sign=-1,
        user_target={'calendar_cagr_gte':.25,'max_drawdown_gte':-.25,'primary_account':'continuous_augmented_standard','return_basis':'net_price_return_excluding_all_cash_dividends','stress':'Separate doubled-cost sensitivity;report target status explicitly'},
        predictive_gate={'ic_mean_gt':.03,'ir_gt':.5,'positive_ratio_gt':.55,'both_original_windows_required':True},
        comparison_contract='Report candidate versus both original and common-mask controls in all3cohorts and2costs;do not require each short subwindow individually to reach25%CAGR. Continuous book is the target evidence.',
        dedup_rule='Pooled same-date cross-sectional percentile correlations against original3components,fullscore and priorD1;abs>.99 duplicate,abs>.90 variant. No direction or weights changed after results.',
        no_rescue='No alternative coskewness windows,directions,weights,asset exclusions or event backfill after outcomes',
        references=[read(HERE/'sources.json')['files'][0]['url'],'https://doi.org/10.1093/rfs/hhj035'],
        limitations=['Observed fixed2020 cohort and cached publisher histories,not independent OOS',
        'Overlapping trailing-year risk estimates;monthly IC observations are not independent annual estimates',
        'Negative coskewness is a risk-premium hypothesis and can increase downside exposure;no defensive guarantee',
        'Conditional adjusted-price forward labels are not executable or no-dividend funded account returns',
        'All previous failures retained;historical research selection is subject to multiple testing',
        'Current vintage French returns and stock identities do not certify historical feed availability',
        'GPLv2 code read as definition reference;no implementation copied or executed'],
        independent_oos=False,production_eligible=False,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,
        new_source_requests=1,new_native_accounts_planned=12,cached_full_controls=6))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_factor_or_account_results=True,
        native_account_attempts=12,user_target_25_25_frozen=True))
    print('FROZEN negative daily coskewness and75/25blend;12native accounts;continuous25/25target')


if __name__=='__main__':main()
