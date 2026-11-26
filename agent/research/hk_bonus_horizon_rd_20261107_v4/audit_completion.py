"""Requirement-by-requirement audit of current native evidence and open limits."""
import sqlite3
from pathlib import Path
import pandas as pd
from pypdf import PdfReader
from common import HERE,ROOT,PRIOR,DATA,read,save,sha
from experiment import grid


def main():
    protocol=read(HERE/'protocol.json');e=read(HERE/'results.json');rows=e['accounts'];source=read(HERE/'source_review.json')
    seal=read(HERE/'native_artifact_seal.json')
    for file,digest in seal['files'].items():assert sha(HERE/file)==digest,file
    for file,digest in seal['source_snapshot'].items():
        assert sha(file)==digest,file
        assert sha(HERE/'runtime/source_snapshot'/Path(file).relative_to(ROOT))==digest,file
    for store in seal['stores']:assert sha(HERE/store['path'])==store['sha256']
    for file,digest in seal['hypotheses'].items():assert sha(HERE/file)==digest,file
    for review in source['reviews']:assert sha(ROOT/review['file'])==review['sha256']
    notice='\n'.join(page.extract_text() for page in PdfReader(HERE/'sources/towngas_notice.pdf').pages)
    issuance='\n'.join(page.extract_text() for page in PdfReader(HERE/'sources/issued_shares.pdf').pages)
    assert 'THE HONG KONG AND CHINA GAS COMPANY LIMITED' in notice and 'every twenty' in notice
    assert '10th June 2021' in notice and '1,000 Shares' in notice and 'Fractional entitlements' in notice
    assert '888,565,242' in issuance and '18,659,870,098' in issuance
    assert source['custody_delivery_confirmed'] is False
    assert sum(r['admitted'] for r in source['reviews'])==2
    for symbol in protocol['cohorts']['expanded50']+['2800.HK','9618.HK','3690.HK']:
        a=pd.read_csv(DATA/'inputs_v3'/f'{symbol}.csv',index_col=0)[['open','high','low','close','volume']]
        b=pd.read_csv(HERE/'inputs'/f'{symbol}.csv',index_col=0)[['open','high','low','close','volume']]
        pd.testing.assert_frame_equal(a,b,check_names=False)
    tests=(HERE/'tests.log').read_text();assert '315 passed, 1 skipped' in tests
    assert sha(HERE/'protocol.json')==read(HERE/'prepared.json')['protocol_sha256']
    assert {r['key'] for r in rows}=={r['key'] for r in grid()} and len(rows)==469
    counts={}
    for name in e['stores']:
        out=HERE/'runtime'/name;recorded=read(out/'accounts.json')
        actual=sqlite3.connect(out/'strategy_store.db')
        actual.row_factory=sqlite3.Row
        db_rows=actual.execute('select * from bench_history').fetchall();counts[name]=len(db_rows)
        assert len(db_rows)==sum(r['complete'] for r in rows if r['key'] in {a['key'] for a in recorded})
        for b in db_rows:
            matched=[r for r in rows if r.get('artifact_id')==b['artifact_id']]
            assert len(matched)==1 and matched[0]['complete'] and b['run_dir']==matched[0]['run_dir']
        actual.close()
    assert sum(counts.values())==e['actual_bench_rows']==460
    success=[r for r in rows if r['complete']];conditional=[r for r in success if r['pending_bonus_quantity']>0]
    assert len(conditional)==96 and all(r['broker_delivery_confirmed'] is False for r in success)
    assert all(r['parent_positions_closed'] and r['max_target_error']<1e-9 and r['max_nav_error']<1e-5 and r['max_cash_error']<1e-5 for r in success)
    failures=[r for r in rows if not r['complete']]
    assert len(failures)==9 and sum('UNLIQUIDATED_TERMINAL_CAPACITY' in r['failure_reason'] for r in failures)==8
    assert sum(r['group']=='strict_guard' for r in failures)==1 and all(r['bench_rows']==0 for r in failures)
    attrs=pd.read_csv(HERE/'stage_attribution.csv');assert len(attrs)==460*3 and not attrs.duplicated(['key','state']).any()
    indexed={r['key']:r for r in success}
    for key,group in attrs.groupby('key'):
        import math
        assert abs(group.log_contribution.sum()-math.log(indexed[key]['final_value']/protocol['initial_cash_hkd']))<1e-9
    assert len(read(HERE/'native_regression.json')['unaffected_paths'])==8
    assert read(HERE/'native_regression.json')['train_full_prefixes_checked']==56
    diagnostic=read(HERE/'diagnostic_verification.json');assert diagnostic['native_requests']==280
    assert diagnostic['axes_nonoverlap_entry_offsets_windows_verified'] and diagnostic['future_price_state_prefix_verified']
    assert e['independent_oos'] is False and e['deployed'] is False and e['orders_submitted']==0
    lifecycle=read(HERE/'lifecycle.json');states={r['key']:r['status'] for r in lifecycle['decisions']}
    assert all(states[r['key']]=='disabled' for r in conditional) and lifecycle['deployment_approved']==0
    report=(HERE/'README.md').read_text()
    for fragment in ['-0.11%','1897','券商交付未证实','2021–2023','2024–2026','起点差异','未部署','UNKNOWN']:
        assert fragment in report,fragment
    prior=read(PRIOR/'results.json');assert sum(not r['complete'] for r in prior['accounts'])==40
    mapping=pd.read_csv(HERE/'prior_unknown_map.csv');assert len(mapping)==40 and mapping.actual_custody_reproduction.eq('UNKNOWN').all()
    statuses=[
        {'id':'bonus_evidence','status':'fulfilled_with_documented_custody_UNKNOWN','proof':['source_review.json','sources/towngas_notice.pdf','sources/issued_shares.pdf','protocol_clarifications.json']},
        {'id':'native_extension','status':'fulfilled','proof':['agent/backtest/engines/us_cash_account.py','agent/tests/test_hk_bonus_entitlement.py','tests.log','smoke_validation.json','native_artifact_seal.json']},
        {'id':'frozen_research','status':'fulfilled','proof':['protocol.json','prepared.json','results.json','recovery_plan.json','native_artifact_seal.json']},
        {'id':'account_evidence','status':'fulfilled_with_explicit_conditional_cases_and_native_failures','proof':['results.json','account_summary.csv','prior_unknown_map.csv','stage_attribution.csv','native_regression.json']},
        {'id':'conclusions','status':'fulfilled_without_profitability_or_deployment_qualification','proof':['README.md','factor_summary.csv','selection_risk.json','lifecycle.json']}]
    audit={'goal_scope_preserved':True,'requirements':statuses,'actual_native_bench_counts':counts,
        'all469_frozen_outcomes_inspected':True,'strict_old_failures_preserved':40,'native_failures_preserved':9,
        'conditional_pending_bonus_cases':96,'broker_delivery_confirmed':False,
        'no_synthetic_nominal_quotes_verified_for53_symbols':True,'independent_oos':False,'deployment_qualified':False,
        'open_evidence_limits':['No account-specific custody transfer or beneficial fractional allocation proof',
            '8window-terminal capacity failures, strict original-action guard remains failed',
            'Historical lot/vintage limitations and no genuinely unseen validation data',
            'Pending bonus NAV scenarios do not constitute full cash liquidation or guaranteed bounds on actual delivered/reinvested returns'],
        'completion_meaning':'Requested bounded research, native extensions, frozen executions, audits and explicit UNKNOWN conclusions completed; no claim that custody uncertainty or strategy qualification was resolved.'}
    save(HERE/'completion_audit.json',audit)
    required=read(HERE/'completion_requirements.json');required.update(complete=True,audit_file='completion_audit.json',
        completion_basis='All requested research steps verified; remaining economic UNKNOWN explicitly preserved, not counted as deployment success')
    save(HERE/'completion_requirements.json',required)
    print('All5 research requirements audited;469 native outcomes;460 actual benches;96 conditional custody cases;9 failed; no deployment')


if __name__=='__main__':main()
