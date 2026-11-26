"""Freeze a distinct source variability hypothesis before economic exposure."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess
from common import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
    assert '33 passed'in(HERE/'tests.log').read_text()
    old=read(HERE.parent/'share_issuance_source_native_20261115_v1/protocol.json')
    inputs={k:old['inputs'][k]for k in ['baseline','labels','label_basis_receipt','peer_catalog','base_config']}
    volume=HERE.parent/'us_momvol_native_20261112_v1/runtime/inputs_recent/monthly_share_volume.csv'
    expected=read(HERE.parent/'volume_trend_source_native_20261113_v1/protocol.json')['inputs'][str(volume)]
    inputs['monthly_volume']=dict(path=str(volume),sha256=expected)
    for key,r in inputs.items():assert sha(r['path'])==r['sha256'],key
    urls=read(HERE/'source_receipts.json')
    for r in urls:assert r['status']==200 and sha(r['path'])==r['sha256']
    save(HERE/'related_source_admission.json',dict(std_turn=dict(admitted=False,new_definitions=0,accounts=0,
        reason='Actual kernel requires monthlyCRSPshrout and price,then removes sizequintiles4/5;metadata omits this size exclusion. SECDEI snapshots are not this series;no stale proxy/new share collection.'),
        allocation_candidates=dict(HRP='Already rejected;do not retune',inverse_vol='Already rejected;do not retune',OLMAR='Read public overview only;not implemented or claimed as result')))
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        factor_id='core_neg_monthly_volume_sd36',source_url='https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/VolSD.py',
        source_definition='Negative sampleSD of monthly nominal share-volume sums;36calendar months includingcurrent/min24finite;not variance/log/mean-normalized/dollarvolume/turnover',
        deviations=['Fixed2022US495cohort rather than source metadata NYSEfilter','Reconstructed existing nominal shares/monthly complete-session sums,not CRSP or original tape','Calendar-grid gap retention follows legacy asrol window;Python rollingrows agree on complete native grid','Next-month priceonly diagnostic,not source paper dollar-volume/turnover regressions or complete longshort replication','Originalpaper fulltext not read;author institutional abstract and complete pinned Python/Stata kernels inspected'],
        source_license='GPL2reference only,no import/copy/execute source scripts or utilities',
        inputs=inputs,baseline_runs=old['baseline_runs'],gate=old['gate'],target=old['target'],
        conditional_strategy='Only if all input/dedup/positivepredictive gates pass:fixed75%baseline rank+25%newfactor rank,same-availabilitybaseline control,originalmonthlyTop10drop1/adaptivebudget/native std+2xcosts;missingfactor retains baseline rank',
        predictive_calls='3raw+3same-maskbaseline,all42/first21/last21',
        no_rescue='No sign,36/24window,stockpool,mask,threshold,weight,cost,holding,financial contract changes after outcomes',
        hypothesis='Lower variability of trading activity may offer a liquidity/attention characteristic distinct from volume level/trend;unproven local hypothesis',
        financial_contract='USD10000/2023Apr3-2026Sep30/fixed2022US495/unlevered whole shares/native settlement/allcashdividendsexcluded/originalstandardstresscosts',
        new_market_or_SEC_requests=0,new_dividend_or_action_requests=0,goal_complete=False,independent_OOS=False)
    save(HERE/'protocol.json',p)
    owners=[ROOT/n for n in ['agent/src/quantlib/volume_variability.py','agent/src/quantlib/volume_variability.md','agent/src/factors/zoo/core/neg_monthly_volume_sd36.py','agent/tests/test_volume_variability.py','agent/tests/factors/test_core_registry.py','agent/tests/factors/test_nullable_financial_dependencies.py','agent/src/factors/registry.py','agent/src/tools/factor_analysis_tool.py','agent/src/factors/factor_analysis_core.py','agent/backtest/loaders/monthly_share_volume.py','agent/backtest/loaders/next_month_price_labels.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    catalog=read(inputs['peer_catalog']['path']);names={r['peer']for group in ['compared','skipped']for r in catalog[group]}
    owners += [Path(n)for n in names if Path(n).is_file()]
    owners += [HERE.parent/n for n in ['qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz','qlib_xgboost_source_native_20261113_v1/runtime/features/baseline.csv','us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv','us_connors_vix_native_20261112_v1/runtime/inputs_full_history/nonordinary.csv']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_receipts.json',HERE/'tests.log',HERE/'related_source_admission.json']+list((HERE/'references').glob('*'))
    save(HERE/'implementation_freeze.json',dict(frozen_at=p['frozen_at'],before_new_factor_exposures_and_results=True,owner_hashes={str(p):sha(p)for p in owners if p.is_file()},input_hashes={r['path']:r['sha256']for r in inputs.values()}))
    print('FROZEN_VOLSD',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
