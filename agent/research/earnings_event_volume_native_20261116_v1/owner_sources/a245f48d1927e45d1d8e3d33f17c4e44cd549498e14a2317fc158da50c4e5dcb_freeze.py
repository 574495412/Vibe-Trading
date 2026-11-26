"""Freeze a distinct event-volume hypothesis before real feature/outcome work."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RESEARCH = HERE.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE/'protocol.json').exists() and not (HERE/'runtime').exists()
    assert '42 passed' in (HERE/'tests_final.log').read_text()
    document = read(HERE/'native_document_readback.json')
    assert document['status'] == 'ok' and not document['truncated']
    receipt = read(HERE/'source_receipt.json')
    assert sha(receipt['path']) == receipt['sha256']
    volume = read(RESEARCH/'github_candidates_data_20261110_v2/restored_volume.json')
    names = dict(
        baseline=RESEARCH/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
        labels=RESEARCH/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv',
        label_basis=RESEARCH/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/basis_verification.json',
        event_manifest=RESEARCH/'topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1/filing_event_manifest.json',
        decision_clocks=RESEARCH/'financial_factor_expansion_20261105_v1/formation/decisions.json',
        unit_events=RESEARCH/'us_trend_factor_native_20261112_v1/runtime/inputs_full_history/unit_events.json',
        volume=Path(volume['panel']), volume_receipt=RESEARCH/'github_candidates_data_20261110_v2/restored_volume.json',
        peer_catalog=RESEARCH/'sales_inventory_growth_native_20261115_v1/runtime/analysis/deduplication.json',
        baseline_readback=RESEARCH/'vix_term_structure_native_20261115_v1/original_baseline_readback.json',
        price=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv',
        nonordinary=RESEARCH/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/nonordinary.csv')
    assert sha(names['volume']) == volume['panel_sha256']
    protocol = dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        project_version='0.1.18', before_real_features_and_predictive_outcomes=True,
        factor_id='core_earnings_event_volume', source_url=receipt['url'],
        source_sha256=receipt['sha256'], source_definition='LLM2008 section3.2 equation4;positive meanVOL[-1,+1]/meanVOL[-63,-8]-1',
        source_observations=dict(event=3,reference=56), source_direction=1,
        github_first_screen='Pinned OpenSourceAP9f053...has AnnouncementReturn only;PyAnomaly table lists this paper with no implemented characteristic name. Primary paper used;no GitHub implementation claimed.',
        hypothesis='Higher abnormal volume around original SEC earnings-category disclosure may capture investor attention distinct from price response or excerpt tone',
        event_selection='Exact existing monthly originalSEC2.02 manifest;no new event reselection or older-event rescue',
        anchor='SEC acceptance NewYork date;next XNYS session for non-session date',
        availability='Original selected window and event+1 volume close both completed;SEC acceptance+1h',
        unit_policy='Exclude any existing pure split or nonordinary unit event across all65sessions[-63,+1]',
        missing_policy='All59needed daily volumes finite/nonnegative;reference mean>0;no imputation',
        inputs={k:dict(path=str(p),sha256=sha(p)) for k,p in names.items()},
        source_differences=[
            'SEC2.02 acceptance date is not Compustat initial quarterly earnings announcement date',
            'Nominal reconstructed provider share volume is not CRSP or turnover',
            'Fixed2022US495 monthly cross sections differ from analyst-followed1987-2006 quarter cohorts',
            'Next XNYS month-end nominal price labels span19-23sessions;not paper event-driven holding',
            'No I/B/E/S surprise, matched size-book-market abnormal returns or continuous media corpus',
            'Repeated current-vintage historical windows are not independent OOS;firstseen uncertified'],
        predictive_calls='3raw+3same-availability baseline,all42/first21/last21;no new event-class independence claim',
        gate=dict(min_stocks_each_date=50,ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,
                  valid_counts=[24,12,12],dedup_mean_abs_pearson_gt=.99,dedup_min_dates=20,dedup_min_stocks=30),
        conditional_strategy='Only all gates pass:75%baseline rank+25%eventvolume rank,missing=frozen baseline rank;same-mask neutral control;original monthlyTop10drop1/adaptive budget;standard and doubled costs native accounts',
        baseline_contract='USD10000/2023Apr3-2026Sep30/fixed2022US495+8execution successors/no leverage/whole shares/original settlement/allcashdividends excluded;commission.003,minUSD1,slippage.001;stressx2',
        target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),
        no_rescue='No post-outcome sign,window,lag,unit policy,eligibility,weights,cost or benchmark changes',
        new_financial_quote_or_text_requests=0,orders=0,services_changed=False,goal_complete=False)
    save(HERE/'protocol.json', protocol)
    owners = [ROOT/p for p in [
        'AGENTS.md','agent/backtest/loaders/earnings_event_volume.py','agent/backtest/loaders/earnings_event_volume.md',
        'agent/src/factors/zoo/core/earnings_event_volume.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py',
        'agent/tests/test_earnings_event_volume.py','agent/tests/factors/test_core_registry.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'tests_initial.log',HERE/'tests_final.log',HERE/'native_document_readback.json',HERE/'source_receipt.json',HERE/'legacy_date_semantics_preflight.json']
    files = {str(p):sha(p) for p in owners}
    files.update({str(p):sha(p) for p in (HERE/'references').iterdir()})
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_actual_feature_calculation=True,files=files,input_hashes={str(p):sha(p) for p in names.values()},
        test_count=42,source_page15_visually_read=True,no_earlier_economic_results=True))
    archive = HERE/'owner_sources'; archive.mkdir()
    for p in owners:
        shutil.copyfile(p,archive/(sha(p)+'_'+p.name))
    print('EVENT_VOLUME_FROZEN',len(files),len(names),flush=True)


if __name__ == '__main__':
    main()
