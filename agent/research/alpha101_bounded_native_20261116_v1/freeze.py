"""Freeze three existing source definitions before new real snapshots/outcomes."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,shutil,subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];RESEARCH=HERE.parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
    assert '82 passed'in(HERE/'tests_final.log').read_text()
    assert len(read(HERE/'native_document_readback.json'))==23
    volume=read(RESEARCH/'github_candidates_data_20261110_v2/restored_volume.json')
    names=dict(baseline=RESEARCH/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
        monthly_labels=RESEARCH/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv',
        price=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv',
        nonordinary=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/nonordinary.csv',
        nominal_source=RESEARCH/'broad_price_units_20261105_v1/nominal_price_candidates.parquet',
        volume=Path(volume['panel']),volume_receipt=RESEARCH/'github_candidates_data_20261110_v2/restored_volume.json',
        unit_events=RESEARCH/'us_trend_factor_native_20261112_v1/runtime/inputs_full_history/unit_events.json',
        peer_catalog=RESEARCH/'industry_leader_source_native_20261116_v1/runtime/deduplication.json',
        prior_alpha_failures=RESEARCH/'github_candidates_data_20261110_v2/alpha101_summary.json',
        baseline_readback=RESEARCH/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    assert sha(names['volume'])==volume['panel_sha256']
    book=read(HERE/'github_source_reuse.json')['source'];assert sha(book['path'])==book['sha256']
    names['fixed_github_notebook']=Path(book['path'])
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_snapshots_and_outcomes=True,
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),project_version='0.1.18',
        factors=['alpha101_023','alpha101_024','alpha101_060'],source_url=read(HERE/'paper_receipt.json')['url'],
        github_source=book,source_signs=[1,1,1],new_Registry_definitions=0,
        primary='Exact nonoverlapping5session close-to-close price labels at every5XNYSsessions from2023Mar31;end<=2026Sep30',
        secondary='Original42monthends and corrected next-actual-month-end19-23session price labels;diagnostic only,not horizon selection',
        eligibility='Latest original monthly baseline score carried to each source decision,no future month;no current pool substitution',
        primary_split='Chronological firstfloor(n/2) versus remaining observations',
        native_support={'alpha101_023':{'high':20,'close':1},'alpha101_024':{'close':200},'alpha101_060':{'close':10,'high':1,'low':1,'volume':1}},
        source_cohort='All fixed495stocks with complete declared source observations and no cached unit boundary in maxspan;before60crosssectional ranking;original eligibility applied after',
        local_differences=['Fixed2022US495 instead of source broad liquid stock universe',
            'Nominal reconstructed OHLC/share-volume with strict complete-support and existing unit-boundary exclusions',
            'Native full warmup,average ties/latest argmax,signed1e-12 safe_div and UNKNOWN zero range;not literal textbook1e-5zero fallback',
            'Source alphas are not complete longcash stock portfolios;no original paper returns replicated',
            'Historical provider firstseen uncertified;current repeated-window research is not independent OOS'],
        prior_failures='006/012/026 preserved;not retested economically;no source factor sign/window rescue',
        inputs={k:dict(path=str(v),sha256=sha(v))for k,v in names.items()},
        gate=dict(min_stocks_every_date=50,ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,
            valid_counts=[24,12,12],dedup_mean_abs_pearson_gt=.99,dedup_min_dates=20,dedup_min_stocks=30),
        dedup_scope='Existing cached panels at42monthly snapshots plus all3new pairs at primary5session snapshots;not full Registry',
        conditional_accounts='Only primaryall/halves+dedup pass:75%latest original monthly baseline rank+25%candidate rank;missingcandidate usesoriginal rank;nextopen every5session/drop1;original monthly budget carried;standard/stress,matchedcalendar baseline and originalbaseline controls',
        baseline_contract='USD10000/2023Apr3-2026Sep30/fixed2022US495+8execution successors/no leverage/whole shares/original settlement/allcashdividends excluded;commission.003,minUSD1,slippage.001;stressx2',
        diagnostic_is_not_funded_profit=True,predictive_calls='3factors*2horizons*2policies*3splits=36ifcoverage;no new economic calls for secondary or same-mask baselines',
        no_rescue='No post-outcome sign/window/sourcecohort/labelcadence/holding/cost/weight or unit policy changes',
        target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),independent_OOS=False,
        new_financial_quote_news_or_action_requests=0,orders=0,services_changed=False,goal_complete=False)
    save(HERE/'protocol.json',p)
    owners=[ROOT/x for x in['AGENTS.md','agent/backtest/loaders/alpha101_inputs.py','agent/backtest/loaders/alpha101_inputs.md',
        'agent/backtest/loaders/next_month_price_labels.py','agent/src/factors/base.py','agent/src/factors/registry.py',
        'agent/src/factors/zoo/alpha101/alpha_023.py','agent/src/factors/zoo/alpha101/alpha_024.py','agent/src/factors/zoo/alpha101/alpha_060.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py',
        'agent/tests/test_alpha101_inputs.py','agent/tests/test_next_month_price_labels.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+list(HERE.glob('*.json'))+list(HERE.glob('tests*.log'))
    files={str(v):sha(v)for v in owners};files.update({str(v):sha(v)for v in(HERE/'references').iterdir()if v.is_file()})
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),files=files,
        input_hashes={str(v):sha(v)for v in names.values()},tests_passed=82,paper_pages9_and11_visually_verified=True,before_real_snapshots=True))
    dest=HERE/'owner_sources';dest.mkdir()
    for path in owners:shutil.copyfile(path,dest/(sha(path)+'_'+path.name))
    print('FROZEN_BOUNDED_ALPHA101',len(files),len(names),flush=True)

if __name__=='__main__':main()
