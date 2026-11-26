"""Freeze one accounting input correction; reuse all previous scores and quote files."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import json
import pandas as pd
import yaml
from common import HERE,ROOT,STUDIES,read,save,sha
from admit_shw import admit_shw


def main():
    assert not (HERE/'protocol.json').exists()
    parent=STUDIES/'us_coskewness_native_20261111_v1';old=read(parent/'protocol.json')
    receipt=read(HERE/'source_receipt.json');assert sha(receipt['path'])==receipt['sha256']
    captured=read(receipt['path'])
    for text in ('February 3, 2021','March 23, 2021','March 31, 2021','April 1, 2021','two additional common shares'):
        assert text in captured,text
    proof=dict(symbol='SHW.US',ratio=3,announcement_date='2021-02-03',record_date='2021-03-23',distribution_date='2021-03-31',
        distribution_timing='after_close',trading_basis_date='2021-04-01',source=receipt['url'],source_capture_sha256=receipt['sha256'],
        available_at='2021-02-05T00:00:00-05:00',availability_model='Issuer publication date plus2calendar days,not a certified historical feed timestamp')
    save(HERE/'admitted_split.json',proof)
    inputs={str(HERE/name):sha(HERE/name) for name in ('source_receipt.json','runtime/source/issuer_web_capture.json','admitted_split.json','admit_shw.py',
        'test_admit_shw.py','prepare.py','run_native.py','signal_engine.py','audit_cash.py','target_audit.py','tests.log')}
    inputs[str(parent/'protocol.json')]=sha(parent/'protocol.json');inputs[str(parent/'results.json')]=sha(parent/'results.json')
    cohorts={c:dict(old['cohorts'][c],policies=['full','augmented']) for c in ('early','continuous')}
    protocol=dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_results=True,cohorts=cohorts,
        policies={'full':'Unchanged original three-factor scores;SHW event input completion should not affect nonholding controls',
                  'augmented':'Unchanged prior75%original-score percentile plus25%negative-coskewness percentile;only SHW event input changes'},
        factor_ids=old['factor_ids'],costs=old['costs'],claim_scenarios=old['claim_scenarios'],native_account_horizons=['monthly'],
        replacement_limit=1,policy_overrides={},references=[receipt['url']],limitations=old['limitations']+[
        'Existing local native integer-split contract;issuer terms prove ratio/trading basis,not broker custody delivery',
        'Issuer publication date plus2days is conditional availability model;precise historical dissemination not certified',
        'This accounting input completion does not reverse prior predictive rejection or constitute new alpha'],
        user_target=old['user_target'],fixed_coefficients=old['fixed_coefficients'],source_sign=-1,
        allowed_change='Exactly SHW.US2021-04-01 unsupported vendor factor3 becomes issuer-confirmed split3;no other input,quote,score,cost,calendar orparameter change',
        no_rescue='No sign,weight,window,entry,exit or other event completion during this batch;new unsupported held events remain UNKNOWN',
        inputs=inputs,new_native_attempts=8,reused_factor_analysis_calls=36,new_factor_analysis_calls=0,
        source_capture_success=1,source_capture_attempts=2,new_market_requests=0,new_dividend_requests=0,event_scope='Single actual held SHW split',
        predictive_gate_remains_failed=True,independent_oos=False,production_eligible=False,broader_goal_complete=False)
    save(HERE/'protocol.json',protocol)
    for c in cohorts:
        original=read(parent/f'runtime/inputs_{c}/prepared.json');item=deepcopy(original['markets']['US'])
        for mapping in (original['source_and_input_hashes'],item['input_hashes']):
            for path,h in mapping.items():assert sha(path)==h,path
        out=HERE/f'runtime/inputs_{c}';out.mkdir(parents=True,exist_ok=False)
        cfg=read(item['base_config']);new=admit_shw(cfg,proof)
        before={k:v for k,v in cfg.items() if k!='us_corporate_actions'};after={k:v for k,v in new.items() if k!='us_corporate_actions'}
        assert before==after
        deltas=[(a,b) for a,b in zip(cfg['us_corporate_actions'],new['us_corporate_actions'],strict=True) if a!=b]
        assert len(deltas)==1
        save(out/'base_config.json',new);save(out/'event_delta.json',dict(before=deltas[0][0],after=deltas[0][1],all_other_config_exact=True,quotes_and_scores_unchanged=True))
        item.update(base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'))
        save(out/'factor_receipts.json',dict(reused_from=str(parent/f'runtime/inputs_{c}/factor_receipts.json'),sha256=sha(parent/f'runtime/inputs_{c}/factor_receipts.json'),new_calls=0,predictive_gate_passed=False,predictive_rejection_retained=True))
        save(out/'prior_full_accounts.json',read(parent/f'runtime/inputs_{c}/prior_full_accounts.json'))
        source=next(e for e in yaml.safe_load(Path(item['bridge']).read_text())['sources'] if e['symbol']=='SHW.US')
        prices=pd.read_csv(source['path'],index_col=0)
        save(out/'price_unit_check.json',dict(raw_source=source['path'],sha256=sha(source['path']),
            boundary_prices=prices.loc['2021-03-31':'2021-04-01',['open','close']].reset_index().to_dict('records'),
            legal_ratio_from_issuer=3,prior_close_per_new_share=float(prices.at['2021-03-31','close']/3),
            event_open=float(prices.at['2021-04-01','open']),no_price_rescaling=True))
        deps={**original['source_and_input_hashes'],**inputs}
        save(out/'protocol.json',protocol)
        save(out/'prepared.json',dict(cohort=c,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_native_results=True,only_one_material_event_changed=True))
    print('FROZEN8native accounts;one issuer-proven SHW split input;unchanged quote/score hashes')


if __name__=='__main__':main()
