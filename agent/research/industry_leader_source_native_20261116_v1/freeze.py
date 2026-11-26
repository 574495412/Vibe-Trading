"""Freeze the pinned source variant, native owners and same-contract screening."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,shutil,subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];RESEARCH=HERE.parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
    assert '49 passed'in(HERE/'tests_final.log').read_text()
    assert len(read(HERE/'native_document_readback.json'))==7
    for r in read(HERE/'source_receipts.json')+read(HERE/'source_dependencies.json'):
        assert r['status']==200 and sha(r['path'])==r['sha256']
    names=dict(
        baseline=RESEARCH/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
        labels=RESEARCH/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv',
        label_basis=RESEARCH/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/basis_verification.json',
        price=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv',
        nonordinary=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/nonordinary.csv',
        nominal_source=RESEARCH/'broad_price_units_20261105_v1/nominal_price_candidates.parquet',
        members=RESEARCH/'broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json',
        header_verification=RESEARCH/'industry_peer_native_20261111_v1/header_verification.json',
        header_classifications=Path(read(RESEARCH/'industry_peer_native_20261111_v1/header_verification.json')['classifications_path']),
        share_snapshots=RESEARCH/'reported_shares_inputs_20261105_v1/features.json',
        decision_clocks=RESEARCH/'financial_factor_expansion_20261105_v1/formation/decisions.json',
        ff48_mapping=HERE/'references/ff48_mapping.json',
        peer_catalog=RESEARCH/'earnings_event_volume_native_20261116_v1/runtime/deduplication.json',
        baseline_readback=RESEARCH/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_real_features_and_outcomes=True,
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),project_version='0.1.18',
        factor_id='core_industry_leader_return',source_url='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/IndRetBig.py',
        source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',source_variant='Pinned Python,not Stata>=.7 leader variant',
        hypothesis='Completed returns of large same-FF48 peers may transmit information to smaller firms and complement original stock ranking;unproven',
        source_direction=1,leader_rank='average rank/N>0.7',recipient_rank='average rank/N<0.7',
        exact_seventieth_percentile='Excluded from both groups',weighting='Arithmetic equal-weight mean of observed selected leader returns',
        formation='Previous actual XNYS month-end through current actual month-end;no extra lag',
        input_ownership='Native industry_peer_inputs and strict admit_reported_market_proxy;Registry computes size-rank/leader mean',
        no_new_sic2_or_price_cluster_rebranding=True,
        source_differences=read(HERE/'source_admission.json')['local_adaptations'],
        source_EarnSupBig='Not admitted or implemented;source epspxq/seasonal history not replaced',
        inputs={k:dict(path=str(v),sha256=sha(v))for k,v in names.items()},
        gate=dict(min_stocks_each_date=50,ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,valid_counts=[24,12,12],
            dedup_mean_abs_pearson_gt=.99,dedup_min_dates=20,dedup_min_stocks=30),
        predictive_calls='3raw+3same-availability baseline,all42/first21/last21',
        conditional_strategy='Only all gates pass:75%original rank+25%leader-return rank,missingfallbackoriginal rank;same-availability neutral control;original monthlyTop10drop1/adaptive budget/native standard and doubled cost accounts',
        baseline_contract='USD10000/2023Apr3-2026Sep30/fixed2022US495+8execution successors/no leverage/whole shares/original settlement/allcashdividends excluded;commission.003,minUSD1,slippage.001;stressx2',
        labels='Next actual XNYS month-end19-23sessions nominal price returns;not old totalreturn labels or source holding replication',
        no_rescue='No sign/window/lag/rank boundary/classification/cap policy/weights/cost/eligibility changes after outcomes',
        target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),independent_OOS=False,
        new_financial_quote_news_or_action_requests=0,orders=0,services_changed=False,goal_complete=False)
    save(HERE/'protocol.json',p)
    owners=[ROOT/n for n in ['AGENTS.md','agent/backtest/loaders/industry_peer_inputs.py',
        'agent/backtest/loaders/industry_leader_inputs.md','agent/backtest/loaders/next_month_price_labels.py',
        'agent/src/factors/zoo/core/industry_leader_return.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py',
        'agent/tests/test_industry_leader_inputs.py','agent/tests/test_industry_peer_inputs.py',
        'agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md',
        'agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+list(HERE.glob('*.json'))+[HERE/'tests_initial.log',HERE/'tests_final.log']
    files={str(p):sha(p)for p in owners};files.update({str(p):sha(p)for p in(HERE/'references').iterdir()if p.is_file()})
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),files=files,
        input_hashes={str(p):sha(p)for p in names.values()},tests_passed=49,before_actual_factor_calculation=True))
    dest=HERE/'owner_sources';dest.mkdir()
    for path in owners:shutil.copyfile(path,dest/(sha(path)+'_'+path.name))
    print('FROZEN_INDUSTRY_LEADER',len(files),len(names),flush=True)

if __name__=='__main__':main()
